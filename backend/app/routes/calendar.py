from datetime import timedelta
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.config import settings
from app.core.security import get_current_user
from app.database.mongodb import get_db
from app.services.calendar_service import GoogleIntegrationError, calendar_service
from app.services.scheduling_service import log_automation_event, scheduling_service
from app.utils.datetime_utils import combine_date_time, now_in_tz, now_utc

router = APIRouter(prefix="/api/calendar", tags=["Google Calendar"])


@router.get("/status")
def get_calendar_status(current_user: Dict[str, Any] = Depends(get_current_user)):
    db = get_db()
    rec = db.integrations.find_one({"user_id": current_user["id"], "provider": "google"}) or {}
    return {
        "provider": "google_calendar",
        "connected": bool(rec.get("connected")),
        "email": rec.get("email"),
        "scopes": rec.get("scopes", []),
        "configured_in_env": settings.is_google_oauth_configured,
    }


@router.get("/events")
def list_calendar_events(
    days_ahead: int = Query(default=30, ge=1, le=90),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    try:
        events = calendar_service.list_events(
            user_id=current_user["id"],
            time_min=now_utc() - timedelta(days=1),
            time_max=now_utc() + timedelta(days=days_ahead),
        )
        return {"events": events}
    except GoogleIntegrationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Calendar API error: {exc}")


@router.get("/availability")
def check_availability(
    date: str = Query(..., description="YYYY-MM-DD"),
    start_time: Optional[str] = Query(default=None, description="HH:MM"),
    duration_minutes: int = Query(default=30, ge=10, le=480),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    tz_name = current_user.get("timezone", "Asia/Kolkata")
    prefs = scheduling_service.get_user_preferences(current_user)
    try:
        suggested = scheduling_service.suggest_alternatives(
            user_id=current_user["id"],
            search_date=date,
            duration_minutes=duration_minutes,
            prefs=prefs,
            tz_name=tz_name,
            max_suggestions=8,
        )
        conflicts = []
        is_free = True
        if start_time:
            start_dt, end_dt = combine_date_time(date, start_time, duration_minutes, tz_name)
            conflicts = scheduling_service.find_conflicts(
                user_id=current_user["id"],
                start_dt=start_dt,
                end_dt=end_dt,
                tz_name=tz_name,
                buffer_minutes=prefs.buffer_minutes,
            )
            is_free = len(conflicts) == 0
        return {
            "date": date,
            "start_time": start_time,
            "duration_minutes": duration_minutes,
            "timezone": tz_name,
            "is_free": is_free,
            "conflicts": conflicts,
            "available_slots": suggested,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date/time: {exc}")


@router.post("/sync")
def sync_calendar_invitations(current_user: Dict[str, Any] = Depends(get_current_user)):
    tz_name = current_user.get("timezone", "Asia/Kolkata")
    try:
        stats = calendar_service.sync_invitations_to_db(current_user["id"], tz_name=tz_name)
        log_automation_event(
            user_id=current_user["id"],
            action="calendar_synced",
            actor="user",
            message=(
                f"Synced Google Calendar events: {stats['imported']} imported, "
                f"{stats['updated']} updated, {stats['skipped']} skipped."
            ),
        )
        return stats
    except GoogleIntegrationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Calendar sync error: {exc}")
