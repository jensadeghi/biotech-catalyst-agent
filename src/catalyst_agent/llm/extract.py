"""Catalyst-date extraction from press releases, with a word-for-word quote check on every date."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import date

from ..models import Catalyst, CatalystKind, EnrollmentUpdate, Quote
from .prompts import EXTRACT_SCHEMA, EXTRACT_SYSTEM
from .runner import LlmRequest

_QUOTES = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " ", "‑": "-"}


def normalize(text: str) -> str:
    """Same characters, standard punctuation, single spaces. Case and wording are untouched."""
    text = unicodedata.normalize("NFKC", text)
    for k, v in _QUOTES.items():
        text = text.replace(k, v)
    return re.sub(r"\s+", " ", text).strip()


def quote_in_text(quote: str, text: str) -> bool:
    q = normalize(quote).strip(" .\"'")
    return len(q) >= 12 and q in normalize(text)


def mentions_keyword(text: str, keywords: list[str]) -> bool:
    low = text.lower()
    return any(k.lower() in low for k in keywords)


def request_id(url: str) -> str:
    return "x-" + hashlib.sha1(url.encode()).hexdigest()[:20]


def build_request(model: str, ticker: str, company: str, url: str, filed: date, text: str,
                  max_chars: int) -> tuple[LlmRequest, str | None]:
    note = None
    if len(text) > max_chars:
        note = f"{ticker}: press release {url} is {len(text):,} characters; only the first {max_chars:,} were sent"
        text = text[:max_chars]
    user = (f"Company: {company} ({ticker})\nRelease date: {filed.isoformat()}\nSource: {url}\n\n"
            f"<press_release>\n{text}\n</press_release>")
    return LlmRequest(custom_id=request_id(url), model=model, system=EXTRACT_SYSTEM, user=user,
                      schema=EXTRACT_SCHEMA, max_tokens=4000), note


def _date(s: str) -> date | None:
    try:
        return date.fromisoformat(s[:10])
    except (TypeError, ValueError):
        return None


def to_records(data: dict, ticker: str, url: str, text: str, filed: date) -> tuple[list[Catalyst], list[EnrollmentUpdate], list[str]]:
    """Validated catalysts and enrollment updates. Anything whose quote is not in the release is dropped and logged."""
    cats, enrolls, dropped = [], [], []
    for c in data.get("catalysts", []):
        q = c.get("quote", "")
        if not quote_in_text(q, text):
            dropped.append(f"{ticker}: dropped '{c.get('title')}' ({c.get('date_text')}): quote not found in {url}")
            continue
        start, end = _date(c.get("window_start", "")), _date(c.get("window_end", ""))
        if not start or not end or end < start:
            dropped.append(f"{ticker}: dropped '{c.get('title')}': unreadable date window {c.get('window_start')}..{c.get('window_end')}")
            continue
        try:
            kind = CatalystKind(c["kind"])
        except ValueError:
            kind = CatalystKind.OTHER
        nct = (c.get("nct_id") or "").strip().upper() or None
        if nct and not re.fullmatch(r"NCT\d{8}", nct):
            nct = None
        cats.append(Catalyst(
            ticker=ticker, kind=kind, title=c.get("title") or kind.value, drug=c.get("drug") or c.get("trial_name"),
            nct_id=nct, date_text=c.get("date_text", ""), window_start=start, window_end=end, source="press_release",
            quote=Quote(text=normalize(q), url=url), source_url=url, as_of=filed,
        ))
    for e in data.get("enrollment_updates", []):
        q = e.get("quote", "")
        if not quote_in_text(q, text):
            dropped.append(f"{ticker}: dropped enrollment update for {e.get('trial_name') or e.get('nct_id')}: quote not found in {url}")
            continue
        nct = (e.get("nct_id") or "").strip().upper() or None
        enrolls.append(EnrollmentUpdate(
            ticker=ticker, trial_name=e.get("trial_name"), nct_id=nct if nct and re.fullmatch(r"NCT\d{8}", nct) else None,
            enrolled=e.get("enrolled"), target=e.get("target"), complete=bool(e.get("complete")), as_of=filed,
            quote=Quote(text=normalize(q), url=url),
        ))
    return cats, enrolls, dropped
