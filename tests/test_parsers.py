from datetime import date

from catalyst_agent.models import Tier
from catalyst_agent.sources import ctgov, edgar, openfda, pubmed
from conftest import fixture, make_trial


def test_ctgov_parse_study():
    t = ctgov.parse_study(fixture("ctgov_study.json"))
    assert t.nct_id == "NCT05000001"
    assert t.title.startswith("A Phase 3 Study of DRUG-1")
    assert t.lead_sponsor == "Acme Bio, Inc."
    assert t.phases == ["PHASE3"] and t.status == "RECRUITING"
    assert t.primary_completion_date == "2027-06" and t.primary_completion_type == "ESTIMATED"
    assert (t.enrollment, t.enrollment_type) == (300, "ESTIMATED")
    assert t.primary_endpoints[0].time_frame == "Baseline to Week 6"
    assert t.arm_count == 2 and t.interventions == ["DRUG-1", "Placebo"]
    assert t.url == "https://clinicaltrials.gov/study/NCT05000001"


def test_ctgov_parse_study_tolerates_missing_modules():
    t = ctgov.parse_study({"protocolSection": {"identificationModule": {"nctId": "NCT00000001"}}})
    assert t.nct_id == "NCT00000001" and t.status == "UNKNOWN" and t.primary_endpoints == []


def test_sponsor_match_is_exact_after_normalizing():
    assert ctgov.sponsor_matches("Acme Bio, Inc.", ["acme bio inc"])
    assert not ctgov.sponsor_matches("Acme Biologics", ["Acme Bio, Inc."])


def test_in_scope_by_tier(cfg):
    today = date(2026, 12, 4)
    assert ctgov.in_scope(make_trial(), Tier.LARGE, cfg, today)
    assert not ctgov.in_scope(make_trial(phases=["PHASE2"]), Tier.LARGE, cfg, today)
    assert not ctgov.in_scope(make_trial(primary_completion_date="2031-01"), Tier.LARGE, cfg, today)
    device = make_trial(phases=["NA"], enrollment=150)
    assert ctgov.in_scope(device, Tier.LARGE, cfg, today)
    assert ctgov.in_scope(make_trial(phases=["PHASE1"]), Tier.SMID, cfg, today)
    assert ctgov.in_scope(make_trial(status="COMPLETED", primary_completion_date="2026-05"), Tier.SMID, cfg, today)
    assert not ctgov.in_scope(make_trial(status="COMPLETED", primary_completion_date="2024-05"), Tier.SMID, cfg, today)
    assert ctgov.in_scope(make_trial(status="TERMINATED", last_update="2026-09-01"), Tier.SMID, cfg, today)
    assert not ctgov.in_scope(make_trial(status="TERMINATED", last_update="2012-03-01"), Tier.SMID, cfg, today)
    assert not ctgov.in_scope(make_trial(study_type="OBSERVATIONAL"), Tier.SMID, cfg, today)


def test_edgar_company_tickers():
    m = edgar.parse_company_tickers({"0": {"cik_str": 320193, "ticker": "aapl", "title": "Apple Inc."}})
    assert m == {"AAPL": (320193, "Apple Inc.")}


def test_edgar_submissions_filters_by_form_and_date():
    data = fixture("sec_submissions.json")
    rows = edgar.parse_submissions(data, ["8-K", "8-K/A", "6-K"], date(2026, 6, 1))
    assert [r["accession"] for r in rows] == ["0001234567-26-000050", "0001234567-26-000040", "0001234567-26-000030"]
    wanted = [r["accession"] for r in rows if edgar.wanted(r, ["7.01", "8.01", "2.02"])]
    assert wanted == ["0001234567-26-000050", "0001234567-26-000030"]   # 5.02 (officer change) skipped
    assert edgar.main_form(data) == "8-K"
    assert edgar.main_form({"filings": {"recent": {"form": ["6-K", "6-K", "20-F"]}}}) == "6-K"


def test_edgar_filing_index_and_press_release_docs():
    rows = edgar.parse_filing_index(fixture("sec_filing_index.htm"))
    assert [r["type"] for r in rows] == ["8-K", "EX-99.1", "GRAPHIC"]
    assert edgar.press_release_docs(rows, "8-K", "acme-20260812.htm") == [
        "/Archives/edgar/data/1234567/000123456726000030/ex99-1.htm"]
    assert edgar.press_release_docs(rows[:1], "6-K", "main.htm") == ["main.htm"]
    assert edgar.press_release_docs(rows[:1], "8-K", "main.htm") == []


def test_edgar_html_to_text():
    t = edgar.html_to_text("<html><head><style>x{}</style></head><p>Topline&nbsp;data in <b>1H 2027</b>.</p><p>Next</p>")
    assert t == "Topline data in 1H 2027.\nNext"
    assert "x{}" not in t


def test_edgar_urls():
    base, idx = edgar.filing_urls(1234567, "0001234567-26-000030")
    assert base == "https://www.sec.gov/Archives/edgar/data/1234567/000123456726000030"
    assert idx.endswith("/0001234567-26-000030-index.htm")


def test_openfda_drugsfda():
    acts = openfda.parse_drugsfda(fixture("openfda_drugsfda.json"), "ACME", date(2024, 12, 1))
    assert [(a.action, a.date) for a in acts] == [
        ("Original approval (Type 1 - New Molecular Entity)", date(2025, 6, 10)),
        ("Supplement 6 approved (Efficacy)", date(2026, 11, 20)),
    ]   # the labeling supplement is routine and left out
    assert acts[0].product == "ACMEZA" and acts[0].url.endswith("ApplNo=215000")


def test_openfda_pma():
    acts = openfda.parse_pma(fixture("openfda_pma.json"), "ACME", date(2024, 12, 1))
    assert len(acts) == 1   # the 30-day notice and the 2021 original are left out
    a = acts[0]
    assert a.application == "P200010/S012" and a.product == "ACME VALVE SYSTEM"
    assert a.action == "Panel Track: APPR (Labeling change - indications)"


def test_pubmed_esearch():
    assert pubmed.parse_esearch(fixture("pubmed_esearch.json")) == ["40123456", "39876543"]
    assert pubmed.parse_esearch({}) == []


def test_sec_user_agent_fallback(monkeypatch):
    from catalyst_agent.net import sec_user_agent
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    monkeypatch.delenv("GITHUB_REPOSITORY_OWNER", raising=False)
    assert sec_user_agent() == ""
    monkeypatch.setenv("GITHUB_REPOSITORY_OWNER", "octo")
    assert sec_user_agent() == "biotech-catalyst-agent octo@users.noreply.github.com"
    monkeypatch.setenv("SEC_USER_AGENT", "Jane Doe alias@example.com")
    assert sec_user_agent() == "Jane Doe alias@example.com"


def test_openfda_same_company():
    assert openfda.same_company("Alnylam Pharmaceuticals", "ALNYLAM PHARMS INC")
    assert openfda.same_company("Boston Scientific", "BOSTON SCIENTIFIC CORP")
    assert not openfda.same_company("Boston Scientific", "BOSTON MEDICAL PRODUCTS INC")
    assert openfda.same_company("Argenx", "ARGENX BV")
    assert not openfda.same_company("Glaukos", "GLAXOSMITHKLINE")
