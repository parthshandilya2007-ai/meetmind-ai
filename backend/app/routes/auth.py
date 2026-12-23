import logging
import uuid
from typing import Any, Dict
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_oauth_state_token,
    encrypt_secret,
    get_current_user,
    hash_password,
    verify_oauth_state_token,
    verify_password,
)
from app.database.mongodb import get_db
from app.schemas.user import (
    AuthTokenResponse,
    AutomationPreferences,
    UserLoginRequest,
    UserProfileUpdate,
    UserRegisterRequest,
    UserResponse,
)
from app.services.gmail_service import gmail_service
from app.services.scheduling_service import log_automation_event
from app.utils.datetime_utils import now_utc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["Authentication & Google OAuth"])


def _build_user_response(user_doc: Dict[str, Any], db) -> UserResponse:
    integration = db.integrations.find_one({"user_id": user_doc["id"], "provider": "google"})
    prefs = user_doc.get("automation") or {}
    return UserResponse(
        id=user_doc["id"],
        name=user_doc["name"],
        email=user_doc["email"],
        timezone=user_doc.get("timezone", settings.default_timezone),
        automation=AutomationPreferences.model_validate(prefs),
        google_connected=bool(integration and integration.get("connected")),
        created_at=user_doc["created_at"],
        updated_at=user_doc["updated_at"],
    )


def _create_google_oauth_flow(state: str | None = None) -> Flow:
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.google_redirect_uri],
        }
    }
    return Flow.from_client_config(
        client_config=client_config,
        scopes=settings.google_scopes,
        state=state,
        redirect_uri=settings.google_redirect_uri,
        autogenerate_code_verifier=False,
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest):
    db = get_db()
    email = payload.email.lower().strip()
    if db.users.find_one({"email": email}):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    now = now_utc()
    user_id = str(uuid.uuid4())
    user_doc = {
        "id": user_id,
        "name": payload.name.strip(),
        "email": email,
        "password_hash": hash_password(payload.password),
        "timezone": payload.timezone or settings.default_timezone,
        "automation": AutomationPreferences().model_dump(),
        "created_at": now,
        "updated_at": now,
    }
    db.users.insert_one(user_doc)
    log_automation_event(
        user_id=user_id,
        action="account_created",
        actor="user",
        message=f"Created MeetMind AI account for {email} (mode: approval).",
    )
    token = create_access_token(user_id=user_id, email=email)
    return AuthTokenResponse(access_token=token, user=_build_user_response(user_doc, db))


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: UserLoginRequest):
    db = get_db()
    email = payload.email.lower().strip()
    user_doc = db.users.find_one({"email": email})
    if not user_doc or not verify_password(payload.password, user_doc.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    token = create_access_token(user_id=user_doc["id"], email=user_doc["email"])
    return AuthTokenResponse(access_token=token, user=_build_user_response(user_doc, db))


@router.get("/me", response_model=UserResponse)
def get_me(current_user: Dict[str, Any] = Depends(get_current_user)):
    db = get_db()
    return _build_user_response(current_user, db)


@router.patch("/me", response_model=UserResponse)
def update_profile(
    payload: UserProfileUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = get_db()
    updates: Dict[str, Any] = {"updated_at": now_utc()}
    if payload.name is not None:
        updates["name"] = payload.name.strip()
    if payload.timezone is not None:
        updates["timezone"] = payload.timezone
    if payload.automation is not None:
        updates["automation"] = payload.automation.model_dump()

    db.users.update_one({"id": current_user["id"]}, {"$set": updates})
    updated = db.users.find_one({"id": current_user["id"]})
    if payload.automation is not None:
        log_automation_event(
            user_id=current_user["id"],
            action="settings_updated",
            actor="user",
            message=f"Updated automation preferences (mode: {payload.automation.mode}).",
        )
    return _build_user_response(updated, db)


@router.get("/google/url")
def get_google_oauth_url(current_user: Dict[str, Any] = Depends(get_current_user)):
    if not settings.is_google_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Google OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET "
                "in backend/.env and add GOOGLE_REDIRECT_URI to your Google Cloud OAuth client."
            ),
        )
    state = create_oauth_state_token(user_id=current_user["id"], provider="google")
    flow = _create_google_oauth_flow(state=state)
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    return {"auth_url": auth_url, "redirect_uri": settings.google_redirect_uri}


@router.get("/google/callback")
def google_oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
):
    frontend_redirect = f"{settings.frontend_url.rstrip('/')}/connected-accounts"
    if error:
        return RedirectResponse(url=f"{frontend_redirect}?{urlencode({'google': 'error', 'reason': error})}")
    if not code or not state:
        return RedirectResponse(
            url=f"{frontend_redirect}?{urlencode({'google': 'error', 'reason': 'missing_code_or_state'})}"
        )
    if not settings.is_google_oauth_configured:
        return RedirectResponse(
            url=f"{frontend_redirect}?{urlencode({'google': 'error', 'reason': 'oauth_not_configured'})}"
        )

    try:
        state_payload = verify_oauth_state_token(state)
        user_id = state_payload["sub"]

        flow = _create_google_oauth_flow(state=state)
        flow.fetch_token(code=code)
        creds = flow.credentials

        oauth2_service = build("oauth2", "v2", credentials=creds, cache_discovery=False)
        user_info = oauth2_service.userinfo().get().execute()
        google_email = (user_info.get("email") or "").lower()

        db = get_db()
        existing = db.integrations.find_one({"user_id": user_id, "provider": "google"}) or {}
        refresh_token = creds.refresh_token
        encrypted_refresh = (
            encrypt_secret(refresh_token)
            if refresh_token
            else existing.get("encrypted_refresh_token", "")
        )

        now = now_utc()
        db.integrations.update_one(
            {"user_id": user_id, "provider": "google"},
            {
                "$set": {
                    "user_id": user_id,
                    "provider": "google",
                    "connected": True,
                    "email": google_email,
                    "display_name": user_info.get("name"),
                    "scopes": list(creds.scopes or settings.google_scopes),
                    "encrypted_access_token": encrypt_secret(creds.token or ""),
                    "encrypted_refresh_token": encrypted_refresh,
                    "token_expiry": creds.expiry.isoformat() if creds.expiry else None,
                    "updated_at": now,
                },
                "$setOnInsert": {"created_at": now, "watch_active": False},
            },
            upsert=True,
        )

        # Attempt Pub/Sub watch setup automatically if configured
        watch_status = "not_configured"
        if settings.is_pubsub_configured:
            try:
                gmail_service.setup_watch(user_id)
                watch_status = "active"
            except Exception as watch_exc:
                logger.warning("Gmail watch setup after OAuth failed: %s", watch_exc)
                watch_status = "failed"

        log_automation_event(
            user_id=user_id,
            action="google_connected",
            actor="user",
            message=f"Connected Google account {google_email} (Gmail + Calendar). Watch: {watch_status}.",
        )
        return RedirectResponse(
            url=f"{frontend_redirect}?{urlencode({'google': 'connected', 'email': google_email, 'watch': watch_status})}"
        )
    except Exception as exc:
        logger.exception("Google OAuth callback failed: %s", exc)
        return RedirectResponse(
            url=f"{frontend_redirect}?{urlencode({'google': 'error', 'reason': str(exc)[:120]})}"
        )


@router.post("/google/disconnect")
def disconnect_google(current_user: Dict[str, Any] = Depends(get_current_user)):
    db = get_db()
    user_id = current_user["id"]
    try:
        gmail_service.stop_watch(user_id)
    except Exception:
        pass
    db.integrations.update_one(
        {"user_id": user_id, "provider": "google"},
        {
            "$set": {
                "connected": False,
                "watch_active": False,
                "encrypted_access_token": "",
                "encrypted_refresh_token": "",
                "updated_at": now_utc(),
            }
        },
    )
    log_automation_event(
        user_id=user_id,
        action="google_disconnected",
        actor="user",
        message="Disconnected Google account and cleared stored OAuth tokens.",
    )
    return {"connected": False, "message": "Google account disconnected."}
