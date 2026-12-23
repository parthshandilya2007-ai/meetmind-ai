from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.agent.meeting_agent import meeting_agent
from app.core.config import settings
from app.core.security import get_current_user
from app.database.mongodb import get_db
from app.schemas.integration import EmailAnalyzeRequest
from app.services.calendar_service import GoogleIntegrationError
from app.services.gemini_service import GeminiNotConfiguredError
from app.services.gmail_service import gmail_service
from app.services.scheduling_service import clean_doc, log_automation_event
from app.workers.email_worker import run_backup_sync_for_user

router = APIRouter(prefix="/api/gmail", tags=["Gmail Monitoring"])


@router.get("/status")
def get_gmail_status(current_user: Dict[str, Any] = Depends(get_current_user)):
    db = get_db()
    rec = db.integrations.find_one({"user_id": current_user["id"], "provider": "google"}) or {}
    return {
        "provider": "gmail",
        "connected": bool(rec.get("connected")),
        "email": rec.get("email"),
        "scopes": rec.get("scopes", []),
        "watch_active": bool(rec.get("watch_active")),
        "watch_expiration": rec.get("watch_expiration"),
        "history_id": rec.get("history_id"),
        "last_sync_at": rec.get("last_sync_at"),
        "configured_in_env": settings.is_google_oauth_configured,
        "pubsub_configured": settings.is_pubsub_configured,
        "needs_watch_renewal": gmail_service.needs_watch_renewal(rec) if rec.get("connected") else False,
    }


@router.get("/activity")
def get_email_activity(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = get_db()
    cursor = (
        db.processed_emails.find({"user_id": current_user["id"]})
        .sort("processed_at", -1)
        .limit(limit)
    )
    return {"emails": [clean_doc(doc) for doc in cursor]}


@router.post("/watch")
def start_or_refresh_watch(current_user: Dict[str, Any] = Depends(get_current_user)):
    try:
        result = gmail_service.setup_watch(current_user["id"])
        log_automation_event(
            user_id=current_user["id"],
            action="gmail_watch_enabled",
            actor="user",
            message=f"Enabled Gmail Pub/Sub watch (historyId: {result['history_id']}).",
        )
        return result
    except GoogleIntegrationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Gmail watch error: {exc}")


@router.post("/sync")
def trigger_backup_sync(
    max_results: int = Query(default=15, ge=1, le=50),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    try:
        stats = run_backup_sync_for_user(current_user["id"], max_results=max_results)
        log_automation_event(
            user_id=current_user["id"],
            action="gmail_backup_sync",
            actor="user",
            message=(
                f"Backup Gmail sync completed: {stats['processed']} processed, "
                f"{stats['meetings_detected']} meetings detected, {stats['skipped']} skipped."
            ),
        )
        return stats
    except GoogleIntegrationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Gmail sync error: {exc}")


@router.post("/analyze")
def analyze_email_payload(
    payload: EmailAnalyzeRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Run Gemini meeting detection on a supplied email text and optionally record it."""
    try:
        return meeting_agent.analyze_email(
            user=current_user,
            sender=payload.sender,
            subject=payload.subject,
            body=payload.body,
            email_id=payload.email_id,
            save_as_processed=payload.save_as_processed,
        )
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Analysis failed: {exc}")
