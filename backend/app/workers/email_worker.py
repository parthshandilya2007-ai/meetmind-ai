import asyncio
import logging
from typing import Any, Dict, List

from app.agent.meeting_agent import meeting_agent
from app.core.config import settings
from app.database.mongodb import get_db
from app.services.gemini_service import gemini_service
from app.services.gmail_service import gmail_service
from app.services.scheduling_service import log_automation_event
from app.utils.datetime_utils import now_utc

logger = logging.getLogger(__name__)


def process_gmail_messages(user_id: str, message_ids: List[str]) -> Dict[str, Any]:
    """Fetch, deduplicate, analyze, and record Gmail messages for a user."""
    db = get_db()
    user = db.users.find_one({"id": user_id})
    if not user:
        return {"processed": 0, "skipped": 0, "errors": 0, "meetings_detected": 0}
    user.pop("_id", None)
    user.pop("password_hash", None)

    if not gemini_service.is_configured:
        logger.warning("Skipping email analysis for user %s: GEMINI_API_KEY not configured.", user_id)
        return {
            "processed": 0,
            "skipped": len(message_ids),
            "errors": 0,
            "meetings_detected": 0,
            "warning": "GEMINI_API_KEY is not configured.",
        }

    processed = 0
    skipped = 0
    errors = 0
    meetings_detected = 0

    for mid in message_ids:
        try:
            if gmail_service.is_already_processed(user_id, mid):
                skipped += 1
                continue
            msg = gmail_service.fetch_message(user_id, mid)
            res = meeting_agent.analyze_email(
                user=user,
                sender=msg.get("sender", ""),
                subject=msg.get("subject", ""),
                body=msg.get("body") or msg.get("snippet", ""),
                email_id=msg["email_id"],
                thread_id=msg.get("thread_id"),
                received_at=msg.get("received_at"),
                save_as_processed=True,
            )
            if res.get("skipped"):
                skipped += 1
            else:
                processed += 1
                if res.get("extraction", {}).get("meeting_detected"):
                    meetings_detected += 1
        except Exception as exc:
            errors += 1
            logger.exception("Failed to process Gmail message %s for user %s: %s", mid, user_id, exc)
            log_automation_event(
                user_id=user_id,
                action="email_process_error",
                status="error",
                message=f"Error processing email {mid}: {exc}",
                email_id=mid,
            )

    db.integrations.update_one(
        {"user_id": user_id, "provider": "google"},
        {"$set": {"last_sync_at": now_utc().isoformat(), "updated_at": now_utc()}},
    )
    return {
        "processed": processed,
        "skipped": skipped,
        "errors": errors,
        "meetings_detected": meetings_detected,
    }


def process_pubsub_history_notification(email_address: str, new_history_id: str) -> Dict[str, Any]:
    """Handle Gmail Pub/Sub push notification for a connected Google account."""
    db = get_db()
    integration = db.integrations.find_one(
        {"provider": "google", "connected": True, "email": email_address.lower()}
    )
    if not integration:
        integration = db.integrations.find_one(
            {"provider": "google", "connected": True, "email": {"$regex": f"^{email_address}$", "$options": "i"}}
        )
    if not integration:
        logger.warning("Pub/Sub notification for unknown connected email: %s", email_address)
        return {"status": "ignored", "reason": "No matching connected user"}

    user_id = integration["user_id"]
    start_history_id = integration.get("history_id") or new_history_id

    history_res = gmail_service.fetch_new_message_ids_from_history(user_id, start_history_id)
    message_ids = history_res.get("message_ids", [])
    latest_history_id = history_res.get("latest_history_id", new_history_id)

    db.integrations.update_one(
        {"user_id": user_id, "provider": "google"},
        {"$set": {"history_id": latest_history_id, "updated_at": now_utc()}},
    )

    stats = process_gmail_messages(user_id, message_ids) if message_ids else {
        "processed": 0, "skipped": 0, "errors": 0, "meetings_detected": 0
    }
    return {"status": "ok", "user_id": user_id, "history_id": latest_history_id, **stats}


def run_backup_sync_for_user(user_id: str, max_results: int = 15) -> Dict[str, Any]:
    """Backup sync mechanism for missed push notifications or unsubscribed accounts."""
    message_ids = gmail_service.list_recent_message_ids(user_id, max_results=max_results)
    return process_gmail_messages(user_id, message_ids)


async def background_maintenance_loop(stop_event: asyncio.Event) -> None:
    """Periodic watch-renewal and backup sync loop when ENABLE_BACKGROUND_WORKER=true."""
    interval_seconds = max(60, settings.backup_sync_interval_minutes * 60)
    logger.info("MeetMind background worker started (interval: %ss)", interval_seconds)
    while not stop_event.is_set():
        try:
            db = get_db()
            connected = list(db.integrations.find({"provider": "google", "connected": True}))
            for integration in connected:
                user_id = integration["user_id"]
                if settings.is_pubsub_configured and gmail_service.needs_watch_renewal(integration):
                    try:
                        await asyncio.to_thread(gmail_service.setup_watch, user_id)
                        log_automation_event(
                            user_id=user_id,
                            action="gmail_watch_renewed",
                            message="Automatically renewed expiring Gmail Pub/Sub watch subscription.",
                        )
                    except Exception as exc:
                        logger.warning("Failed to renew Gmail watch for %s: %s", user_id, exc)
                try:
                    await asyncio.to_thread(run_backup_sync_for_user, user_id, 10)
                except Exception as exc:
                    logger.warning("Backup Gmail sync failed for %s: %s", user_id, exc)
        except Exception as exc:
            logger.debug("Background worker cycle skipped (DB unavailable or error): %s", exc)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except asyncio.TimeoutError:
            continue
