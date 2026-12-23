import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.core.config import settings
from app.core.security import decrypt_secret, encrypt_secret
from app.database.mongodb import get_db
from app.utils.datetime_utils import (
    get_zoneinfo,
    intervals_overlap,
    now_utc,
    parse_iso_datetime,
)

logger = logging.getLogger(__name__)


class GoogleIntegrationError(RuntimeError):
    """Raised when Google integration is missing, expired, or misconfigured."""


def get_google_credentials_for_user(user_id: str) -> Credentials:
    """Load, decrypt, and auto-refresh stored Google OAuth credentials for a user."""
    db = get_db()
    record = db.integrations.find_one({"user_id": user_id, "provider": "google"})
    if not record or not record.get("connected"):
        raise GoogleIntegrationError(
            "Google account is not connected. Connect Gmail & Calendar in Connected Accounts."
        )

    if not settings.is_google_oauth_configured:
        raise GoogleIntegrationError(
            "GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are not configured in backend/.env."
        )

    access_token = decrypt_secret(record.get("encrypted_access_token", ""))
    refresh_token = decrypt_secret(record.get("encrypted_refresh_token", ""))
    expiry = record.get("token_expiry")
    if isinstance(expiry, str):
        try:
            expiry = datetime.fromisoformat(expiry.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            expiry = None
    elif isinstance(expiry, datetime) and expiry.tzinfo is not None:
        expiry = expiry.astimezone(timezone.utc).replace(tzinfo=None)

    creds = Credentials(
        token=access_token or None,
        refresh_token=refresh_token or None,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=record.get("scopes") or settings.google_scopes,
        expiry=expiry,
    )

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        db.integrations.update_one(
            {"user_id": user_id, "provider": "google"},
            {
                "$set": {
                    "encrypted_access_token": encrypt_secret(creds.token or ""),
                    "token_expiry": creds.expiry.isoformat() if creds.expiry else None,
                    "updated_at": now_utc(),
                }
            },
        )
    return creds


class CalendarService:
    def _build_service(self, user_id: str):
        creds = get_google_credentials_for_user(user_id)
        return build("calendar", "v3", credentials=creds, cache_discovery=False)

    def is_connected(self, user_id: str) -> bool:
        try:
            db = get_db()
            rec = db.integrations.find_one({"user_id": user_id, "provider": "google"})
            return bool(rec and rec.get("connected"))
        except Exception:
            return False

    def list_events(
        self,
        user_id: str,
        time_min: Optional[datetime] = None,
        time_max: Optional[datetime] = None,
        max_results: int = 50,
    ) -> List[Dict[str, Any]]:
        service = self._build_service(user_id)
        t_min = (time_min or now_utc() - timedelta(days=1)).astimezone(timezone.utc).isoformat()
        t_max = (time_max or now_utc() + timedelta(days=30)).astimezone(timezone.utc).isoformat()

        result = (
            service.events()
            .list(
                calendarId="primary",
                timeMin=t_min,
                timeMax=t_max,
                singleEvents=True,
                orderBy="startTime",
                maxResults=max_results,
            )
            .execute()
        )
        return result.get("items", [])

    def get_busy_intervals(
        self,
        user_id: str,
        time_min: datetime,
        time_max: datetime,
        tz_name: str = "Asia/Kolkata",
    ) -> List[Tuple[datetime, datetime]]:
        service = self._build_service(user_id)
        body = {
            "timeMin": time_min.astimezone(timezone.utc).isoformat(),
            "timeMax": time_max.astimezone(timezone.utc).isoformat(),
            "timeZone": tz_name,
            "items": [{"id": "primary"}],
        }
        fb = service.freebusy().query(body=body).execute()
        busy = fb.get("calendars", {}).get("primary", {}).get("busy", [])
        intervals: List[Tuple[datetime, datetime]] = []
        for slot in busy:
            start = parse_iso_datetime(slot["start"], tz_name)
            end = parse_iso_datetime(slot["end"], tz_name)
            intervals.append((start, end))
        return intervals

    def detect_conflicts(
        self,
        user_id: str,
        start_dt: datetime,
        end_dt: datetime,
        tz_name: str = "Asia/Kolkata",
        exclude_event_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        events = self.list_events(
            user_id=user_id,
            time_min=start_dt - timedelta(hours=12),
            time_max=end_dt + timedelta(hours=12),
            max_results=50,
        )
        conflicts: List[Dict[str, Any]] = []
        for ev in events:
            if ev.get("status") == "cancelled":
                continue
            if exclude_event_id and ev.get("id") == exclude_event_id:
                continue
            ev_start_raw = ev.get("start", {}).get("dateTime")
            ev_end_raw = ev.get("end", {}).get("dateTime")
            if not ev_start_raw or not ev_end_raw:
                continue
            ev_start = parse_iso_datetime(ev_start_raw, tz_name)
            ev_end = parse_iso_datetime(ev_end_raw, tz_name)
            if intervals_overlap(start_dt, end_dt, ev_start, ev_end):
                conflicts.append(
                    {
                        "source": "google_calendar",
                        "id": ev.get("id"),
                        "title": ev.get("summary", "Busy"),
                        "start_datetime": ev_start.astimezone(get_zoneinfo(tz_name)).isoformat(),
                        "end_datetime": ev_end.astimezone(get_zoneinfo(tz_name)).isoformat(),
                    }
                )
        return conflicts

    def create_event(
        self,
        user_id: str,
        title: str,
        start_dt: datetime,
        end_dt: datetime,
        tz_name: str = "Asia/Kolkata",
        description: str = "",
        location: str = "",
        attendees: Optional[List[str]] = None,
        create_google_meet: bool = True,
    ) -> Dict[str, Any]:
        service = self._build_service(user_id)
        event_body: Dict[str, Any] = {
            "summary": title,
            "description": description or "",
            "start": {
                "dateTime": start_dt.isoformat(),
                "timeZone": tz_name,
            },
            "end": {
                "dateTime": end_dt.isoformat(),
                "timeZone": tz_name,
            },
        }
        if location:
            event_body["location"] = location
        if attendees:
            event_body["attendees"] = [{"email": email} for email in attendees if email]

        conference_version = 0
        if create_google_meet:
            event_body["conferenceData"] = {
                "createRequest": {
                    "requestId": f"meetmind-{uuid.uuid4().hex}",
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            }
            conference_version = 1

        created = (
            service.events()
            .insert(
                calendarId="primary",
                body=event_body,
                conferenceDataVersion=conference_version,
                sendUpdates="all" if attendees else "none",
            )
            .execute()
        )
        return created

    def update_event(
        self,
        user_id: str,
        event_id: str,
        updates: Dict[str, Any],
        tz_name: str = "Asia/Kolkata",
    ) -> Dict[str, Any]:
        service = self._build_service(user_id)
        existing = service.events().get(calendarId="primary", eventId=event_id).execute()

        if "title" in updates and updates["title"]:
            existing["summary"] = updates["title"]
        if "description" in updates and updates["description"] is not None:
            existing["description"] = updates["description"]
        if "location" in updates and updates["location"] is not None:
            existing["location"] = updates["location"]
        if "start_datetime" in updates and "end_datetime" in updates:
            existing["start"] = {"dateTime": updates["start_datetime"], "timeZone": tz_name}
            existing["end"] = {"dateTime": updates["end_datetime"], "timeZone": tz_name}
        if "attendees" in updates and updates["attendees"] is not None:
            existing["attendees"] = [{"email": e} for e in updates["attendees"] if e]

        return (
            service.events()
            .update(
                calendarId="primary",
                eventId=event_id,
                body=existing,
                conferenceDataVersion=1,
                sendUpdates="all" if existing.get("attendees") else "none",
            )
            .execute()
        )

    def cancel_event(self, user_id: str, event_id: str) -> bool:
        service = self._build_service(user_id)
        try:
            service.events().delete(
                calendarId="primary",
                eventId=event_id,
                sendUpdates="all",
            ).execute()
            return True
        except HttpError as exc:
            if exc.resp.status in (404, 410):
                return True
            raise

    def extract_meet_link(self, event: Dict[str, Any]) -> Optional[str]:
        if event.get("hangoutLink"):
            return event["hangoutLink"]
        conf = event.get("conferenceData", {})
        for entry in conf.get("entryPoints", []):
            if entry.get("entryPointType") == "video" and entry.get("uri"):
                return entry["uri"]
        return None

    def sync_invitations_to_db(self, user_id: str, tz_name: str = "Asia/Kolkata") -> Dict[str, Any]:
        """Sync upcoming Google Calendar events/invitations into MongoDB without duplicating."""
        db = get_db()
        events = self.list_events(
            user_id=user_id,
            time_min=now_utc() - timedelta(hours=1),
            time_max=now_utc() + timedelta(days=30),
            max_results=100,
        )
        imported = 0
        updated = 0
        skipped = 0

        for ev in events:
            ext_id = ev.get("id")
            ical_uid = ev.get("iCalUID")
            if not ext_id:
                skipped += 1
                continue

            if ev.get("status") == "cancelled":
                res = db.meetings.update_one(
                    {"user_id": user_id, "external_event_id": ext_id, "status": {"$ne": "cancelled"}},
                    {"$set": {"status": "cancelled", "updated_at": now_utc()}},
                )
                if res.modified_count:
                    updated += 1
                continue

            start_raw = ev.get("start", {}).get("dateTime")
            end_raw = ev.get("end", {}).get("dateTime")
            if not start_raw or not end_raw:
                skipped += 1
                continue

            start_dt = parse_iso_datetime(start_raw, tz_name).astimezone(get_zoneinfo(tz_name))
            end_dt = parse_iso_datetime(end_raw, tz_name).astimezone(get_zoneinfo(tz_name))
            duration = max(5, int((end_dt - start_dt).total_seconds() // 60))
            attendees = [a.get("email") for a in ev.get("attendees", []) if a.get("email")]
            meet_link = self.extract_meet_link(ev)

            query_or = [{"external_event_id": ext_id}]
            if ical_uid:
                query_or.append({"ical_uid": ical_uid})
            existing = db.meetings.find_one({"user_id": user_id, "$or": query_or})

            if existing:
                db.meetings.update_one(
                    {"id": existing["id"]},
                    {
                        "$set": {
                            "title": ev.get("summary") or existing.get("title"),
                            "date": start_dt.strftime("%Y-%m-%d"),
                            "start_time": start_dt.strftime("%H:%M"),
                            "end_time": end_dt.strftime("%H:%M"),
                            "duration_minutes": duration,
                            "start_datetime": start_dt.isoformat(),
                            "end_datetime": end_dt.isoformat(),
                            "attendees": attendees,
                            "meet_link": meet_link or existing.get("meet_link"),
                            "external_event_id": ext_id,
                            "ical_uid": ical_uid,
                            "calendar_synced": True,
                            "updated_at": now_utc(),
                        }
                    },
                )
                updated += 1
            else:
                now = now_utc()
                organizer = ev.get("organizer", {}) or {}
                doc = {
                    "id": str(uuid.uuid4()),
                    "user_id": user_id,
                    "title": ev.get("summary") or "Untitled Event",
                    "date": start_dt.strftime("%Y-%m-%d"),
                    "start_time": start_dt.strftime("%H:%M"),
                    "end_time": end_dt.strftime("%H:%M"),
                    "duration_minutes": duration,
                    "start_datetime": start_dt.isoformat(),
                    "end_datetime": end_dt.isoformat(),
                    "timezone": tz_name,
                    "attendees": attendees,
                    "participant_names": [],
                    "platform": "Google Meet" if meet_link else ("In-person" if ev.get("location") else "Google Calendar"),
                    "description": ev.get("description") or "",
                    "location": ev.get("location") or "",
                    "meet_link": meet_link,
                    "external_event_id": ext_id,
                    "ical_uid": ical_uid,
                    "source": "calendar_invite",
                    "source_email_id": None,
                    "source_sender": organizer.get("email"),
                    "source_subject": ev.get("summary"),
                    "intent": "meeting_invitation",
                    "status": "scheduled",
                    "needs_clarification": False,
                    "clarification_questions": [],
                    "conflicts": [],
                    "suggested_slots": [],
                    "calendar_synced": True,
                    "ai_confidence": 1.0,
                    "ai_reasoning": "Synced directly from Google Calendar invitation.",
                    "created_at": now,
                    "updated_at": now,
                }
                db.meetings.insert_one(doc)
                imported += 1

        return {"imported": imported, "updated": updated, "skipped": skipped, "total": len(events)}


calendar_service = CalendarService()
