import base64
import logging
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.core.config import settings
from app.database.mongodb import get_db
from app.services.calendar_service import GoogleIntegrationError, get_google_credentials_for_user
from app.utils.datetime_utils import now_utc

logger = logging.getLogger(__name__)


def _extract_body_from_payload(payload: Dict[str, Any]) -> str:
    """Recursively decode plain text (or stripped HTML fallback) from Gmail MIME payload."""
    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data")

    if mime_type == "text/plain" and body_data:
        return base64.urlsafe_b64decode(body_data.encode("utf-8")).decode("utf-8", errors="replace")

    parts = payload.get("parts") or []
    plain_parts: List[str] = []
    html_parts: List[str] = []
    for part in parts:
        sub_mime = part.get("mimeType", "")
        if sub_mime == "text/plain":
            data = part.get("body", {}).get("data")
            if data:
                plain_parts.append(base64.urlsafe_b64decode(data.encode("utf-8")).decode("utf-8", errors="replace"))
        elif sub_mime == "text/html":
            data = part.get("body", {}).get("data")
            if data:
                html_parts.append(base64.urlsafe_b64decode(data.encode("utf-8")).decode("utf-8", errors="replace"))
        elif sub_mime.startswith("multipart/"):
            nested = _extract_body_from_payload(part)
            if nested:
                plain_parts.append(nested)

    if plain_parts:
        return "\n".join(plain_parts).strip()
    if html_parts:
        import re
        raw_html = "\n".join(html_parts)
        text = re.sub(r"<[^>]+>", " ", raw_html)
        return re.sub(r"\s+", " ", text).strip()
    if body_data:
        return base64.urlsafe_b64decode(body_data.encode("utf-8")).decode("utf-8", errors="replace")
    return ""


def _get_header(headers: List[Dict[str, str]], name: str) -> str:
    target = name.lower()
    for h in headers:
        if h.get("name", "").lower() == target:
            return h.get("value", "")
    return ""


class GmailService:
    def _build_service(self, user_id: str):
        creds = get_google_credentials_for_user(user_id)
        return build("gmail", "v1", credentials=creds, cache_discovery=False)

    def setup_watch(self, user_id: str) -> Dict[str, Any]:
        """Register Gmail push notifications with Google Cloud Pub/Sub."""
        if not settings.is_pubsub_configured:
            raise GoogleIntegrationError(
                "GMAIL_PUBSUB_TOPIC is not configured in backend/.env. "
                "Set it to projects/<PROJECT_ID>/topics/<TOPIC_NAME>."
            )
        service = self._build_service(user_id)
        request_body = {
            "topicName": settings.gmail_pubsub_topic,
            "labelIds": ["INBOX"],
            "labelFilterAction": "include",
        }
        response = service.users().watch(userId="me", body=request_body).execute()
        history_id = str(response.get("historyId", ""))
        expiration_ms = response.get("expiration")
        expiration_iso = None
        if expiration_ms:
            exp_dt = datetime.fromtimestamp(int(expiration_ms) / 1000.0, tz=timezone.utc)
            expiration_iso = exp_dt.isoformat()

        db = get_db()
        db.integrations.update_one(
            {"user_id": user_id, "provider": "google"},
            {
                "$set": {
                    "watch_active": True,
                    "history_id": history_id,
                    "watch_expiration": expiration_iso,
                    "updated_at": now_utc(),
                }
            },
        )
        return {
            "history_id": history_id,
            "expiration": expiration_iso,
            "topic": settings.gmail_pubsub_topic,
        }

    def stop_watch(self, user_id: str) -> None:
        service = self._build_service(user_id)
        service.users().stop(userId="me").execute()
        db = get_db()
        db.integrations.update_one(
            {"user_id": user_id, "provider": "google"},
            {"$set": {"watch_active": False, "updated_at": now_utc()}},
        )

    def needs_watch_renewal(self, integration_record: Dict[str, Any]) -> bool:
        exp_str = integration_record.get("watch_expiration")
        if not exp_str:
            return True
        try:
            exp_dt = datetime.fromisoformat(exp_str.replace("Z", "+00:00"))
            threshold = now_utc() + timedelta(hours=settings.watch_renewal_hours_before_expiry)
            return exp_dt <= threshold
        except ValueError:
            return True

    def fetch_message(self, user_id: str, message_id: str) -> Dict[str, Any]:
        service = self._build_service(user_id)
        msg = service.users().messages().get(userId="me", id=message_id, format="full").execute()
        payload = msg.get("payload", {})
        headers = payload.get("headers", [])
        date_raw = _get_header(headers, "Date")
        received_iso = None
        if date_raw:
            try:
                received_iso = parsedate_to_datetime(date_raw).astimezone(timezone.utc).isoformat()
            except Exception:
                received_iso = None

        return {
            "email_id": msg.get("id"),
            "thread_id": msg.get("threadId"),
            "sender": _get_header(headers, "From"),
            "to": _get_header(headers, "To"),
            "subject": _get_header(headers, "Subject"),
            "snippet": msg.get("snippet", ""),
            "body": _extract_body_from_payload(payload),
            "received_at": received_iso,
            "labels": msg.get("labelIds", []),
        }

    def fetch_new_message_ids_from_history(
        self,
        user_id: str,
        start_history_id: str,
    ) -> Dict[str, Any]:
        """Fetch newly added message IDs since the given Gmail historyId."""
        service = self._build_service(user_id)
        message_ids: List[str] = []
        latest_history_id = start_history_id
        page_token: Optional[str] = None

        try:
            while True:
                res = (
                    service.users()
                    .history()
                    .list(
                        userId="me",
                        startHistoryId=start_history_id,
                        historyTypes=["messageAdded"],
                        labelId="INBOX",
                        pageToken=page_token,
                    )
                    .execute()
                )
                latest_history_id = str(res.get("historyId", latest_history_id))
                for record in res.get("history", []):
                    for added in record.get("messagesAdded", []):
                        msg = added.get("message", {})
                        mid = msg.get("id")
                        if mid and mid not in message_ids:
                            message_ids.append(mid)
                page_token = res.get("nextPageToken")
                if not page_token:
                    break
        except HttpError as exc:
            if exc.resp.status == 404:
                # History ID expired — fall back to recent inbox list
                logger.warning("Gmail historyId %s expired for user %s; falling back to recent inbox.", start_history_id, user_id)
                recent = self.list_recent_message_ids(user_id, max_results=15)
                profile = service.users().getProfile(userId="me").execute()
                return {
                    "message_ids": recent,
                    "latest_history_id": str(profile.get("historyId", start_history_id)),
                    "history_expired": True,
                }
            raise

        return {
            "message_ids": message_ids,
            "latest_history_id": latest_history_id,
            "history_expired": False,
        }

    def list_recent_message_ids(
        self,
        user_id: str,
        max_results: int = 15,
        query: str = "in:inbox newer_than:7d",
    ) -> List[str]:
        service = self._build_service(user_id)
        res = (
            service.users()
            .messages()
            .list(userId="me", q=query, maxResults=max_results)
            .execute()
        )
        return [m["id"] for m in res.get("messages", []) if m.get("id")]

    def is_already_processed(self, user_id: str, email_id: str) -> bool:
        db = get_db()
        return db.processed_emails.find_one({"user_id": user_id, "email_id": email_id}) is not None


gmail_service = GmailService()
