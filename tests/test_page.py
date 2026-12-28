import json
from datetime import datetime, timedelta, timezone

import yaml

from catalyst_agent import page, prices
from catalyst_agent.config import ROOT, load_config, load_watchlist
from catalyst_agent.models import Company


def _chart(days=30, last_end_offset_h=-1, now=datetime(2026, 12, 28, 19, tzinfo=timezone.utc)):
    """A chart response in Yahoo's shape whose last bar is today, with the session ending `last_end_offset_h` from now."""
    stamps = [int((now - timedelta(days=days - 1 - i, hours=4)).timestamp()) for i in range(days)]
    return now, {"chart": {"result": [{
        "meta": {"symbol": "ABC", "longName": "Abc Inc", "currency": "USD", "gmtoffset": -18000,
                 "currentTradingPeriod": {"regular": {"end": int((now + timedelta(hours=last_end_offset_h)).timestamp())}}},
        "timestamp": stamps, "indicators": {"quote": [{"close": [10.0 + i for i in range(days)]}]}}]}}


def _company(ticker, status):
    return Company(ticker=ticker, tier="smid", status=status)


def test_open_session_is_not_a_close():
    now, open_now = _chart(last_end_offset_h=2)
    assert prices.parse_chart(open_now, now)["dates"][-1] == "2026-12-27"
    now, closed = _chart(last_end_offset_h=-1)
    assert prices.parse_chart(closed, now)["dates"][-1] == "2026-12-28"


def test_gaps_are_skipped_and_dead_series_dropped():
    now, p = _chart()
    p["chart"]["result"][0]["indicators"]["quote"][0]["close"][3] = None
    assert len(prices.parse_chart(p, now)["closes"]) == 29
    now, stub = _chart(days=1)
    assert prices.parse_chart(stub, now) is None
    now, stale = _chart()
    assert prices.parse_chart(stale, now + timedelta(days=30)) is None
    assert prices.parse_chart({"chart": {"result": None}}, now) is None


def test_foreign_and_private_names_never_use_a_lookalike_us_ticker():
    symbols = load_config()["prices"]["symbols"]
    assert prices.symbol_for(_company("PLSE", "sec"), symbols) == "PLSE"
    assert prices.symbol_for(_company("UCB", "no_sec"), symbols) == "UCB.BR"
    assert prices.symbol_for(_company("CSL", "no_sec"), symbols) == "CSL.AX"
    assert prices.symbol_for(_company("XYZ", "no_sec"), symbols) is None
    assert prices.symbol_for(_company("Kardium", "private"), symbols) is None
    assert set(symbols) <= {c.ticker for c in load_watchlist()}


def _cal():
    return {"as_of": "2026-12-16", "registry_implied": [], "fda_actions": [], "company_guided": [
        {"ticker": t, "kind": "PDUFA", "title": title, "quote": {"text": "</script><b>"}, "nct_id": None,
         "window_start": "2027-01-01", "window_end": "2027-01-01", "date_text": "x", "source_url": "https://example.com",
         "as_of": "2026-11-01"} for t, title in [("AAA", "Drug PDUFA date"), ("BBB", "Drug PDUFA date")]]}


def test_updates_flag_only_the_rows_they_overtake():
    rows = page.page_rows(_cal(), [{"ticker": "AAA", "replaces": ["Drug PDUFA"], "text": "moved"}])
    assert [r.get("update") for r in rows] == [0, None]


def test_write_page(tmp_path):
    updates = [{"ticker": "AAA", "date": "2026-12-20", "text": "</script>", "url": "https://example.com", "replaces": []}]
    page.write_page(_cal(), [{"ticker": "AAA"}], updates, tmp_path)
    html = (tmp_path / "index.html").read_text()
    assert "__META__" not in html and "\\u003c/script>" in html
    assert len(json.loads((tmp_path / "catalysts.json").read_text())) == 2


def test_updates_file_is_complete():
    for u in yaml.safe_load((ROOT / "updates.yaml").read_text())["updates"]:
        assert u["ticker"] and u["date"] and u["text"] and u["url"].startswith("https://")
