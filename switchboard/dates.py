"""Code does dates. "Last month" becomes two timestamps here, never in a model."""
from __future__ import annotations

import calendar
import datetime as dt
import re

from . import config

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m} | {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}


def _month(y: int, m: int) -> tuple[dt.date, dt.date]:
    return dt.date(y, m, 1), dt.date(y, m, calendar.monthrange(y, m)[1])


def resolve_period(text: str, today: dt.date | None = None) -> dict | None:
    """Find a period in free text. Returns {label, start, end} as ISO dates, or None."""
    t = (text or "").lower()
    today = today or config.today()
    first_this = today.replace(day=1)
    if "last month" in t or "previous month" in t:
        last = first_this - dt.timedelta(days=1)
        s, e = _month(last.year, last.month)
        label = last.strftime("%B %Y")
    elif "this month" in t:
        s, e, label = first_this, today, today.strftime("%B %Y") + " to date"
    elif "yesterday" in t:
        s = e = today - dt.timedelta(days=1)
        label = s.isoformat()
    elif "today" in t:
        s = e = today
        label = today.isoformat()
    elif m := re.search(r"last (\d+) days", t):
        s, e, label = today - dt.timedelta(days=int(m.group(1))), today, f"last {m.group(1)} days"
    elif "last week" in t:
        start = today - dt.timedelta(days=today.weekday() + 7)
        s, e, label = start, start + dt.timedelta(days=6), "last week"
    elif "this year" in t:
        s, e, label = dt.date(today.year, 1, 1), today, f"{today.year} to date"
    elif m := re.search(r"first week of (\w+)", t):
        mon = MONTHS.get(m.group(1)[:3])
        if not mon:
            return None
        y = today.year if mon <= today.month else today.year - 1
        s, e, label = dt.date(y, mon, 1), dt.date(y, mon, 7), f"first week of {calendar.month_name[mon]} {y}"
    elif m := re.search(r"\b(?:in |for |during )?(january|february|march|april|may|june|july|august|september|october|november|december)\b", t):
        mon = MONTHS[m.group(1)]
        y = today.year if mon <= today.month else today.year - 1
        s, e = _month(y, mon)
        label = f"{calendar.month_name[mon]} {y}"
    else:
        return None
    return {"label": label, "start": s.isoformat(), "end": e.isoformat(),
            "start_ts": f"{s.isoformat()}T00:00:00-0000", "end_ts": f"{e.isoformat()}T23:59:59-0000"}


def windows(start: str, end: str, max_days: int = 31) -> list[tuple[str, str]]:
    """Split a range into PayPal's 31-day transaction-search windows."""
    s, e = dt.date.fromisoformat(start[:10]), dt.date.fromisoformat(end[:10])
    out = []
    while s <= e:
        w_end = min(e, s + dt.timedelta(days=max_days - 1))
        out.append((f"{s.isoformat()}T00:00:00-0000", f"{w_end.isoformat()}T23:59:59-0000"))
        s = w_end + dt.timedelta(days=1)
    return out
