import json
from datetime import date, datetime, timezone

from catalyst_agent import mcp_server, render, store
from catalyst_agent.models import Catalyst, CatalystKind, Company, Quote, RatingLabel, Snapshot
from catalyst_agent.tracking import registry_readout
from conftest import make_state, make_trial

ACME = Company(ticker="ACME", name="Acme Bio", tier="smid", status="sec")


def snapshot(as_of, pcd="2027-06"):
    t = make_trial(primary_completion_date=pcd)
    s = make_state(t, label=RatingLabel.AT_RISK)
    s.registry_readout = registry_readout(t, 3)
    cat = Catalyst(ticker="ACME", kind=CatalystKind.PDUFA, title="PDUFA | ACMEZA", drug="ACMEZA", date_text="March 15, 2027",
                   window_start=date(2027, 3, 15), window_end=date(2027, 3, 15), source="press_release",
                   quote=Quote(text="The PDUFA date is March 15, 2027.", url="https://x"), source_url="https://x", as_of=as_of)
    return Snapshot(generated_at=datetime(as_of.year, as_of.month, as_of.day, 11, tzinfo=timezone.utc), as_of=as_of,
                    companies=[ACME], trials={t.nct_id: s}, catalysts=[cat])


def test_calendar_files(tmp_path):
    snap = snapshot(date(2026, 12, 1))
    render.write_calendar_md(snap, tmp_path / "calendar.md")
    render.write_calendar_json(snap, tmp_path / "calendar.json")
    md = (tmp_path / "calendar.md").read_text()
    assert "### Due by March 2027" in md and "PDUFA \\| ACMEZA" in md and "| 2027-09 | ACME |" in md
    data = json.loads((tmp_path / "calendar.json").read_text())
    assert data["company_guided"][0]["quote"]["text"].startswith("The PDUFA date")
    assert data["registry_implied"][0]["expected_topline"] == "2027-09-30"


def test_store_and_mcp_tools(tmp_path, monkeypatch):
    store.save(snapshot(date(2026, 11, 1)), tmp_path)
    store.save(snapshot(date(2026, 12, 1), pcd="2027-12"), tmp_path)
    monkeypatch.setattr(mcp_server, "path", lambda key: tmp_path)
    cats = mcp_server.catalysts_for("acme")
    assert cats["company_guided"][0]["date_text"] == "March 15, 2027" and cats["tracked_trials"] == ["NCT05000001"]
    ch = mcp_server.changes_since("2026-11-15")
    assert ch["count"] == 1 and ch["changes"][0]["kind"] == "date_slip"
    assert mcp_server.trial("nct05000001")["trial"]["primary_completion_date"] == "2027-12"
    assert "error" in mcp_server.trial("NCT09999999")
