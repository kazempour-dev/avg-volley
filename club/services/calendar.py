"""RFC 5545 calendar output for one match or the whole season."""
from datetime import UTC

from ..models import Match

STATUS = {Match.Status.CANCELLED: "CANCELLED", Match.Status.POSTPONED: "TENTATIVE"}


def _escape(value):
    value = str(value).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return value.replace("\r\n", "\\n").replace("\n", "\\n")


def _fold(line):
    """Lines may not exceed 75 bytes; continuation lines start with a space."""
    parts, current = [], ""
    for character in line:
        if len((current + character).encode()) > 73:
            parts.append(current)
            current = ""
        current += character
    return "\r\n ".join([*parts, current])


def _utc(moment):
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _event(match, absolute_url):
    return [
        "BEGIN:VEVENT",
        f"UID:{match.pk}@avgvolley.ch",
        f"DTSTAMP:{_utc(match.updated_at)}",
        f"SEQUENCE:{match.version}",
        f"DTSTART:{_utc(match.starts_at)}",
        f"DTEND:{_utc(match.ends_at)}",
        f"SUMMARY:{_escape(match)}",
        f"LOCATION:{_escape(f'{match.venue.name}, {match.venue.address}')}",
        f"STATUS:{STATUS.get(match.status, 'CONFIRMED')}",
        f"URL:{absolute_url(match.get_absolute_url())}",
        "END:VEVENT",
    ]


def render(matches, absolute_url):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AVG//Matches//FR", "CALSCALE:GREGORIAN", "X-WR-CALNAME:AVG Volley"]
    for match in matches:
        lines += _event(match, absolute_url)
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
