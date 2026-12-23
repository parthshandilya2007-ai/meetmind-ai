from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.core.security import (
    create_access_token,
    create_oauth_state_token,
    decode_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    verify_oauth_state_token,
    verify_password,
)
from app.main import app
from app.schemas.meeting import MeetingExtractionResult
from app.services.gemini_service import gemini_service
from app.utils.datetime_utils import (
    combine_date_time,
    find_available_slots,
    intervals_overlap,
)


def test_password_hashing_and_verification():
    hashed = hash_password("StrongPass!123")
    assert hashed.startswith("scrypt$")
    assert verify_password("StrongPass!123", hashed) is True
    assert verify_password("WrongPass!123", hashed) is False


def test_jwt_and_oauth_state_tokens():
    token = create_access_token(user_id="u-1", email="user@example.com")
    payload = decode_access_token(token)
    assert payload["sub"] == "u-1"
    assert payload["email"] == "user@example.com"

    state = create_oauth_state_token(user_id="u-1", provider="google")
    state_payload = verify_oauth_state_token(state)
    assert state_payload["sub"] == "u-1"
    assert state_payload["purpose"] == "oauth_state"


def test_oauth_token_encryption_roundtrip():
    secret = "ya29.fake-test-oauth-refresh-token"
    encrypted = encrypt_secret(secret)
    assert encrypted != secret
    assert decrypt_secret(encrypted) == secret


def test_datetime_overlap_and_free_slots_ist():
    tz = ZoneInfo("Asia/Kolkata")
    s1, e1 = combine_date_time("2099-01-10", "15:00", 30, "Asia/Kolkata")
    s2, e2 = combine_date_time("2099-01-10", "15:15", 30, "Asia/Kolkata")
    s3, e3 = combine_date_time("2099-01-10", "15:30", 30, "Asia/Kolkata")
    assert intervals_overlap(s1, e1, s2, e2) is True
    assert intervals_overlap(s1, e1, s3, e3) is False

    slots = find_available_slots(
        busy_intervals=[(datetime(2099, 1, 10, 9, 0, tzinfo=tz), datetime(2099, 1, 10, 10, 0, tzinfo=tz))],
        search_date="2099-01-10",
        duration_minutes=30,
        tz_name="Asia/Kolkata",
        work_start_hour=9,
        work_end_hour=12,
        max_suggestions=3,
    )
    assert len(slots) == 3
    assert slots[0]["start_time"] == "10:00"
    assert slots[0]["timezone"] == "Asia/Kolkata"


def test_gemini_sanitizer_blocks_hallucinations():
    raw = MeetingExtractionResult(
        meeting_detected=True,
        intent="schedule_request",
        title="Project Discussion",
        date="not-a-date",
        start_time="15:00",
        attendees=["real@example.com", "invented@hallucinated.io"],
    )
    sanitized = gemini_service._sanitize_extraction(
        raw,
        raw_text="Hi, can we meet at 3 PM? Copy real@example.com",
        sender="boss@company.com",
    )
    assert sanitized.date is None
    assert sanitized.start_time == "15:00"
    assert sanitized.attendees == ["real@example.com"]
    assert sanitized.needs_clarification is True
    assert len(sanitized.clarification_questions) >= 1


def test_health_endpoint_honest_status():
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["app"] == "MeetMind AI"
    assert body["default_timezone"] == "Asia/Kolkata"
    assert "mongodb" in body["services"]
    assert "gemini" in body["services"]
    assert "google_oauth" in body["services"]
    assert "pubsub" in body["services"]


def test_protected_endpoint_requires_auth():
    client = TestClient(app)
    res = client.get("/api/meetings")
    assert res.status_code == 401
