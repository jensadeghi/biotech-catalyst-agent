"""Builds the catalyst web page: catalysts grouped by type, with a stock chart on every ticker.

Works from an existing calendar.json, so it costs nothing beyond free price requests. Writes index.html plus two data
files that the page loads. To view it locally, serve the folder (`python -m http.server`).
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from .config import load_config, load_watchlist
from .grouping import GROUPS, REGISTRY_GROUPS, _registry_group, group
from .net import Http
from .prices import fetch_prices

TEMPLATE = Path(__file__).with_name("page.html")


def load_updates(path: Path | None) -> list[dict]:
    return (yaml.safe_load(path.read_text()) or {}).get("updates", []) if path else []


def _superseded(row: dict, updates: list[dict]) -> int | None:
    """Index of the update that overtakes this row: same ticker, and one of its phrases starts the row's title."""
    for i, u in enumerate(updates):
        if u["ticker"] == row["ticker"] and any(row["title"].startswith(t) for t in u.get("replaces", [])):
            return i
    return None


def page_rows(cal: dict, updates: list[dict]) -> list[dict]:
    """Flat rows for the page, in display order. `due` is the latest date the guidance allows."""
    rows = []
    groups = group(cal)
    for key, _ in GROUPS:
        for c in groups.get(key, []):
            row = {"group": key, "ticker": c["ticker"], "due": c["window_end"], "when": c["date_text"],
                   "title": c["title"], "quote": (c.get("quote") or {}).get("text") or "",
                   "source": c["as_of"], "url": c["source_url"]}
            hit = _superseded(row, updates)
            if hit is not None:
                row["update"] = hit
            rows.append(row)
    for key, _ in REGISTRY_GROUPS:
        for r in cal.get("registry_implied", []):
            if _registry_group(r.get("phase") or "") == key:
                rows.append({"group": "reg_" + key, "ticker": r["ticker"], "due": r["expected_topline"],
                             "title": r["title"], "status": r["status"].replace("_", " ").lower(),
                             "rating": r["rating"], "why": "; ".join(r.get("rating_reasons") or []),
                             "source": r["nct_id"], "url": r["url"]})
    for a in cal.get("fda_actions", []):
        rows.append({"group": "fda_action", "ticker": a["ticker"], "due": a["date"], "title": a["product"],
                     "status": a["action"], "source": a["application"], "url": a["url"]})
    return rows


def _lines(records: list[dict]) -> str:
    return "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in records) + "\n]\n"


def write_page(cal: dict, prices: list[dict], updates: list[dict], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    rows = page_rows(cal, updates)
    present = {r["group"] for r in rows}
    headings = GROUPS + [("reg_" + k, h) for k, h in REGISTRY_GROUPS] + [("fda_action", "Recent FDA actions")]
    meta = {"as_of": cal["as_of"], "groups": [[k, h] for k, h in headings if k in present],
            "updates": [{k: v for k, v in u.items() if k != "replaces"} for u in updates]}
    # "<" is escaped so that no text in the data can close the script element.
    blob = json.dumps(meta, ensure_ascii=False, default=str).replace("<", "\\u003c")
    (out / "index.html").write_text(TEMPLATE.read_text().replace("__META__", blob))
    (out / "catalysts.json").write_text(_lines(rows))
    (out / "prices.json").write_text(_lines(prices))


def build(calendar_json: Path, out: Path, updates_yaml: Path | None = None) -> dict:
    cal = json.loads(calendar_json.read_text())
    cfg = load_config()["prices"]
    http = Http({"query1.finance.yahoo.com": cfg["requests_per_second"]})
    try:
        prices, missing = fetch_prices(http, load_watchlist(), cfg)
    finally:
        http.close()
    updates = load_updates(updates_yaml)
    write_page(cal, prices, updates, out)
    return {"catalysts": len(page_rows(cal, updates)), "charts": len(prices), "no chart": f"{len(missing)} ({', '.join(missing)})"}
