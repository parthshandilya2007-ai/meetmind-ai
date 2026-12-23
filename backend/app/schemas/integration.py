from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class IntegrationStatusResponse(BaseModel):
    provider: str
    connected: bool = False
    email: Optional[str] = None
    scopes: List[str] = Field(default_factory=list)
    watch_active: bool = False
    watch_expiration: Optional[str] = None
    history_id: Optional[str] = None
    last_sync_at: Optional[str] = None
    configured_in_env: bool = False
    pubsub_configured: bool = False
    details: Dict[str, Any] = Field(default_factory=dict)


class ProcessedEmailResponse(BaseModel):
    id: str
    email_id: str
    thread_id: Optional[str] = None
    sender: str = ""
    subject: str = ""
    snippet: str = ""
    received_at: Optional[str] = None
    processed_at: datetime
    intent: str = "not_meeting"
    meeting_detected: bool = False
    meeting_id: Optional[str] = None
    status: str = "processed"
    ai_summary: Optional[str] = None


class AutomationLogResponse(BaseModel):
    id: str
    user_id: str
    action: str
    actor: str = "meetmind_agent"
    status: str = "success"
    message: str
    meeting_id: Optional[str] = None
    email_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class PubSubMessage(BaseModel):
    data: Optional[str] = None
    messageId: Optional[str] = None
    publishTime: Optional[str] = None
    attributes: Dict[str, str] = Field(default_factory=dict)


class PubSubWebhookPayload(BaseModel):
    message: PubSubMessage
    subscription: Optional[str] = None


class EmailAnalyzeRequest(BaseModel):
    sender: str = "unknown@example.com"
    subject: str = ""
    body: str = Field(min_length=1, max_length=15000)
    email_id: Optional[str] = None
    save_as_processed: bool = True
