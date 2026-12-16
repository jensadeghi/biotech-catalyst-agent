"""Date helpers: registry dates ("2026-10" or "2026-10-15"), month arithmetic, follow-up parsing."""

from __future__ import annotations

import calendar
import re
from datetime import date


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def months_between(a: date, b: date) -> float:
    """b - a in months (fractional)."""
    return (b - a).days / 30.4375


def parse_registry_date(s: str | None, *, end_of_month: bool = True) -> date | None:
    """ClinicalTrials.gov dates are 'YYYY-MM-DD' or 'YYYY-MM'. A month-only date means the end of that month
    by default, so a trial is not called overdue before its stated month is over."""
    if not s:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{2})(?:-(\d{2}))?", s.strip())
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    if m.group(3):
        return date(y, mo, int(m.group(3)))
    return date(y, mo, calendar.monthrange(y, mo)[1] if end_of_month else 1)


_UNIT_MONTHS = {"day": 1 / 30.4375, "week": 7 / 30.4375, "month": 1.0, "year": 12.0}
_FOLLOWUP = re.compile(
    r"(?:(?P<unit1>day|week|month|year)s?\s*(?P<n1>\d+(?:\.\d+)?))"      # "Week 52", "Month 12"
    r"|(?:(?P<n2>\d+(?:\.\d+)?)\s*-?\s*(?P<unit2>day|week|month|year)s?)",  # "52 weeks", "12-month"
    re.IGNORECASE,
)


def follow_up_months(time_frame: str | None) -> float | None:
    """Longest duration mentioned in an endpoint time frame, in months. 'Baseline to Week 52' -> 11.95."""
    if not time_frame:
        return None
    best = None
    for m in _FOLLOWUP.finditer(time_frame):
        unit = (m.group("unit1") or m.group("unit2")).lower()
        n = float(m.group("n1") or m.group("n2"))
        months = n * _UNIT_MONTHS[unit]
        if months <= 120 and (best is None or months > best):
            best = months
    return best
