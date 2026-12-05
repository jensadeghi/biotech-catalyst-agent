"""PubMed E-utilities: papers that list a trial's NCT ID as a secondary source ID."""

from __future__ import annotations

import os

from ..net import Http

ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"


def parse_esearch(data: dict) -> list[str]:
    return list((data.get("esearchresult") or {}).get("idlist") or [])


def publications_for(http: Http, nct_id: str) -> list[str]:
    params = {"db": "pubmed", "term": f"{nct_id}[si]", "retmode": "json", "retmax": 50, "tool": "biotech-catalyst-agent"}
    if os.environ.get("NCBI_API_KEY"):
        params["api_key"] = os.environ["NCBI_API_KEY"]
    return parse_esearch(http.get(ESEARCH, params=params).json())
