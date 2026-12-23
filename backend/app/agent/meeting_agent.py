import logging
from typing import Any, Dict, List, Optional

from app.agent.tools import (
    tool_cancel_meeting,
    tool_find_free_slots,
    tool_list_upcoming_meetings,
    tool_reschedule_meeting,
)
from app.services.gemini_service import GeminiNotConfiguredError, gemini_service
from app.services.scheduling_service import log_automation_event, scheduling_service
from app.utils.datetime_utils import format_human_datetime

logger = logging.getLogger(__name__)


class MeetingAgent:
    def handle_chat_message(
        self,
        user: Dict[str, Any],
        message: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        tz_name = user.get("timezone", "Asia/Kolkata")
        upcoming = tool_list_upcoming_meetings(user, limit=10)

        if not gemini_service.is_configured:
            return {
                "reply": (
                    "Gemini AI is not configured yet. Please add a valid `GEMINI_API_KEY` "
                    "to `backend/.env` and restart the server to enable AI meeting extraction "
                    "and natural-language scheduling. You can still manage meetings manually "
                    "from Upcoming Meetings and Calendar."
                ),
                "intent": None,
                "extraction": None,
                "meeting": None,
                "meetings": upcoming[:5],
                "suggested_slots": [],
                "action_taken": "gemini_not_configured",
                "needs_clarification": False,
                "ai_powered": False,
                "warnings": ["GEMINI_API_KEY is missing in backend/.env"],
            }

        try:
            extraction = gemini_service.extract_meeting(
                text=message,
                tz_name=tz_name,
                existing_meetings=upcoming,
                source="chat",
            )
        except GeminiNotConfiguredError as exc:
            return {
                "reply": str(exc),
                "ai_powered": False,
                "warnings": [str(exc)],
            }
        except Exception as exc:
            logger.exception("Gemini extraction error")
            return {
                "reply": f"I encountered an error calling Gemini AI: {exc}",
                "ai_powered": False,
                "warnings": [str(exc)],
            }

        intent = extraction.intent
        meeting_result: Optional[Dict[str, Any]] = None
        meetings_list: List[Dict[str, Any]] = []
        suggested_slots: List[Dict[str, str]] = []
        warnings: List[str] = []
        action_taken = intent
        context_summary = ""

        if intent == "list_meetings":
            meetings_list = upcoming
            if upcoming:
                lines = [
                    f"- {m['title']} ({m.get('date') or 'TBD'} {m.get('start_time') or ''}, status: {m['status']})"
                    for m in upcoming
                ]
                context_summary = f"User has {len(upcoming)} upcoming/pending meetings:\n" + "\n".join(lines)
            else:
                context_summary = "User has no upcoming or pending meetings right now."

        elif intent == "availability_query":
            slot_res = tool_find_free_slots(
                user=user,
                search_date=extraction.date,
                duration_minutes=extraction.duration_minutes,
            )
            suggested_slots = slot_res["slots"]
            if suggested_slots:
                lines = [f"- {s['label']}" for s in suggested_slots]
                context_summary = (
                    f"Available {slot_res['duration_minutes']}-minute slots on {slot_res['date']} "
                    f"({tz_name}):\n" + "\n".join(lines)
                )
            else:
                context_summary = (
                    f"No open {slot_res['duration_minutes']}-minute slots found on "
                    f"{slot_res['date']} within working hours."
                )

        elif intent in ("schedule_request", "meeting_invitation"):
            outcome = scheduling_service.process_extraction(
                user=user,
                extraction=extraction,
                source="chat",
            )
            meeting_result = outcome["meeting"]
            suggested_slots = outcome.get("suggested_slots", [])
            warnings = outcome.get("warnings", [])
            action_taken = outcome["action"]

            if action_taken == "duplicate_skipped":
                context_summary = (
                    f"A matching meeting '{meeting_result['title']}' already exists "
                    f"(status: {meeting_result['status']}). No duplicate was created."
                )
            elif action_taken == "needs_clarification":
                qs = "; ".join(extraction.clarification_questions)
                context_summary = (
                    f"Saved meeting draft '{meeting_result['title']}' as needs_clarification. "
                    f"Missing information; ask the user: {qs}"
                )
            elif action_taken == "conflict":
                c_titles = ", ".join(c["title"] for c in outcome.get("conflicts", []))
                s_labels = ", ".join(s["label"] for s in suggested_slots[:3])
                context_summary = (
                    f"Time conflict detected for '{meeting_result['title']}' with: {c_titles}. "
                    f"Saved with status 'conflict'. Suggested alternatives: {s_labels or 'none found'}."
                )
            elif action_taken == "pending_approval":
                when = (
                    format_human_datetime(meeting_result["start_datetime"], tz_name)
                    if meeting_result.get("start_datetime")
                    else "TBD"
                )
                context_summary = (
                    f"Prepared meeting '{meeting_result['title']}' for {when} "
                    f"({meeting_result['duration_minutes']} min, platform: {meeting_result['platform']}). "
                    f"Saved as 'pending_approval' because automation mode requires approval."
                )
            else:
                when = (
                    format_human_datetime(meeting_result["start_datetime"], tz_name)
                    if meeting_result.get("start_datetime")
                    else "TBD"
                )
                sync_note = (
                    "Synced to Google Calendar."
                    if meeting_result.get("calendar_synced")
                    else "Saved locally (Google Calendar not connected or sync unavailable)."
                )
                context_summary = (
                    f"Scheduled '{meeting_result['title']}' for {when} "
                    f"({meeting_result['duration_minutes']} min). {sync_note}"
                )

        elif intent == "reschedule_request":
            target = scheduling_service.find_matching_meeting_by_hint(
                user["id"], extraction.target_meeting_hint or extraction.title
            )
            if not target:
                context_summary = (
                    f"Could not find an active meeting matching "
                    f"'{extraction.target_meeting_hint or extraction.title or 'unspecified'}'. "
                    f"Ask the user which meeting to reschedule."
                )
                meetings_list = upcoming[:5]
                action_taken = "meeting_not_found"
            elif not extraction.date or not extraction.start_time:
                context_summary = (
                    f"Found meeting '{target['title']}', but the new date or time is missing. "
                    f"Ask the user for the preferred new date and time."
                )
                meeting_result = target
                action_taken = "needs_clarification"
            else:
                res = tool_reschedule_meeting(
                    user=user,
                    meeting=target,
                    new_date=extraction.date,
                    new_start_time=extraction.start_time,
                    new_duration_minutes=extraction.duration_minutes,
                    source="chat",
                )
                meeting_result = res["meeting"]
                suggested_slots = res.get("suggested_slots", [])
                warnings = res.get("warnings", [])
                if res.get("conflict"):
                    action_taken = "conflict"
                    c_titles = ", ".join(c["title"] for c in res.get("conflicts", []))
                    context_summary = (
                        f"Cannot reschedule '{target['title']}' due to conflict with: {c_titles}. "
                        f"Offer suggested alternative slots."
                    )
                elif res.get("requires_approval"):
                    action_taken = "reschedule_pending_approval"
                    context_summary = (
                        f"Queued reschedule of '{target['title']}' to {extraction.date} "
                        f"{extraction.start_time} for user approval."
                    )
                else:
                    action_taken = "rescheduled"
                    context_summary = (
                        f"Rescheduled '{target['title']}' to {extraction.date} {extraction.start_time}."
                    )

        elif intent == "cancellation_request":
            target = scheduling_service.find_matching_meeting_by_hint(
                user["id"], extraction.target_meeting_hint or extraction.title
            )
            if not target:
                context_summary = (
                    f"Could not find an active meeting matching "
                    f"'{extraction.target_meeting_hint or extraction.title or 'unspecified'}'. "
                    f"Ask the user which meeting to cancel."
                )
                meetings_list = upcoming[:5]
                action_taken = "meeting_not_found"
            else:
                res = tool_cancel_meeting(
                    user=user,
                    meeting=target,
                    reason="Cancelled via AI Chat Assistant",
                    source="chat",
                )
                meeting_result = res["meeting"]
                warnings = res.get("warnings", [])
                if res.get("requires_approval"):
                    action_taken = "cancel_pending_approval"
                    context_summary = (
                        f"Queued cancellation of '{target['title']}' for user approval."
                    )
                else:
                    action_taken = "cancelled"
                    context_summary = f"Cancelled meeting '{target['title']}'."

        else:
            context_summary = (
                "No scheduling action was triggered (intent: "
                f"{intent}). Respond helpfully about how MeetMind AI can help schedule, "
                "find free slots, reschedule, cancel, or list meetings."
            )

        try:
            reply = gemini_service.generate_chat_reply(
                user_message=message,
                context_summary=context_summary,
                tz_name=tz_name,
                conversation_history=conversation_history,
            )
        except Exception as exc:
            logger.warning("Gemini reply synthesis failed; using context summary: %s", exc)
            reply = context_summary

        return {
            "reply": reply,
            "intent": intent,
            "extraction": extraction,
            "meeting": meeting_result,
            "meetings": meetings_list,
            "suggested_slots": suggested_slots,
            "action_taken": action_taken,
            "needs_clarification": extraction.needs_clarification or action_taken == "needs_clarification",
            "ai_powered": True,
            "warnings": warnings,
        }

    def analyze_email(
        self,
        user: Dict[str, Any],
        sender: str,
        subject: str,
        body: str,
        email_id: Optional[str] = None,
        thread_id: Optional[str] = None,
        received_at: Optional[str] = None,
        save_as_processed: bool = True,
    ) -> Dict[str, Any]:
        from app.database.mongodb import get_db
        from app.utils.datetime_utils import now_utc
        import uuid

        db = get_db()
        user_id = user["id"]
        tz_name = user.get("timezone", "Asia/Kolkata")
        eid = email_id or f"manual-{uuid.uuid4().hex[:12]}"

        # Deduplicate
        if save_as_processed:
            existing = db.processed_emails.find_one({"user_id": user_id, "email_id": eid})
            if existing:
                existing.pop("_id", None)
                return {
                    "skipped": True,
                    "reason": "Email already processed",
                    "processed_email": existing,
                }

        full_text = f"Subject: {subject}\n\n{body}".strip()
        extraction = gemini_service.extract_meeting(
            text=full_text,
            tz_name=tz_name,
            sender=sender,
            subject=subject,
            existing_meetings=tool_list_upcoming_meetings(user, limit=10),
            source="gmail",
        )

        meeting_result = None
        action = "no_action"
        if extraction.intent in ("schedule_request", "meeting_invitation"):
            outcome = scheduling_service.process_extraction(
                user=user,
                extraction=extraction,
                source="gmail",
                source_email_id=eid,
                source_sender=sender,
                source_subject=subject,
            )
            meeting_result = outcome["meeting"]
            action = outcome["action"]
        elif extraction.intent == "reschedule_request":
            target = scheduling_service.find_matching_meeting_by_hint(
                user_id, extraction.target_meeting_hint or extraction.title or subject
            )
            if target and extraction.date and extraction.start_time:
                res = tool_reschedule_meeting(
                    user=user,
                    meeting=target,
                    new_date=extraction.date,
                    new_start_time=extraction.start_time,
                    new_duration_minutes=extraction.duration_minutes,
                    source="gmail",
                )
                meeting_result = res["meeting"]
                action = "rescheduled" if res.get("executed") else (
                    "conflict" if res.get("conflict") else "reschedule_pending_approval"
                )
            else:
                outcome = scheduling_service.process_extraction(
                    user=user,
                    extraction=extraction,
                    source="gmail",
                    source_email_id=eid,
                    source_sender=sender,
                    source_subject=subject,
                )
                meeting_result = outcome["meeting"]
                action = "needs_clarification"
        elif extraction.intent == "cancellation_request":
            target = scheduling_service.find_matching_meeting_by_hint(
                user_id, extraction.target_meeting_hint or extraction.title or subject
            )
            if target:
                res = tool_cancel_meeting(
                    user=user,
                    meeting=target,
                    reason=f"Cancellation email from {sender}: {subject}",
                    source="gmail",
                )
                meeting_result = res["meeting"]
                action = "cancelled" if res.get("executed") else "cancel_pending_approval"
            else:
                action = "cancel_target_not_found"

        processed_doc = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "email_id": eid,
            "thread_id": thread_id,
            "sender": sender,
            "subject": subject,
            "snippet": body[:220].replace("\n", " "),
            "received_at": received_at or now_utc().isoformat(),
            "processed_at": now_utc(),
            "intent": extraction.intent,
            "meeting_detected": extraction.meeting_detected,
            "meeting_id": meeting_result["id"] if meeting_result else None,
            "status": action if extraction.meeting_detected else "ignored",
            "ai_summary": extraction.reasoning,
        }

        if save_as_processed:
            db.processed_emails.insert_one(processed_doc)
            processed_doc.pop("_id", None)
            log_automation_event(
                user_id=user_id,
                action="email_processed",
                message=f"Processed email '{subject or '(no subject)'}' from {sender} → {extraction.intent}.",
                meeting_id=meeting_result["id"] if meeting_result else None,
                email_id=eid,
                metadata={"intent": extraction.intent, "meeting_detected": extraction.meeting_detected},
            )

        return {
            "skipped": False,
            "extraction": extraction.model_dump(),
            "action": action,
            "meeting": meeting_result,
            "processed_email": processed_doc,
        }


meeting_agent = MeetingAgent()
