import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.agent.meeting_agent import meeting_agent
from app.agent.tools import tool_cancel_meeting, tool_reschedule_meeting
from app.core.security import get_current_user
from app.database.mongodb import get_db
from app.schemas.meeting import (
    ChatMessageRequest,
    ChatResponse,
    ExtractRequest,
    MeetingClarifyRequest,
    MeetingCreateRequest,
    MeetingRescheduleRequest,
    MeetingUpdateRequest,
)
from app.services.calendar_service import calendar_service
from app.services.gemini_service import GeminiNotConfiguredError, gemini_service
from app.services.scheduling_service import clean_doc, log_automation_event, scheduling_service
from app.utils.datetime_utils import combine_date_time, now_in_tz, now_utc

router = APIRouter(prefix="/api", tags=["Meetings & AI Agent"])


@router.get("/dashboard/summary")
def get_dashboard_summary(current_user: Dict[str, Any] = Depends(get_current_user)):
    db = get_db()
    user_id = current_user["id"]
    tz_name = current_user.get("timezone", "Asia/Kolkata")
    today_str = now_in_tz(tz_name).strftime("%Y-%m-%d")

    all_meetings = [clean_doc(m) for m in db.meetings.find({"user_id": user_id}).sort("start_datetime", 1)]
    todays = [
        m for m in all_meetings
        if m["date"] == today_str and m["status"] in ("scheduled", "rescheduled", "pending_approval", "conflict")
    ]
    upcoming = [
        m for m in all_meetings
        if (m["date"] is None or m["date"] >= today_str)
        and m["status"] in ("scheduled", "rescheduled")
    ]
    pending = [
        m for m in all_meetings
        if m["status"] in ("pending_approval", "needs_clarification")
        or m.get("pending_action") in ("cancel", "reschedule")
    ]
    conflicts = [m for m in all_meetings if m["status"] == "conflict"]
    recent_detected = sorted(
        [m for m in all_meetings if m.get("source") in ("gmail", "chat", "calendar_invite")],
        key=lambda x: x.get("created_at") or now_utc(),
        reverse=True,
    )[:5]

    logs = [
        clean_doc(l)
        for l in db.automation_logs.find({"user_id": user_id}).sort("created_at", -1).limit(8)
    ]
    integration = db.integrations.find_one({"user_id": user_id, "provider": "google"})
    google_connected = bool(integration and integration.get("connected"))
    emails_processed_count = db.processed_emails.count_documents({"user_id": user_id})

    return {
        "today_str": today_str,
        "timezone": tz_name,
        "stats": {
            "today_count": len(todays),
            "upcoming_count": len(upcoming),
            "pending_approvals_count": len(pending),
            "conflicts_count": len(conflicts),
            "emails_processed_count": emails_processed_count,
            "total_meetings_count": len(all_meetings),
        },
        "todays_meetings": todays,
        "upcoming_meetings": upcoming[:8],
        "pending_approvals": pending[:8],
        "conflicts": conflicts[:5],
        "recent_detected": recent_detected,
        "recent_logs": logs,
        "services": {
            "gemini_configured": gemini_service.is_configured,
            "mongodb_connected": True,
            "gmail_connected": google_connected,
            "calendar_connected": google_connected,
            "pubsub_watch_active": bool(integration and integration.get("watch_active")),
            "automation_mode": (current_user.get("automation") or {}).get("mode", "approval"),
        },
    }


@router.post("/agent/extract")
def extract_meeting_from_text(
    payload: ExtractRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    tz_name = current_user.get("timezone", "Asia/Kolkata")
    try:
        extraction = gemini_service.extract_meeting(
            text=payload.text,
            tz_name=tz_name,
            sender=payload.sender,
            subject=payload.subject,
            source=payload.source,
        )
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Gemini API error: {exc}")

    created = None
    if payload.create_meeting_record and extraction.meeting_detected:
        created = scheduling_service.process_extraction(
            user=current_user,
            extraction=extraction,
            source=payload.source,
            source_sender=payload.sender,
            source_subject=payload.subject,
        )

    return {"extraction": extraction.model_dump(), "scheduling_result": created}


@router.post("/agent/chat", response_model=ChatResponse)
def chat_with_agent(
    payload: ChatMessageRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    result = meeting_agent.handle_chat_message(
        user=current_user,
        message=payload.message,
        conversation_history=payload.conversation_history,
    )
    return ChatResponse(**result)


@router.get("/meetings")
def list_meetings(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = get_db()
    query: Dict[str, Any] = {"user_id": current_user["id"]}
    if status_filter:
        statuses = [s.strip() for s in status_filter.split(",") if s.strip()]
        query["status"] = {"$in": statuses} if len(statuses) > 1 else statuses[0]
    if date_from or date_to:
        date_q: Dict[str, str] = {}
        if date_from:
            date_q["$gte"] = date_from
        if date_to:
            date_q["$lte"] = date_to
        query["date"] = date_q
    if search:
        import re
        pat = re.escape(search.strip())
        query["$or"] = [
            {"title": {"$regex": pat, "$options": "i"}},
            {"description": {"$regex": pat, "$options": "i"}},
            {"source_sender": {"$regex": pat, "$options": "i"}},
        ]

    cursor = db.meetings.find(query).sort([("start_datetime", 1), ("created_at", -1)]).limit(limit)
    return {"meetings": [clean_doc(doc) for doc in cursor]}


@router.get("/meetings/{meeting_id}")
def get_meeting(meeting_id: str, current_user: Dict[str, Any] = Depends(get_current_user)):
    db = get_db()
    doc = db.meetings.find_one({"id": meeting_id, "user_id": current_user["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    return clean_doc(doc)


@router.post("/meetings", status_code=status.HTTP_201_CREATED)
def create_meeting(
    payload: MeetingCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = get_db()
    user_id = current_user["id"]
    tz_name = current_user.get("timezone", "Asia/Kolkata")
    prefs = scheduling_service.get_user_preferences(current_user)

    try:
        start_dt, end_dt = combine_date_time(
            payload.date, payload.start_time, payload.duration_minutes, tz_name
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date or time format: {exc}")

    conflicts = scheduling_service.find_conflicts(
        user_id=user_id,
        start_dt=start_dt,
        end_dt=end_dt,
        tz_name=tz_name,
        buffer_minutes=prefs.buffer_minutes,
    )
    suggested_slots = (
        scheduling_service.suggest_alternatives(
            user_id=user_id,
            search_date=payload.date,
            duration_minutes=payload.duration_minutes,
            prefs=prefs,
            tz_name=tz_name,
        )
        if conflicts
        else []
    )

    external_event_id = None
    meet_link = None
    calendar_synced = False
    warnings: List[str] = []
    meeting_status = "conflict" if conflicts else "scheduled"

    if not conflicts and payload.sync_to_calendar and calendar_service.is_connected(user_id):
        try:
            gcal_ev = calendar_service.create_event(
                user_id=user_id,
                title=payload.title,
                start_dt=start_dt,
                end_dt=end_dt,
                tz_name=tz_name,
                description=payload.description or "",
                location=payload.location or "",
                attendees=payload.attendees,
                create_google_meet=payload.create_google_meet and payload.platform.lower() == "google meet",
            )
            external_event_id = gcal_ev.get("id")
            meet_link = calendar_service.extract_meet_link(gcal_ev)
            calendar_synced = True
        except Exception as exc:
            warnings.append(f"Saved locally; Google Calendar sync failed: {exc}")

    now = now_utc()
    doc = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "title": payload.title.strip(),
        "date": payload.date,
        "start_time": start_dt.strftime("%H:%M"),
        "end_time": end_dt.strftime("%H:%M"),
        "duration_minutes": payload.duration_minutes,
        "start_datetime": start_dt.isoformat(),
        "end_datetime": end_dt.isoformat(),
        "timezone": tz_name,
        "attendees": payload.attendees,
        "participant_names": payload.participant_names,
        "platform": payload.platform,
        "description": payload.description or "",
        "location": payload.location or "",
        "meet_link": meet_link,
        "external_event_id": external_event_id,
        "ical_uid": None,
        "source": "manual",
        "source_email_id": None,
        "source_sender": None,
        "source_subject": None,
        "intent": "schedule_request",
        "status": meeting_status,
        "needs_clarification": False,
        "clarification_questions": [],
        "conflicts": conflicts,
        "suggested_slots": suggested_slots,
        "calendar_synced": calendar_synced,
        "ai_confidence": 1.0,
        "ai_reasoning": "Created manually by user.",
        "created_at": now,
        "updated_at": now,
    }
    db.meetings.insert_one(doc)
    log_automation_event(
        user_id=user_id,
        action="meeting_created_manual",
        actor="user",
        status="warning" if conflicts else "success",
        message=f"Created meeting '{payload.title}' ({meeting_status}).",
        meeting_id=doc["id"],
    )
    return {"meeting": clean_doc(doc), "warnings": warnings}


@router.patch("/meetings/{meeting_id}")
def update_meeting(
    meeting_id: str,
    payload: MeetingUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = get_db()
    user_id = current_user["id"]
    tz_name = current_user.get("timezone", "Asia/Kolkata")
    existing = db.meetings.find_one({"id": meeting_id, "user_id": user_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Meeting not found.")

    updates: Dict[str, Any] = {"updated_at": now_utc()}
    data = payload.model_dump(exclude_unset=True)
    for k in ("title", "attendees", "participant_names", "platform", "description", "location", "status"):
        if k in data:
            updates[k] = data[k]

    new_date = data.get("date", existing.get("date"))
    new_time = data.get("start_time", existing.get("start_time"))
    new_dur = data.get("duration_minutes", existing.get("duration_minutes", 30))

    if ("date" in data or "start_time" in data or "duration_minutes" in data) and new_date and new_time:
        start_dt, end_dt = combine_date_time(new_date, new_time, new_dur, tz_name)
        updates.update(
            {
                "date": new_date,
                "start_time": start_dt.strftime("%H:%M"),
                "end_time": end_dt.strftime("%H:%M"),
                "duration_minutes": new_dur,
                "start_datetime": start_dt.isoformat(),
                "end_datetime": end_dt.isoformat(),
                "needs_clarification": False,
            }
        )

    if existing.get("external_event_id") and calendar_service.is_connected(user_id):
        try:
            calendar_service.update_event(user_id, existing["external_event_id"], updates, tz_name)
        except Exception:
            pass

    db.meetings.update_one({"id": meeting_id, "user_id": user_id}, {"$set": updates})
    return clean_doc(db.meetings.find_one({"id": meeting_id}))


@router.post("/meetings/{meeting_id}/approve")
def approve_meeting(
    meeting_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = get_db()
    user_id = current_user["id"]
    tz_name = current_user.get("timezone", "Asia/Kolkata")
    meeting = db.meetings.find_one({"id": meeting_id, "user_id": user_id})
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found.")

    # Handle pending cancel / reschedule approval actions first
    pending_action = meeting.get("pending_action")
    if pending_action == "cancel":
        res = tool_cancel_meeting(
            user=current_user,
            meeting=clean_doc(meeting),
            reason=meeting.get("pending_reason", "Approved cancellation"),
            respect_approval_rules=False,
            source="manual",
        )
        return res
    if pending_action == "reschedule":
        res = tool_reschedule_meeting(
            user=current_user,
            meeting=clean_doc(meeting),
            new_date=meeting["pending_date"],
            new_start_time=meeting["pending_start_time"],
            new_duration_minutes=meeting.get("pending_duration_minutes"),
            respect_approval_rules=False,
            source="manual",
        )
        return res

    if not meeting.get("date") or not meeting.get("start_time"):
        raise HTTPException(
            status_code=400,
            detail="Cannot approve a meeting without a date and start time. Provide missing details first.",
        )

    start_dt, end_dt = combine_date_time(
        meeting["date"], meeting["start_time"], meeting.get("duration_minutes", 30), tz_name
    )

    warnings: List[str] = []
    external_event_id = meeting.get("external_event_id")
    meet_link = meeting.get("meet_link")
    calendar_synced = meeting.get("calendar_synced", False)

    if not external_event_id and calendar_service.is_connected(user_id):
        try:
            gcal_ev = calendar_service.create_event(
                user_id=user_id,
                title=meeting["title"],
                start_dt=start_dt,
                end_dt=end_dt,
                tz_name=tz_name,
                description=meeting.get("description", ""),
                location=meeting.get("location", ""),
                attendees=meeting.get("attendees", []),
                create_google_meet=(meeting.get("platform", "Google Meet").lower() == "google meet"),
            )
            external_event_id = gcal_ev.get("id")
            meet_link = calendar_service.extract_meet_link(gcal_ev)
            calendar_synced = True
        except Exception as exc:
            warnings.append(f"Approved locally, but Google Calendar sync failed: {exc}")
    elif not calendar_service.is_connected(user_id):
        warnings.append("Google Calendar is not connected; meeting approved locally in MeetMind AI.")

    db.meetings.update_one(
        {"id": meeting_id, "user_id": user_id},
        {
            "$set": {
                "status": "scheduled",
                "needs_clarification": False,
                "conflicts": [],
                "suggested_slots": [],
                "external_event_id": external_event_id,
                "meet_link": meet_link,
                "calendar_synced": calendar_synced,
                "updated_at": now_utc(),
            }
        },
    )
    log_automation_event(
        user_id=user_id,
        action="meeting_approved",
        actor="user",
        message=f"Approved and scheduled '{meeting['title']}'. Calendar synced: {calendar_synced}.",
        meeting_id=meeting_id,
    )
    return {
        "meeting": clean_doc(db.meetings.find_one({"id": meeting_id})),
        "calendar_synced": calendar_synced,
        "warnings": warnings,
    }


@router.post("/meetings/{meeting_id}/reject")
def reject_meeting(meeting_id: str, current_user: Dict[str, Any] = Depends(get_current_user)):
    db = get_db()
    meeting = db.meetings.find_one({"id": meeting_id, "user_id": current_user["id"]})
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found.")

    if meeting.get("pending_action"):
        db.meetings.update_one(
            {"id": meeting_id, "user_id": current_user["id"]},
            {"$set": {"pending_action": None, "pending_date": None, "pending_start_time": None, "updated_at": now_utc()}},
        )
        log_automation_event(
            user_id=current_user["id"],
            action="pending_action_rejected",
            actor="user",
            message=f"Rejected pending {meeting['pending_action']} for '{meeting['title']}'.",
            meeting_id=meeting_id,
        )
    else:
        db.meetings.update_one(
            {"id": meeting_id, "user_id": current_user["id"]},
            {"$set": {"status": "rejected", "updated_at": now_utc()}},
        )
        log_automation_event(
            user_id=current_user["id"],
            action="meeting_rejected",
            actor="user",
            message=f"Rejected meeting request '{meeting['title']}'.",
            meeting_id=meeting_id,
        )
    return clean_doc(db.meetings.find_one({"id": meeting_id}))


@router.post("/meetings/{meeting_id}/clarify")
def clarify_meeting(
    meeting_id: str,
    payload: MeetingClarifyRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = get_db()
    user_id = current_user["id"]
    tz_name = current_user.get("timezone", "Asia/Kolkata")
    prefs = scheduling_service.get_user_preferences(current_user)
    meeting = db.meetings.find_one({"id": meeting_id, "user_id": user_id})
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found.")

    date_str = payload.date or meeting.get("date")
    time_str = payload.start_time or meeting.get("start_time")
    dur = payload.duration_minutes or meeting.get("duration_minutes") or prefs.default_duration_minutes

    if not date_str or not time_str:
        raise HTTPException(status_code=400, detail="Both date and start_time are required.")

    start_dt, end_dt = combine_date_time(date_str, time_str, dur, tz_name)
    conflicts = scheduling_service.find_conflicts(
        user_id=user_id,
        start_dt=start_dt,
        end_dt=end_dt,
        tz_name=tz_name,
        exclude_meeting_id=meeting_id,
        buffer_minutes=prefs.buffer_minutes,
    )
    suggested = (
        scheduling_service.suggest_alternatives(user_id, date_str, dur, prefs, tz_name)
        if conflicts
        else []
    )
    new_status = "conflict" if conflicts else "pending_approval"

    db.meetings.update_one(
        {"id": meeting_id, "user_id": user_id},
        {
            "$set": {
                "title": payload.title or meeting["title"],
                "date": date_str,
                "start_time": start_dt.strftime("%H:%M"),
                "end_time": end_dt.strftime("%H:%M"),
                "duration_minutes": dur,
                "start_datetime": start_dt.isoformat(),
                "end_datetime": end_dt.isoformat(),
                "attendees": payload.attendees if payload.attendees is not None else meeting.get("attendees", []),
                "platform": payload.platform or meeting.get("platform", "Google Meet"),
                "needs_clarification": False,
                "clarification_questions": [],
                "conflicts": conflicts,
                "suggested_slots": suggested,
                "status": new_status,
                "updated_at": now_utc(),
            }
        },
    )
    return clean_doc(db.meetings.find_one({"id": meeting_id}))


@router.post("/meetings/{meeting_id}/reschedule")
def reschedule_meeting(
    meeting_id: str,
    payload: MeetingRescheduleRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = get_db()
    meeting = db.meetings.find_one({"id": meeting_id, "user_id": current_user["id"]})
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    return tool_reschedule_meeting(
        user=current_user,
        meeting=clean_doc(meeting),
        new_date=payload.date,
        new_start_time=payload.start_time,
        new_duration_minutes=payload.duration_minutes,
        source="manual",
        respect_approval_rules=False,
    )


@router.post("/meetings/{meeting_id}/cancel")
def cancel_meeting(
    meeting_id: str,
    reason: str = Query(default="Cancelled by user"),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = get_db()
    meeting = db.meetings.find_one({"id": meeting_id, "user_id": current_user["id"]})
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    return tool_cancel_meeting(
        user=current_user,
        meeting=clean_doc(meeting),
        reason=reason,
        source="manual",
        respect_approval_rules=False,
    )


@router.delete("/meetings/{meeting_id}")
def delete_meeting(meeting_id: str, current_user: Dict[str, Any] = Depends(get_current_user)):
    db = get_db()
    res = db.meetings.delete_one({"id": meeting_id, "user_id": current_user["id"]})
    if not res.deleted_count:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    return {"deleted": True, "id": meeting_id}


@router.get("/logs")
def list_automation_logs(
    limit: int = Query(default=100, ge=1, le=500),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = get_db()
    cursor = (
        db.automation_logs.find({"user_id": current_user["id"]})
        .sort("created_at", -1)
        .limit(limit)
    )
    return {"logs": [clean_doc(doc) for doc in cursor]}
