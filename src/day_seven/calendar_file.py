"""A calendar file any calendar app opens. Three events each month, all in UTC."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from pckit import clock

from .models import next_month, parse_month

EVENTS = (  # day, hour, short name for the id, title, what to do
    (1, 9, "build", "Build the close sheet", "Run: dayseven build <last month> --usage <file>"),
    (5, 9, "approve", "Approve the close", "Open the close card, check the shares and approve it."),
    (7, 23, "lock", "AWS locks last month in 1 hour", "AWS stops taking changes for last month at 00:00 UTC on day 8."),
)


def _fold(line: str) -> list[str]:
    out = []
    while len(line) > 75:
        out.append(line[:75])
        line = " " + line[75:]
    out.append(line)
    return out


def write_ics(path: Path | str, months: int = 12, start: str | None = None, now: datetime | None = None) -> Path:
    """`months` months from `start` (YYYY-MM, default this month)."""
    now = now or clock.utcnow()
    month = start or f"{now.year:04d}-{now.month:02d}"
    stamp = now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Day Seven//Month close//EN", "CALSCALE:GREGORIAN"]
    for _ in range(months):
        year, mon = parse_month(month)
        for day, hour, tag, title, text in EVENTS:
            begin = datetime(year, mon, day, hour, 0, 0, tzinfo=timezone.utc)
            end = datetime(year, mon, day, hour, 30, 0, tzinfo=timezone.utc)
            lines += ["BEGIN:VEVENT", f"UID:dayseven-{month}-{tag}@day-seven.example", f"DTSTAMP:{stamp}",
                      f"DTSTART:{begin.strftime('%Y%m%dT%H%M%SZ')}", f"DTEND:{end.strftime('%Y%m%dT%H%M%SZ')}",
                      f"SUMMARY:{title}", f"DESCRIPTION:{text}", "END:VEVENT"]
        month = next_month(month)
    lines.append("END:VCALENDAR")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\r\n".join(x for line in lines for x in _fold(line)) + "\r\n").encode("utf-8"))
    return path
