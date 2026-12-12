"""Timezone checks and the event's 30-minute UTC grid."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def valid_timezone(name: str) -> bool:
    if not name or not name.strip():
        return False
    try:
        ZoneInfo(name.strip())
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return False
    return True


# One fixed offset per whole hour. Etc/GMT signs are inverted: Etc/GMT+8 is UTC-8.
# Labels are a city or short name plus the standard UTC offset.
HOUR_ZONES: tuple[tuple[str, str], ...] = (
    ("Etc/GMT+12", "Dateline"),
    ("Etc/GMT+11", "Pago Pago"),
    ("Etc/GMT+10", "Hawaii"),
    ("Etc/GMT+9", "Alaska"),
    ("Etc/GMT+8", "PST"),
    ("Etc/GMT+7", "MST"),
    ("Etc/GMT+6", "CST"),
    ("Etc/GMT+5", "New York"),
    ("Etc/GMT+4", "Atlantic"),
    ("Etc/GMT+3", "São Paulo"),
    ("Etc/GMT+2", "South Georgia"),
    ("Etc/GMT+1", "Azores"),
    ("UTC", "London"),
    ("Etc/GMT-1", "Berlin"),
    ("Etc/GMT-2", "Cairo"),
    ("Etc/GMT-3", "Moscow"),
    ("Etc/GMT-4", "Dubai"),
    ("Etc/GMT-5", "Karachi"),
    ("Etc/GMT-6", "Dhaka"),
    ("Etc/GMT-7", "Bangkok"),
    ("Etc/GMT-8", "Singapore"),
    ("Etc/GMT-9", "Tokyo"),
    ("Etc/GMT-10", "Sydney"),
    ("Etc/GMT-11", "Noumea"),
    ("Etc/GMT-12", "Auckland"),
    ("Etc/GMT-13", "Tonga"),
    ("Etc/GMT-14", "Kiribati"),
)


def format_offset(total_minutes: int) -> str:
    """Standard offset from UTC, such as UTC-8, UTC+5, or UTC+5:30."""
    sign = "+" if total_minutes >= 0 else "-"
    hours, minutes = divmod(abs(total_minutes), 60)
    if minutes:
        return f"UTC{sign}{hours}:{minutes:02d}"
    return f"UTC{sign}{hours}"


def _fixed_offset_minutes(value: str) -> int | None:
    if value in {"UTC", "Etc/GMT", "Etc/UTC", "Etc/Universal"}:
        return 0
    if value.startswith("Etc/GMT+") or value.startswith("Etc/GMT-"):
        return -int(value.removeprefix("Etc/GMT")) * 60
    return None


def timezone_label(name: str) -> str:
    """City or short name, plus the UTC offset. Unknown zones keep their IANA name."""
    key = (name or "").strip()
    for value, city in HOUR_ZONES:
        if value == key:
            minutes = _fixed_offset_minutes(value)
            assert minutes is not None
            return f"{city} ({format_offset(minutes)})"
    if not valid_timezone(key):
        return key
    offset = datetime.now(timezone.utc).astimezone(ZoneInfo(key)).utcoffset()
    if offset is None:
        return key
    return f"{key} ({format_offset(int(offset.total_seconds() // 60))})"


def parse_clock(value: str, *, allow_end: bool = False) -> int | None:
    """Parse HH:MM on a 30-minute boundary. 24:00 is only valid as a window end."""
    text = (value or "").strip()
    if allow_end and text == "24:00":
        return 24 * 60
    parts = text.split(":")
    if len(parts) != 2:
        return None
    try:
        hours = int(parts[0])
        minutes = int(parts[1])
    except ValueError:
        return None
    if hours < 0 or hours > 23 or minutes not in (0, 30):
        return None
    return hours * 60 + minutes


def parse_iso_date(value: str) -> date | None:
    try:
        return date.fromisoformat((value or "").strip())
    except ValueError:
        return None


def format_minutes(minutes: int) -> str:
    if minutes == 24 * 60:
        return "24:00"
    hours, mins = divmod(minutes, 60)
    return f"{hours:02d}:{mins:02d}"


def utc_stamp(moment: datetime) -> str:
    moment = moment.astimezone(timezone.utc).replace(microsecond=0)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc_stamp(value: str) -> datetime | None:
    text = (value or "").strip()
    try:
        moment = datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None
    return moment.replace(tzinfo=timezone.utc)


def is_half_hour(value: str) -> bool:
    moment = parse_utc_stamp(value)
    return moment is not None and moment.minute in (0, 30) and moment.second == 0


def half_hour_stamps(start: str, end: str) -> list[str]:
    """Every 30-minute UTC instant in the half-open range."""
    start_at = parse_utc_stamp(start)
    end_at = parse_utc_stamp(end)
    if start_at is None or end_at is None or start_at >= end_at:
        return []
    moment = start_at.replace(second=0, microsecond=0)
    if moment.minute not in (0, 30):
        moment += timedelta(minutes=30 - (moment.minute % 30))
    elif moment < start_at:
        moment += timedelta(minutes=30)
    stamps: list[str] = []
    while moment < end_at:
        stamps.append(utc_stamp(moment))
        moment += timedelta(minutes=30)
    return stamps
