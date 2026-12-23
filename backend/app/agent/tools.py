from datetime import timedelta
from typing import Any, Dict, List, Optional

from app.database.mongodb import get_db
from app.services.calendar_service import calendar_service
from app.services.scheduling_service import clean_doc, log_automation_event, scheduling_service
from app.utils.datetime_utils import (
    combine_date_time,
    format_human_datetime,
    now_in_tz,
    now_utc,
)


def tool_list_upcoming_meetings(user: Dict[str, Any], limit: int = 10) -> List[Dict[str, Any]]:
    db = get_db()
    tz_name = user.get("timezone", "Asia/Kolkata")
    today_str = now_in_tz(tz_name).strftime("%Y-%m-%d")
    cursor = (
        db.meetings.find(
            {
                "user_id": user["id"],
                "status": {"$in": ["scheduled", "rescheduled", "pending_approval", "conflict"]},
                "$or": [{"date": {"$gte": today_str}}, {"date": None}],
            }
        )
        .sort([("start_datetime", 1), ("created_at", -1)])
        .limit(limit)
    )
    return [clean_doc(doc) for doc in cursor if doc]


def tool_find_free_slots(
    user: Dict[str, Any],
    search_date: Optional[str] = None,
    duration_minutes: Optional[int] = None,
    max_suggestions: int = 5,
) -> Dict[str, Any]:
    tz_name = user.get("timezone", "Asia/Kolkata")
    prefs = scheduling_service.get_user_preferences(user)
    target_date = search_date or (now_in_tz(tz_name) + timedelta(days=1)).strftime("%Y-%m-%d")
    duration = duration_minutes or prefs.default_duration_minutes

    slots = scheduling_service.suggest_alternatives(
        user_id=user["id"],
        search_date=target_date,
        duration_minutes=duration,
        prefs=prefs,
        tz_name=tz_name,
        max_suggestions=max_suggestions,
    )
    return {
        "date": target_date,
        "duration_minutes": duration,
        "timezone": tz_name,
        "slots": slots,
    }


def tool_cancel_meeting(
    user: Dict[str, Any],
    meeting: Dict[str, Any],
    reason: str = "Cancelled by request",
    respect_approval_rules: bool = True,
    source: str = "chat",
) -> Dict[str, Any]:
    db = get_db()
    prefs = scheduling_service.get_user_preferences(user)
    user_id = user["id"]

    if (
        respect_approval_rules
        and source != "manual"
        and prefs.mode == "approval"
        and prefs.require_approval_for_cancellations
        and meeting.get("status") in ("scheduled", "rescheduled")
    ):
        db.meetings.update_one(
            {"id": meeting["id"], "user_id": user_id},
            {
                "$set": {
                    "pending_action": "cancel",
                    "pending_reason": reason,
                    "updated_at": now_utc(),
                }
            },
        )
        log_automation_event(
            user_id=user_id,
            action="cancel_pending_approval",
            status="warning",
            message=f"Cancellation of '{meeting['title']}' queued for approval ({source}).",
            meeting_id=meeting["id"],
        )
        updated = clean_doc(db.meetings.find_one({"id": meeting["id"]}))
        return {"executed": False, "requires_approval": True, "meeting": updated, "warnings": []}

    warnings: List[str] = []
    if meeting.get("external_event_id") and calendar_service.is_connected(user_id):
        try:
            calendar_service.cancel_event(user_id, meeting["external_event_id"])
        except Exception as exc:
            warnings.append(f"Updated locally, but Google Calendar cancellation failed: {exc}")

    db.meetings.update_one(
        {"id": meeting["id"], "user_id": user_id},
        {
            "$set": {
                "status": "cancelled",
                "cancellation_reason": reason,
                "pending_action": None,
                "updated_at": now_utc(),
            }
        },
    )
    log_automation_event(
        user_id=user_id,
        action="meeting_cancelled",
        message=f"Cancelled meeting '{meeting['title']}'. Reason: {reason}",
        meeting_id=meeting["id"],
    )
    updated = clean_doc(db.meetings.find_one({"id": meeting["id"]}))
    return {"executed": True, "requires_approval": False, "meeting": updated, "warnings": warnings}


def tool_reschedule_meeting(
    user: Dict[str, Any],
    meeting: Dict[str, Any],
    new_date: str,
    new_start_time: str,
    new_duration_minutes: Optional[int] = None,
    source: str = "chat",
    respect_approval_rules: bool = True,
) -> Dict[str, Any]:
    db = get_db()
    user_id = user["id"]
    tz_name = user.get("timezone", "Asia/Kolkata")
    prefs = scheduling_service.get_user_preferences(user)
    duration = new_duration_minutes or meeting.get("duration_minutes") or prefs.default_duration_minutes

    start_dt, end_dt = combine_date_time(new_date, new_start_time, duration, tz_name)
    conflicts = scheduling_service.find_conflicts(
        user_id=user_id,
        start_dt=start_dt,
        end_dt=end_dt,
        tz_name=tz_name,
        exclude_meeting_id=meeting["id"],
        buffer_minutes=prefs.buffer_minutes,
    )
    if conflicts:
        alternatives = scheduling_service.suggest_alternatives(
            user_id=user_id,
            search_date=new_date,
            duration_minutes=duration,
            prefs=prefs,
            tz_name=tz_name,
        )
        return {
            "executed": False,
            "conflict": True,
            "conflicts": conflicts,
            "suggested_slots": alternatives,
            "meeting": meeting,
            "warnings": [],
        }

    if (
        respect_approval_rules
        and source != "manual"
        and prefs.mode == "approval"
        and prefs.require_approval_for_reschedules
        and meeting.get("status") in ("scheduled", "rescheduled")
    ):
        db.meetings.update_one(
            {"id": meeting["id"], "user_id": user_id},
            {
                "$set": {
                    "pending_action": "reschedule",
                    "pending_date": new_date,
                    "pending_start_time": new_start_time,
                    "pending_duration_minutes": duration,
                    "updated_at": now_utc(),
                }
            },
        )
        log_automation_event(
            user_id=user_id,
            action="reschedule_pending_approval",
            status="warning",
            message=(
                f"Reschedule request for '{meeting['title']}' to "
                f"{format_human_datetime(start_dt.isoformat(), tz_name)} awaits approval."
            ),
            meeting_id=meeting["id"],
        )
        updated = clean_doc(db.meetings.find_one({"id": meeting["id"]}))
        return {
            "executed": False,
            "requires_approval": True,
            "conflict": False,
            "meeting": updated,
            "suggested_slots": [],
            "warnings": [],
        }

    warnings: List[str] = []
    if meeting.get("external_event_id") and calendar_service.is_connected(user_id):
        try:
            calendar_service.update_event(
                user_id=user_id,
                event_id=meeting["external_event_id"],
                updates={
                    "start_datetime": start_dt.isoformat(),
                    "end_datetime": end_dt.isoformat(),
                },
                tz_name=tz_name,
            )
        except Exception as exc:
            warnings.append(f"Updated locally, but Google Calendar update failed: {exc}")

    db.meetings.update_one(
        {"id": meeting["id"], "user_id": user_id},
        {
            "$set": {
                "date": new_date,
                "start_time": start_dt.strftime("%H:%M"),
                "end_time": end_dt.strftime("%H:%M"),
                "duration_minutes": duration,
                "start_datetime": start_dt.isoformat(),
                "end_datetime": end_dt.isoformat(),
                "status": "rescheduled",
                "conflicts": [],
                "suggested_slots": [],
                "pending_action": None,
                "updated_at": now_utc(),
            }
        },
    )
    log_automation_event(
        user_id=user_id,
        action="meeting_rescheduled",
        message=(
            f"Rescheduled '{meeting['title']}' to "
            f"{format_human_datetime(start_dt.isoformat(), tz_name)}."
        ),
        meeting_id=meeting["id"],
    )
    updated = clean_doc(db.meetings.find_one({"id": meeting["id"]}))
    return {
        "executed": True,
        "requires_approval": False,
        "conflict": False,
        "meeting": updated,
        "suggested_slots": [],
        "warnings": warnings,
    }
