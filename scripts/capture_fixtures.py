"""Saves small, real API responses into tests/fixtures/real/ so the parser tests can run on live-shaped data offline.

Run from CI (or anywhere the data hosts are reachable):  python scripts/capture_fixtures.py PLSE
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

from catalyst_agent.config import load_config, load_watchlist
from catalyst_agent.pipeline import make_http
from catalyst_agent.resolve import resolve
from catalyst_agent.sources import ctgov, edgar, openfda, pubmed

OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "real"


def main(ticker: str) -> None:
    load_dotenv()
    OUT.mkdir(parents=True, exist_ok=True)
    http = make_http(load_config())
    company = next(c for c in load_watchlist() if c.ticker == ticker)
    resolve([company], edgar.load_ticker_map(http))

    # ClinicalTrials.gov: first page for the company name, trimmed to 3 studies
    data = http.get(ctgov.BASE, params={"query.spons": company.name, "pageSize": 20}).json()
    studies = data.get("studies", [])[:3]
    (OUT / "ctgov_studies.json").write_text(json.dumps({"studies": studies}, indent=1))

    # SEC: submissions (recent block trimmed to 40 filings) and the newest press-release filing's index page
    sub = http.get(edgar.SUBMISSIONS_URL.format(cik=company.cik)).json()
    recent = sub["filings"]["recent"]
    sub["filings"] = {"recent": {k: v[:40] for k, v in recent.items()}}
    (OUT / "sec_submissions.json").write_text(json.dumps(sub, indent=1))
    rows = [f for f in edgar.parse_submissions(sub, ["8-K", "6-K"], date.today() - timedelta(days=400))
            if edgar.wanted(f, ["7.01", "8.01", "2.02"])]
    if rows:
        _, idx = edgar.filing_urls(company.cik, rows[0]["accession"])
        (OUT / "sec_filing_index.htm").write_text(http.get(idx).text)
        (OUT / "sec_filing_meta.json").write_text(json.dumps({**rows[0], "filing_date": rows[0]["filing_date"].isoformat()}))

    # openFDA: a drug sponsor (Alnylam) and a device applicant (Boston Scientific), searched the way the pipeline does
    for name, url, search in [("openfda_drugsfda.json", openfda.DRUGSFDA, "sponsor_name:ALNYLAM"),
                              ("openfda_drugsfda_brand.json", openfda.DRUGSFDA, "products.brand_name:AMVUTTRA"),
                              ("openfda_pma.json", openfda.PMA, "applicant:BOSTON AND decision_date:[2025-01-01 TO 2026-12-31]")]:
        r = http.get(url, params={"search": search, "limit": 100}, allow_404=True)
        (OUT / name).write_text(json.dumps(r.json() if r is not None else {"status": 404, "search": search}, indent=1))
    if studies:
        nct = studies[0]["protocolSection"]["identificationModule"]["nctId"]
        r = http.get(pubmed.ESEARCH, params={"db": "pubmed", "term": f"{nct}[si]", "retmode": "json"})
        (OUT / "pubmed_esearch.json").write_text(json.dumps(r.json(), indent=1))
    print("saved", sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "PLSE")
