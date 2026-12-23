import base64
import json
import logging

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, status

from app.core.security import verify_webhook_token
from app.schemas.integration import PubSubWebhookPayload
from app.workers.email_worker import process_pubsub_history_notification

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/webhooks", tags=["Webhooks"])


@router.post("/gmail/pubsub", status_code=status.HTTP_200_OK)
async def gmail_pubsub_webhook(
    payload: PubSubWebhookPayload,
    background_tasks: BackgroundTasks,
    token: str | None = Query(default=None),
    x_meetmind_token: str | None = Header(default=None),
):
    """Receive Google Cloud Pub/Sub push notifications for Gmail inbox updates.

    Security: requires a matching PUBSUB_VERIFICATION_TOKEN passed as `?token=`
    or `X-MeetMind-Token` header.
    """
    provided = x_meetmind_token or token
    if not verify_webhook_token(provided):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or unconfigured Pub/Sub webhook verification token.",
        )

    encoded = payload.message.data
    if not encoded:
        return {"status": "ignored", "reason": "Empty message data"}

    try:
        decoded_bytes = base64.b64decode(encoded)
        event_data = json.loads(decoded_bytes.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Malformed Pub/Sub message data: {exc}",
        )

    email_address = event_data.get("emailAddress")
    history_id = event_data.get("historyId")
    if not email_address or not history_id:
        return {"status": "ignored", "reason": "Missing emailAddress or historyId"}

    # Process asynchronously so Pub/Sub receives prompt 200 ACK
    background_tasks.add_task(
        process_pubsub_history_notification,
        email_address=str(email_address),
        new_history_id=str(history_id),
    )
    return {"status": "accepted", "email": email_address, "history_id": str(history_id)}
