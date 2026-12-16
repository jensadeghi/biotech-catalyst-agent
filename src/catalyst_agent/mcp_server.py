"""MCP server over the latest snapshot: get_catalysts, get_changes, get_trial."""

from __future__ import annotations

import json
from datetime import date

from mcp.server.mcpserver import MCPServer

from . import store
from .config import path
from .render import calendar_entries

server = MCPServer("biotech-catalyst-agent")


def _latest():
    snap = store.latest(path("snapshots"))
    if snap is None:
        raise ValueError("No snapshot yet. Run `catalyst-agent run` first.")
    return snap


def catalysts_for(ticker: str) -> dict:
    snap = _latest()
    t = ticker.upper().strip()
    e = calendar_entries(snap)
    return {
        "as_of": snap.as_of.isoformat(),
        "ticker": t,
        "company_guided": [json.loads(c.model_dump_json()) for c in e["guided"] if c.ticker == t],
        "registry_implied": [r for r in e["registry"] if r["ticker"] == t],
        "fda_actions": [json.loads(a.model_dump_json()) for a in snap.fda_actions if a.ticker == t],
        "tracked_trials": sorted(n for n, s in snap.trials.items() if t in s.trial.tickers),
    }


def changes_since(since_date: str) -> dict:
    since = date.fromisoformat(since_date)
    changes = [c for c in store.changes_since(path("snapshots"), since) if c.detected >= since]
    return {"since": since.isoformat(), "count": len(changes),
            "changes": [json.loads(c.model_dump_json()) for c in changes]}


def trial(nct_id: str) -> dict:
    snap = _latest()
    s = snap.trials.get(nct_id.upper().strip())
    if s is None:
        return {"error": f"{nct_id} is not in the tracked set as of {snap.as_of}"}
    out = json.loads(s.model_dump_json())
    out["url"] = s.trial.url
    out["as_of"] = snap.as_of.isoformat()
    return out


@server.tool()
def get_catalysts(ticker: str) -> dict:
    """Upcoming catalysts for one ticker: company-guided dates with the exact press-release quote, registry-implied
    readouts (primary completion + lag) with an On track / At risk / Overdue / Unknown rating, and recent FDA actions."""
    return catalysts_for(ticker)


@server.tool()
def get_changes(since_date: str) -> dict:
    """Every change detected between snapshots since `since_date` (YYYY-MM-DD): date slips, status changes,
    endpoint or enrollment edits, new or moved guidance, FDA actions, new publications."""
    return changes_since(since_date)


@server.tool()
def get_trial(nct_id: str) -> dict:
    """One tracked trial: registry record, baseline, rating with reasons, expected readout, company guidance,
    3-bullet summary and PubMed IDs."""
    return trial(nct_id)


def main() -> None:
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
