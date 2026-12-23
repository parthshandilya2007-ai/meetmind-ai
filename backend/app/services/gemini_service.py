import json
import logging
import re
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from app.core.config import settings
from app.schemas.meeting import MeetingExtractionResult
from app.utils.datetime_utils import is_valid_date_str, is_valid_time_str, now_in_tz

logger = logging.getLogger(__name__)

EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


class GeminiNotConfiguredError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing or still set to a placeholder."""


class GeminiService:
    def __init__(self) -> None:
        self._client: Optional[genai.Client] = None
        self._cached_key: Optional[str] = None

    @property
    def is_configured(self) -> bool:
        return settings.is_gemini_configured

    def _get_client(self) -> genai.Client:
        if not self.is_configured:
            raise GeminiNotConfiguredError(
                "GEMINI_API_KEY is not configured. Add a valid Google Gemini API key "
                "to backend/.env to enable AI meeting extraction and chat."
            )
        if self._client is None or self._cached_key != settings.gemini_api_key:
            self._client = genai.Client(api_key=settings.gemini_api_key)
            self._cached_key = settings.gemini_api_key
        return self._client

    def _build_extraction_prompt(
        self,
        text: str,
        tz_name: str,
        sender: Optional[str] = None,
        subject: Optional[str] = None,
        existing_meetings: Optional[List[Dict[str, Any]]] = None,
        source: str = "gmail",
    ) -> str:
        current_dt = now_in_tz(tz_name)
        existing_summary = ""
        if existing_meetings:
            lines = [
                f"- {m.get('title')} on {m.get('date')} at {m.get('start_time')} "
                f"(status: {m.get('status')}, id: {m.get('id')})"
                for m in existing_meetings[:10]
            ]
            existing_summary = "\nExisting upcoming meetings for context:\n" + "\n".join(lines)

        sender_line = f"Sender: {sender}\n" if sender else ""
        subject_line = f"Subject: {subject}\n" if subject else ""

        return f"""You are MeetMind AI, an expert personal meeting assistant.
Analyze the following {source} message and extract structured meeting information.

Current local date & time: {current_dt.strftime('%Y-%m-%d %H:%M:%S')} ({current_dt.strftime('%A')})
User timezone: {tz_name}
{sender_line}{subject_line}{existing_summary}

Strict rules:
1. Resolve relative dates (e.g., "today", "tomorrow", "next Monday", "this Friday") strictly relative to {current_dt.strftime('%Y-%m-%d (%A)')} in timezone {tz_name}.
2. Output dates as YYYY-MM-DD and times as 24-hour HH:MM.
3. NEVER invent, guess, or hallucinate missing dates, start times, end times, or participant email addresses. If missing, leave them null or empty list.
4. Only include email addresses explicitly present in the message text or sender field (when the sender is clearly a participant in a request).
5. Classify intent accurately:
   - "schedule_request": genuine request to schedule/book/set up a new meeting.
   - "meeting_invitation": formal calendar invite or confirmed meeting notification with details.
   - "reschedule_request": request to move/change date/time of an existing meeting.
   - "cancellation_request": request to cancel/call off an existing meeting.
   - "availability_query": user asking to find free slots or check availability.
   - "list_meetings": user asking to show/list upcoming or today's meetings.
   - "mention_only": normal message that merely mentions a past/general meeting with no scheduling action needed (set meeting_detected=false).
   - "not_meeting": unrelated message (set meeting_detected=false).
6. For "schedule_request" and "meeting_invitation", set meeting_detected=true.
   For "reschedule_request" and "cancellation_request", set meeting_detected=true.
   For "mention_only" and "not_meeting", set meeting_detected=false.
7. If intent is "schedule_request" and date OR start_time is missing, set needs_clarification=true and provide concise clarification_questions.
8. For duration_minutes: extract if stated or computable from start_time and end_time. If unstated, leave null (do NOT invent unless stated; the scheduler applies user preferences if appropriate).
9. If platform is not stated for a schedule_request, you may leave platform null (defaults to user's preferred platform later) or set "Google Meet" only if implied as online/video call.
10. Keep title concise, clear, and properly capitalized (e.g., "Project Discussion").
11. For reschedule/cancel requests, set target_meeting_hint to the referenced meeting title/topic if mentioned.

Message content:
\"\"\"
{text}
\"\"\"
"""

    def _sanitize_extraction(
        self,
        extraction: MeetingExtractionResult,
        raw_text: str,
        sender: Optional[str] = None,
    ) -> MeetingExtractionResult:
        """Validate AI output to prevent hallucinated dates, times, or emails."""
        # Keep only emails that literally appeared in the source text or sender
        corpus = f"{raw_text} {sender or ''}".lower()
        verified_emails: List[str] = []
        for email in extraction.attendees:
            cleaned = (email or "").strip().lower()
            if EMAIL_REGEX.fullmatch(cleaned) and cleaned in corpus and cleaned not in verified_emails:
                verified_emails.append(cleaned)
        extraction.attendees = verified_emails

        # Validate date and time format strictly
        if extraction.date and not is_valid_date_str(extraction.date):
            logger.warning("Discarded invalid AI date: %s", extraction.date)
            extraction.date = None
        if extraction.start_time and not is_valid_time_str(extraction.start_time):
            logger.warning("Discarded invalid AI start_time: %s", extraction.start_time)
            extraction.start_time = None
        if extraction.end_time and not is_valid_time_str(extraction.end_time):
            logger.warning("Discarded invalid AI end_time: %s", extraction.end_time)
            extraction.end_time = None

        # Normalize HH:MM zero-padding
        if extraction.start_time:
            h, m = extraction.start_time.split(":")[:2]
            extraction.start_time = f"{int(h):02d}:{int(m):02d}"
        if extraction.end_time:
            h, m = extraction.end_time.split(":")[:2]
            extraction.end_time = f"{int(h):02d}:{int(m):02d}"

        # Enforce intent consistency
        if extraction.intent in ("mention_only", "not_meeting"):
            extraction.meeting_detected = False
        elif extraction.intent in (
            "schedule_request",
            "meeting_invitation",
            "reschedule_request",
            "cancellation_request",
        ):
            extraction.meeting_detected = True

        # Enforce clarification if required fields are missing for scheduling
        if extraction.intent == "schedule_request":
            missing_questions: List[str] = list(extraction.clarification_questions or [])
            if not extraction.date and not any("date" in q.lower() or "day" in q.lower() for q in missing_questions):
                missing_questions.append("Which date would you like to schedule this meeting?")
            if not extraction.start_time and not any("time" in q.lower() for q in missing_questions):
                missing_questions.append("What start time works best for this meeting?")
            if not extraction.date or not extraction.start_time:
                extraction.needs_clarification = True
                extraction.clarification_questions = missing_questions

        return extraction

    def extract_meeting(
        self,
        text: str,
        tz_name: str = "Asia/Kolkata",
        sender: Optional[str] = None,
        subject: Optional[str] = None,
        existing_meetings: Optional[List[Dict[str, Any]]] = None,
        source: str = "gmail",
    ) -> MeetingExtractionResult:
        client = self._get_client()
        prompt = self._build_extraction_prompt(
            text=text,
            tz_name=tz_name,
            sender=sender,
            subject=subject,
            existing_meetings=existing_meetings,
            source=source,
        )

        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=MeetingExtractionResult,
                temperature=0.1,
            ),
        )

        raw_json = response.text or "{}"
        try:
            extraction = MeetingExtractionResult.model_validate_json(raw_json)
        except Exception:
            data = json.loads(raw_json)
            extraction = MeetingExtractionResult.model_validate(data)

        return self._sanitize_extraction(extraction, raw_text=f"{subject or ''}\n{text}", sender=sender)

    def generate_chat_reply(
        self,
        user_message: str,
        context_summary: str,
        tz_name: str = "Asia/Kolkata",
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        client = self._get_client()
        history_text = ""
        if conversation_history:
            recent = conversation_history[-6:]
            history_text = "\n".join(
                f"{msg.get('role', 'user').title()}: {msg.get('content', '')}"
                for msg in recent
            )

        prompt = f"""You are MeetMind AI, a concise, helpful, and professional meeting scheduling assistant.
User timezone: {tz_name}
Current local time: {now_in_tz(tz_name).strftime('%Y-%m-%d %H:%M %Z')}

Recent conversation:
{history_text}

System context (verified actions & calendar state):
{context_summary}

User message: {user_message}

Write a clear, concise response grounded strictly in the verified system context above.
Never claim an event was created in Google Calendar or an invite was sent unless the context explicitly confirms it.
If approval is required, mention that it is saved as pending approval."""

        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=450,
            ),
        )
        return (response.text or "").strip()


gemini_service = GeminiService()
