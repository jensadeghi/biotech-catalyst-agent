"""One year of daily closes per watchlist name, for the hover charts on the catalyst page.

Prices come from Yahoo Finance's public chart endpoint. It needs no key, but it is unofficial and can change.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from .models import Company, CompanyStatus
from .net import Http

log = logging.getLogger(__name__)

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}"
MIN_POINTS = 20          # delisted symbols come back as a one-day stub
MAX_AGE_DAYS = 14        # a series that stopped trading is not shown as current
LISTED = {CompanyStatus.SEC, CompanyStatus.UNVERIFIED, CompanyStatus.PENDING_DEAL}


def symbol_for(company: Company, symbols: dict[str, str]) -> str | None:
    """Market symbol, or None. A name that is not a US listing needs an explicit entry in config.yaml, because its
    short name can be some other company's ticker (UCB, CSL)."""
    if company.ticker in symbols:
        return symbols[company.ticker]
    if company.status in LISTED and " " not in company.ticker:
        return company.ticker
    return None


def parse_chart(payload: dict, now: datetime | None = None) -> dict | None:
    """Completed daily closes from a chart response, or None if there is no usable current series."""
    now = now or datetime.now(timezone.utc)
    result = ((payload.get("chart") or {}).get("result") or [None])[0]
    if not result:
        return None
    meta = result["meta"]
    stamps = result.get("timestamp") or []
    closes = ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    tz = timezone(timedelta(seconds=meta.get("gmtoffset") or 0))
    session_end = ((meta.get("currentTradingPeriod") or {}).get("regular") or {}).get("end")
    session_day = datetime.fromtimestamp(session_end, tz).date() if session_end else None
    by_day = {}
    for t, c in zip(stamps, closes):
        day = datetime.fromtimestamp(t, tz).date()
        if c is None or (day == session_day and now.timestamp() < session_end):
            continue             # no trade that day, or the session is still open and this is not a close yet
        by_day[day] = float(f"{c:.5g}")
    days = sorted(by_day)
    if len(days) < MIN_POINTS or (now.date() - days[-1]).days > MAX_AGE_DAYS:
        return None
    return {"symbol": meta["symbol"], "name": meta.get("longName") or meta.get("shortName") or meta["symbol"],
            "currency": meta.get("currency") or "", "dates": [d.isoformat() for d in days],
            "closes": [by_day[d] for d in days]}


def fetch_prices(http: Http, companies: list[Company], cfg: dict) -> tuple[list[dict], list[str]]:
    """(price records, tickers with no chart). One failed symbol never stops the rest."""
    def one(c: Company) -> dict | None:
        symbol = symbol_for(c, cfg.get("symbols") or {})
        if not symbol:
            return None
        try:
            resp = http.get(URL.format(quote(symbol)), {"range": cfg.get("range", "1y"), "interval": "1d"},
                            allow_404=True, retries=5)
            series = parse_chart(resp.json()) if resp is not None else None
        except Exception as e:
            log.warning("no prices for %s (%s): %s", c.ticker, symbol, e)
            return None
        return {"ticker": c.ticker, **series} if series else None

    active = [c for c in companies if c.active]
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(one, active))
    return [r for r in found if r], [c.ticker for c, r in zip(active, found) if not r]
