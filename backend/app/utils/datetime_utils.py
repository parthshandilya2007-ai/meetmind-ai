from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def get_zoneinfo(tz_name: str = "Asia/Kolkata") -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("Asia/Kolkata")


def now_in_tz(tz_name: str = "Asia/Kolkata") -> datetime:
    return datetime.now(get_zoneinfo(tz_name))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def to_utc_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def combine_date_time(
    date_str: str,
    time_str: str,
    duration_minutes: int = 30,
    tz_name: str = "Asia/Kolkata",
) -> Tuple[datetime, datetime]:
    tz = get_zoneinfo(tz_name)
    parsed_date = date.fromisoformat(date_str)
    parts = time_str.strip().split(":")
    hour = int(parts[0])
    minute = int(parts[1]) if len(parts) > 1 else 0
    parsed_time = time(hour=hour, minute=minute)
    start_local = datetime.combine(parsed_date, parsed_time, tzinfo=tz)
    end_local = start_local + timedelta(minutes=duration_minutes)
    return start_local, end_local


def parse_iso_datetime(value: str, tz_name: str = "Asia/Kolkata") -> datetime:
    normalized = value.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=get_zoneinfo(tz_name))
    return dt


def intervals_overlap(
    start_a: datetime,
    end_a: datetime,
    start_b: datetime,
    end_b: datetime,
) -> bool:
    a_s = start_a.astimezone(timezone.utc)
    a_e = end_a.astimezone(timezone.utc)
    b_s = start_b.astimezone(timezone.utc)
    b_e = end_b.astimezone(timezone.utc)
    return a_s < b_e and b_s < a_e


def find_available_slots(
    busy_intervals: List[Tuple[datetime, datetime]],
    search_date: str,
    duration_minutes: int = 30,
    tz_name: str = "Asia/Kolkata",
    work_start_hour: int = 9,
    work_end_hour: int = 19,
    max_suggestions: int = 5,
    step_minutes: int = 30,
) -> List[Dict[str, str]]:
    tz = get_zoneinfo(tz_name)
    target_date = date.fromisoformat(search_date)
    day_start = datetime.combine(target_date, time(hour=work_start_hour, minute=0), tzinfo=tz)
    day_end = datetime.combine(target_date, time(hour=work_end_hour, minute=0), tzinfo=tz)
    now_local = now_in_tz(tz_name)

    normalized_busy = [
        (s.astimezone(tz), e.astimezone(tz))
        for s, e in busy_intervals
        if e > s
    ]
    normalized_busy.sort(key=lambda pair: pair[0])

    suggestions: List[Dict[str, str]] = []
    cursor = day_start
    delta = timedelta(minutes=duration_minutes)
    step = timedelta(minutes=step_minutes)

    while cursor + delta <= day_end and len(suggestions) < max_suggestions:
        candidate_end = cursor + delta
        if candidate_end > now_local:
            has_conflict = any(
                intervals_overlap(cursor, candidate_end, bs, be)
                for bs, be in normalized_busy
            )
            if not has_conflict:
                suggestions.append(
                    {
                        "date": cursor.strftime("%Y-%m-%d"),
                        "start_time": cursor.strftime("%H:%M"),
                        "end_time": candidate_end.strftime("%H:%M"),
                        "start_datetime": cursor.isoformat(),
                        "end_datetime": candidate_end.isoformat(),
                        "timezone": tz_name,
                        "label": f"{cursor.strftime('%a, %b %d · %I:%M %p')} - {candidate_end.strftime('%I:%M %p')}",
                    }
                )
        cursor += step

    return suggestions


def format_human_datetime(dt_iso: str, tz_name: str = "Asia/Kolkata") -> str:
    dt = parse_iso_datetime(dt_iso, tz_name).astimezone(get_zoneinfo(tz_name))
    return dt.strftime("%a, %d %b %Y at %I:%M %p %Z")


def is_valid_date_str(value: Optional[str]) -> bool:
    if not value:
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def is_valid_time_str(value: Optional[str]) -> bool:
    if not value:
        return False
    try:
        parts = value.strip().split(":")
        if len(parts) < 2:
            return False
        h, m = int(parts[0]), int(parts[1])
        return 0 <= h <= 23 and 0 <= m <= 59
    except ValueError:
        return False
