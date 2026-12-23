from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

MessageIntent = Literal[
    "schedule_request",
    "meeting_invitation",
    "reschedule_request",
    "cancellation_request",
    "mention_only",
    "not_meeting",
    "availability_query",
    "list_meetings",
]

MeetingStatus = Literal[
    "pending_approval",
    "needs_clarification",
    "conflict",
    "scheduled",
    "rescheduled",
    "cancelled",
    "rejected",
    "completed",
]

MeetingSource = Literal["chat", "gmail", "calendar_invite", "manual"]


class ExtractedAttendee(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None


class MeetingExtractionResult(BaseModel):
    """Structured JSON schema returned by Gemini for meeting intent detection."""

    meeting_detected: bool = False
    intent: MessageIntent = "not_meeting"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    title: Optional[str] = None
    date: Optional[str] = Field(
        default=None,
        description="ISO date YYYY-MM-DD in the user's timezone. Never guess if absent.",
    )
    start_time: Optional[str] = Field(
        default=None,
        description="24-hour time HH:MM in the user's timezone. Never guess if absent.",
    )
    end_time: Optional[str] = Field(
        default=None,
        description="24-hour time HH:MM in the user's timezone if explicitly stated.",
    )
    duration_minutes: Optional[int] = Field(
        default=None,
        ge=5,
        le=720,
        description="Meeting duration in minutes if stated or derivable from start/end.",
    )
    attendees: List[str] = Field(
        default_factory=list,
        description="Explicit participant email addresses ONLY. Never invent emails.",
    )
    participant_names: List[str] = Field(
        default_factory=list,
        description="Participant names explicitly mentioned in the message.",
    )
    platform: Optional[str] = Field(
        default=None,
        description="Meeting platform (e.g., Google Meet, Zoom, Microsoft Teams, Phone, In-person).",
    )
    description: Optional[str] = None
    location: Optional[str] = None
    target_meeting_hint: Optional[str] = Field(
        default=None,
        description="Title or hint identifying an existing meeting for reschedule/cancel requests.",
    )
    needs_clarification: bool = False
    clarification_questions: List[str] = Field(default_factory=list)
    reasoning: str = ""


class SuggestedSlot(BaseModel):
    date: str
    start_time: str
    end_time: str
    start_datetime: str
    end_datetime: str
    timezone: str
    label: str


class MeetingCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    date: str
    start_time: str
    duration_minutes: int = Field(default=30, ge=5, le=720)
    attendees: List[str] = Field(default_factory=list)
    participant_names: List[str] = Field(default_factory=list)
    platform: str = "Google Meet"
    description: Optional[str] = ""
    location: Optional[str] = ""
    create_google_meet: bool = True
    sync_to_calendar: bool = True


class MeetingUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    date: Optional[str] = None
    start_time: Optional[str] = None
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=720)
    attendees: Optional[List[str]] = None
    participant_names: Optional[List[str]] = None
    platform: Optional[str] = None
    description: Optional[str] = None
    location: Optional[str] = None
    status: Optional[MeetingStatus] = None


class MeetingRescheduleRequest(BaseModel):
    date: str
    start_time: str
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=720)
    reason: Optional[str] = None


class MeetingClarifyRequest(BaseModel):
    date: Optional[str] = None
    start_time: Optional[str] = None
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=720)
    attendees: Optional[List[str]] = None
    title: Optional[str] = None
    platform: Optional[str] = None


class MeetingResponse(BaseModel):
    id: str
    user_id: str
    title: str
    date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    duration_minutes: int = 30
    start_datetime: Optional[str] = None
    end_datetime: Optional[str] = None
    timezone: str = "Asia/Kolkata"
    attendees: List[str] = Field(default_factory=list)
    participant_names: List[str] = Field(default_factory=list)
    platform: str = "Google Meet"
    description: str = ""
    location: str = ""
    meet_link: Optional[str] = None
    external_event_id: Optional[str] = None
    ical_uid: Optional[str] = None
    source: MeetingSource = "manual"
    source_email_id: Optional[str] = None
    source_sender: Optional[str] = None
    source_subject: Optional[str] = None
    intent: Optional[str] = None
    status: MeetingStatus = "pending_approval"
    needs_clarification: bool = False
    clarification_questions: List[str] = Field(default_factory=list)
    conflicts: List[Dict[str, Any]] = Field(default_factory=list)
    suggested_slots: List[SuggestedSlot] = Field(default_factory=list)
    calendar_synced: bool = False
    ai_confidence: Optional[float] = None
    ai_reasoning: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ChatMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_history: List[Dict[str, str]] = Field(default_factory=list)


class ChatResponse(BaseModel):
    reply: str
    intent: Optional[str] = None
    extraction: Optional[MeetingExtractionResult] = None
    meeting: Optional[Dict[str, Any]] = None
    meetings: List[Dict[str, Any]] = Field(default_factory=list)
    suggested_slots: List[SuggestedSlot] = Field(default_factory=list)
    action_taken: Optional[str] = None
    needs_clarification: bool = False
    ai_powered: bool = True
    warnings: List[str] = Field(default_factory=list)


class ExtractRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    sender: Optional[str] = None
    subject: Optional[str] = None
    source: MeetingSource = "gmail"
    create_meeting_record: bool = False
