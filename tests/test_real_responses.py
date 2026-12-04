"""Parsers against real responses captured from the live APIs (PLSE, Dec 2026) by scripts/capture_fixtures.py."""

import json
from datetime import date
from pathlib import Path

from catalyst_agent.resolve import auto_accept
from catalyst_agent.sources import ctgov, edgar, pubmed

REAL = Path(__file__).parent / "fixtures" / "real"


def load(name):
    p = REAL / name
    return json.loads(p.read_text()) if p.suffix == ".json" else p.read_text()


def test_ctgov_real_studies_parse():
    trials = [ctgov.parse_study(s) for s in load("ctgov_studies.json")["studies"]]
    assert len(trials) == 3
    t = next(t for t in trials if t.nct_id == "NCT07018596")
    assert t.lead_sponsor == "Pulse Biosciences, Inc." and t.status == "RECRUITING"
    assert t.phases == ["NA"] and t.study_type == "INTERVENTIONAL"
    assert t.primary_completion_date == "2026-10" and t.enrollment == 215
    assert t.primary_endpoints and all(e.measure for e in t.primary_endpoints)
    assert all(ctgov.sponsor_matches(t.lead_sponsor, ["Pulse Biosciences, Inc."]) for t in trials)


def test_sec_real_submissions():
    data = load("sec_submissions.json")
    assert edgar.main_form(data) == "8-K"
    rows = edgar.parse_submissions(data, ["8-K", "8-K/A", "6-K"], date(2026, 1, 1))
    assert rows and all(r["form"] in ("8-K", "8-K/A") for r in rows)
    assert rows == sorted(rows, key=lambda r: r["filing_date"], reverse=True)
    meta = load("sec_filing_meta.json")
    assert rows[0]["accession"] == meta["accession"] and rows[0]["items"] == meta["items"]


def test_sec_real_filing_index():
    rows = edgar.parse_filing_index(load("sec_filing_index.htm"))
    types = [r["type"] for r in rows]
    assert "EX-99.1" in types and "8-K" in types
    docs = edgar.press_release_docs(rows, "8-K", "plse20261105_8k.htm")
    assert docs == ["/Archives/edgar/data/1625101/000143774926035410/ex_1039672.htm"]


def test_pubmed_real_empty_result():
    assert pubmed.parse_esearch(load("pubmed_esearch.json")) == []


def test_sponsor_auto_accept_from_real_bootstrap():
    # Candidates ClinicalTrials.gov returned for "Boston Scientific" on the first real run
    assert auto_accept("Boston Scientific", "Boston Scientific Corporation")
    assert auto_accept("Boston Scientific", "Boston Scientific Japan K.K.")
    assert not auto_accept("Boston Scientific", "Boston Medical Center")
    assert not auto_accept("Boston Scientific", "Boston Children's Hospital")
    assert auto_accept("Argenx", "argenx")
    assert auto_accept("Mannkind", "Mannkind Corporation")
    assert not auto_accept("Alnylam Pharmaceuticals", "University of Alnylam")


def test_openfda_real_drugsfda_alnylam():
    from catalyst_agent.sources import openfda
    data = load("openfda_drugsfda.json")
    assert {a["sponsor_name"] for a in data["results"]} == {"ALNYLAM PHARMS INC"}
    assert all(openfda.same_company("Alnylam Pharmaceuticals", a["sponsor_name"]) for a in data["results"])
    acts = openfda.parse_drugsfda(data, "ALNY", date(2024, 12, 1))
    amvuttra = [a for a in acts if a.product == "AMVUTTRA"]
    # The March 2025 efficacy supplement (ATTR cardiomyopathy) is kept; the same month's labeling supplement is not
    assert [(a.action, a.date) for a in amvuttra] == [("Supplement 6 approved (Efficacy)", date(2025, 3, 20))]


def test_openfda_real_pma_routine_supplements_dropped():
    from catalyst_agent.sources import openfda
    data = load("openfda_pma.json")
    assert all(openfda.same_company("Boston Scientific", r["applicant"]) for r in data["results"])
    kinds = {r.get("supplement_type") for r in data["results"]}
    assert "30-Day Notice" in kinds and "Real-Time Process" in kinds
    assert openfda.parse_pma(data, "BSX", date(2024, 12, 1)) == []   # no panel-track or original PMA in this sample
