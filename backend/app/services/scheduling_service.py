import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from app.database.mongodb import get_db
from app.schemas.meeting import MeetingExtractionResult
from app.schemas.user import AutomationPreferences
from app.services.calendar_service import calendar_service
from app.utils.datetime_utils import (
    combine_date_time,
    find_available_slots,
    get_zoneinfo,
    intervals_overlap,
    now_utc,
    parse_iso_datetime,
)

logger = logging.getLogger(__name__)


def clean_doc(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not doc:
        return None
    copy = dict(doc)
    copy.pop("_id", None)
    return copy


def log_automation_event(
    user_id: str,
    action: str,
    message: str,
    status: str = "success",
    actor: str = "meetmind_agent",
    meeting_id: Optional[str] = None,
    email_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    db = get_db()
    entry = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "action": action,
        "actor": actor,
        "status": status,
        "message": message,
        "meeting_id": meeting_id,
        "email_id": email_id,
        "metadata": metadata or {},
        "created_at": now_utc(),
    }
    db.automation_logs.insert_one(entry)
    return clean_doc(entry) or entry


class SchedulingService:
    def get_user_preferences(self, user: Dict[str, Any]) -> AutomationPreferences:
        raw = user.get("automation") or {}
        try:
            return AutomationPreferences.model_validate(raw)
        except Exception:
            return AutomationPreferences()

    def get_busy_intervals(
        self,
        user_id: str,
        search_date: str,
        tz_name: str = "Asia/Kolkata",
        exclude_meeting_id: Optional[str] = None,
    ) -> List[Tuple[datetime, datetime]]:
        db = get_db()
        tz = get_zoneinfo(tz_name)
        day_start, day_end = combine_date_time(search_date, "00:00", duration_minutes=24 * 60, tz_name=tz_name)

        intervals: List[Tuple[datetime, datetime]] = []
        cursor = db.meetings.find(
            {
                "user_id": user_id,
                "date": search_date,
                "status": {"$in": ["scheduled", "rescheduled"]},
            }
        )
        for m in cursor:
            if exclude_meeting_id and m.get("id") == exclude_meeting_id:
                continue
            if m.get("start_datetime") and m.get("end_datetime"):
                intervals.append(
                    (
                        parse_iso_datetime(m["start_datetime"], tz_name).astimezone(tz),
                        parse_iso_datetime(m["end_datetime"], tz_name).astimezone(tz),
                    )
                )

        if calendar_service.is_connected(user_id):
            try:
                gcal_busy = calendar_service.get_busy_intervals(user_id, day_start, day_end, tz_name)
                intervals.extend(gcal_busy)
            except Exception as exc:
                logger.warning("Could not fetch Google Calendar busy intervals: %s", exc)

        return intervals

    def find_conflicts(
        self,
        user_id: str,
        start_dt: datetime,
        end_dt: datetime,
        tz_name: str = "Asia/Kolkata",
        exclude_meeting_id: Optional[str] = None,
        buffer_minutes: int = 0,
    ) -> List[Dict[str, Any]]:
        db = get_db()
        buf = timedelta(minutes=max(0, buffer_minutes))
        check_start = start_dt - buf
        check_end = end_dt + buf

        conflicts: List[Dict[str, Any]] = []
        seen_ext_ids = set()

        cursor = db.meetings.find(
            {
                "user_id": user_id,
                "status": {"$in": ["scheduled", "rescheduled"]},
                "start_datetime": {"$ne": None},
                "end_datetime": {"$ne": None},
            }
        )
        for m in cursor:
            if exclude_meeting_id and m.get("id") == exclude_meeting_id:
                continue
            m_start = parse_iso_datetime(m["start_datetime"], tz_name)
            m_end = parse_iso_datetime(m["end_datetime"], tz_name)
            if intervals_overlap(check_start, check_end, m_start, m_end):
                if m.get("external_event_id"):
                    seen_ext_ids.add(m["external_event_id"])
                conflicts.append(
                    {
                        "source": "meetmind",
                        "id": m["id"],
                        "title": m["title"],
                        "start_datetime": m["start_datetime"],
                        "end_datetime": m["end_datetime"],
                    }
                )

        if calendar_service.is_connected(user_id):
            try:
                gcal_conflicts = calendar_service.detect_conflicts(
                    user_id=user_id,
                    start_dt=check_start,
                    end_dt=check_end,
                    tz_name=tz_name,
                )
                for gc in gcal_conflicts:
                    if gc.get("id") not in seen_ext_ids:
                        conflicts.append(gc)
            except Exception as exc:
                logger.warning("Google Calendar conflict check skipped: %s", exc)

        return conflicts

    def suggest_alternatives(
        self,
        user_id: str,
        search_date: str,
        duration_minutes: int,
        prefs: AutomationPreferences,
        tz_name: str = "Asia/Kolkata",
        max_suggestions: int = 5,
    ) -> List[Dict[str, str]]:
        busy = self.get_busy_intervals(user_id, search_date, tz_name)
        return find_available_slots(
            busy_intervals=busy,
            search_date=search_date,
            duration_minutes=duration_minutes,
            tz_name=tz_name,
            work_start_hour=prefs.working_hours_start,
            work_end_hour=prefs.working_hours_end,
            max_suggestions=max_suggestions,
        )

    def find_duplicate_meeting(
        self,
        user_id: str,
        title: str,
        start_datetime: Optional[str],
        source_email_id: Optional[str] = None,
        external_event_id: Optional[str] = None,
        ical_uid: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        db = get_db()
        if external_event_id:
            dup = db.meetings.find_one({"user_id": user_id, "external_event_id": external_event_id})
            if dup:
                return clean_doc(dup)
        if ical_uid:
            dup = db.meetings.find_one({"user_id": user_id, "ical_uid": ical_uid})
            if dup:
                return clean_doc(dup)
        if source_email_id:
            dup = db.meetings.find_one({"user_id": user_id, "source_email_id": source_email_id})
            if dup:
                return clean_doc(dup)
        if start_datetime and title:
            dup = db.meetings.find_one(
                {
                    "user_id": user_id,
                    "title": {"$regex": f"^{title.strip()}$", "$options": "i"},
                    "start_datetime": start_datetime,
                    "status": {"$nin": ["cancelled", "rejected"]},
                }
            )
            if dup:
                return clean_doc(dup)
        return None

    def should_auto_schedule(
        self,
        user: Dict[str, Any],
        prefs: AutomationPreferences,
        attendees: List[str],
        source: str,
        is_external_invite: bool = False,
    ) -> bool:
        if prefs.mode == "approval":
            return False
        if is_external_invite and prefs.require_approval_for_external_invites:
            return False
        if prefs.mode == "automatic":
            return True

        # Hybrid mode
        user_domain = user.get("email", "").split("@")[-1].lower() if "@" in user.get("email", "") else ""
        trusted = {d.lower().lstrip("@") for d in prefs.trusted_domains}
        if user_domain:
            trusted.add(user_domain)

        if source == "chat":
            # Direct user chat command in hybrid mode can schedule cleanly
            return True
        if not attendees:
            return prefs.auto_schedule_internal_only
        all_trusted = all(
            ("@" in addr and addr.split("@")[-1].lower() in trusted)
            for addr in attendees
        )
        return all_trusted if prefs.auto_schedule_internal_only else prefs.auto_schedule_known_contacts

    def find_matching_meeting_by_hint(
        self,
        user_id: str,
        hint: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        db = get_db()
        active_query: Dict[str, Any] = {
            "user_id": user_id,
            "status": {"$in": ["scheduled", "rescheduled", "pending_approval", "conflict"]},
        }
        if hint:
            import re
            pattern = re.escape(hint.strip())
            exact = db.meetings.find_one(
                {**active_query, "title": {"$regex": pattern, "$options": "i"}},
                sort=[("start_datetime", 1)],
            )
            if exact:
                return clean_doc(exact)
            # Token match fallback
            tokens = [t for t in hint.split() if len(t) >= 3]
            for token in tokens:
                found = db.meetings.find_one(
                    {**active_query, "title": {"$regex": re.escape(token), "$options": "i"}},
                    sort=[("start_datetime", 1)],
                )
                if found:
                    return clean_doc(found)
        return None

    def process_extraction(
        self,
        user: Dict[str, Any],
        extraction: MeetingExtractionResult,
        source: str = "gmail",
        source_email_id: Optional[str] = None,
        source_sender: Optional[str] = None,
        source_subject: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Apply scheduling rules to an extracted meeting and persist in MongoDB."""
        db = get_db()
        user_id = user["id"]
        tz_name = user.get("timezone", "Asia/Kolkata")
        prefs = self.get_user_preferences(user)
        now = now_utc()

        duration = extraction.duration_minutes or prefs.default_duration_minutes
        platform = extraction.platform or prefs.default_platform
        title = extraction.title or source_subject or "Meeting Request"

        start_dt = None
        end_dt = None
        end_time_str = extraction.end_time
        start_iso = None
        end_iso = None

        if extraction.date and extraction.start_time:
            start_dt, end_dt = combine_date_time(
                date_str=extraction.date,
                time_str=extraction.start_time,
                duration_minutes=duration,
                tz_name=tz_name,
            )
            if extraction.end_time:
                _, explicit_end = combine_date_time(
                    date_str=extraction.date,
                    time_str=extraction.end_time,
                    duration_minutes=0,
                    tz_name=tz_name,
                )
                if explicit_end > start_dt:
                    end_dt = explicit_end
                    duration = int((end_dt - start_dt).total_seconds() // 60)
            end_time_str = end_dt.strftime("%H:%M")
            start_iso = start_dt.isoformat()
            end_iso = end_dt.isoformat()

        # Duplicate check
        duplicate = self.find_duplicate_meeting(
            user_id=user_id,
            title=title,
            start_datetime=start_iso,
            source_email_id=source_email_id,
        )
        if duplicate:
            log_automation_event(
                user_id=user_id,
                action="duplicate_skipped",
                status="skipped",
                message=f"Skipped duplicate meeting '{title}'.",
                meeting_id=duplicate["id"],
                email_id=source_email_id,
            )
            return {
                "action": "duplicate_skipped",
                "meeting": duplicate,
                "conflicts": [],
                "suggested_slots": [],
            }

        conflicts: List[Dict[str, Any]] = []
        suggested_slots: List[Dict[str, str]] = []
        calendar_synced = False
        external_event_id = None
        meet_link = None
        warnings: List[str] = []

        # Determine initial status
        if extraction.needs_clarification or not start_dt or not end_dt:
            status = "needs_clarification"
        else:
            conflicts = self.find_conflicts(
                user_id=user_id,
                start_dt=start_dt,
                end_dt=end_dt,
                tz_name=tz_name,
                buffer_minutes=prefs.buffer_minutes,
            )
            if conflicts:
                status = "conflict"
                suggested_slots = self.suggest_alternatives(
                    user_id=user_id,
                    search_date=extraction.date,
                    duration_minutes=duration,
                    prefs=prefs,
                    tz_name=tz_name,
                )
            else:
                auto_ok = self.should_auto_schedule(
                    user=user,
                    prefs=prefs,
                    attendees=extraction.attendees,
                    source=source,
                    is_external_invite=(extraction.intent == "meeting_invitation" and source == "gmail"),
                )
                if auto_ok:
                    status = "scheduled"
                    # Sync to Google Calendar if connected
                    if calendar_service.is_connected(user_id):
                        try:
                            gcal_ev = calendar_service.create_event(
                                user_id=user_id,
                                title=title,
                                start_dt=start_dt,
                                end_dt=end_dt,
                                tz_name=tz_name,
                                description=extraction.description or "",
                                location=extraction.location or "",
                                attendees=extraction.attendees,
                                create_google_meet=(platform.lower() == "google meet"),
                            )
                            external_event_id = gcal_ev.get("id")
                            meet_link = calendar_service.extract_meet_link(gcal_ev)
                            calendar_synced = True
                        except Exception as exc:
                            logger.warning("Auto Google Calendar sync failed: %s", exc)
                            warnings.append(f"Saved locally; Google Calendar sync failed: {exc}")
                    else:
                        warnings.append(
                            "Google Calendar is not connected yet. Saved locally in MeetMind AI."
                        )
                else:
                    status = "pending_approval"

        meeting_doc = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "title": title,
            "date": extraction.date,
            "start_time": extraction.start_time,
            "end_time": end_time_str,
            "duration_minutes": duration,
            "start_datetime": start_iso,
            "end_datetime": end_iso,
            "timezone": tz_name,
            "attendees": extraction.attendees,
            "participant_names": extraction.participant_names,
            "platform": platform,
            "description": extraction.description or "",
            "location": extraction.location or "",
            "meet_link": meet_link,
            "external_event_id": external_event_id,
            "ical_uid": None,
            "source": source,
            "source_email_id": source_email_id,
            "source_sender": source_sender,
            "source_subject": source_subject,
            "intent": extraction.intent,
            "status": status,
            "needs_clarification": status == "needs_clarification",
            "clarification_questions": extraction.clarification_questions,
            "conflicts": conflicts,
            "suggested_slots": suggested_slots,
            "calendar_synced": calendar_synced,
            "ai_confidence": extraction.confidence,
            "ai_reasoning": extraction.reasoning,
            "created_at": now,
            "updated_at": now,
        }
        db.meetings.insert_one(meeting_doc)

        log_automation_event(
            user_id=user_id,
            action=f"meeting_{status}",
            status="warning" if status in ("conflict", "needs_clarification") else "success",
            message=f"Meeting '{title}' created with status '{status}' from {source}.",
            meeting_id=meeting_doc["id"],
            email_id=source_email_id,
            metadata={
                "intent": extraction.intent,
                "mode": prefs.mode,
                "calendar_synced": calendar_synced,
                "conflict_count": len(conflicts),
            },
        )

        return {
            "action": status,
            "meeting": clean_doc(meeting_doc),
            "conflicts": conflicts,
            "suggested_slots": suggested_slots,
            "warnings": warnings,
        }


scheduling_service = SchedulingService()
