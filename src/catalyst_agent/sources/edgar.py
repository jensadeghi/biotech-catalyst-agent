"""SEC EDGAR: ticker -> CIK, recent 8-K / 6-K filings, and press-release exhibit text."""

from __future__ import annotations

import html
import re
from datetime import date

from ..models import FilingRef
from ..net import Http

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc_nodash}"


def parse_company_tickers(data: dict) -> dict[str, tuple[int, str]]:
    """company_tickers.json -> {TICKER: (cik, title)}. Class-share suffixes are kept as SEC lists them."""
    return {row["ticker"].upper(): (int(row["cik_str"]), row["title"]) for row in data.values()}


def load_ticker_map(http: Http) -> dict[str, tuple[int, str]]:
    return parse_company_tickers(http.get(TICKERS_URL).json())


def parse_submissions(data: dict, forms: list[str], since: date) -> list[dict]:
    """Recent filings of the given forms on or after `since`, newest first."""
    recent = (data.get("filings") or {}).get("recent") or {}
    out = []
    n = len(recent.get("accessionNumber", []))
    for i in range(n):
        form = recent["form"][i]
        filed = date.fromisoformat(recent["filingDate"][i])
        if form not in forms or filed < since:
            continue
        out.append({
            "accession": recent["accessionNumber"][i],
            "form": form,
            "filing_date": filed,
            "items": (recent.get("items") or [""] * n)[i] or "",
            "primary_document": (recent.get("primaryDocument") or [""] * n)[i] or "",
        })
    return out


def main_form(data: dict) -> str | None:
    """'8-K' for domestic filers, '6-K' for foreign private issuers, from what the company actually files."""
    forms = ((data.get("filings") or {}).get("recent") or {}).get("form") or []
    n8, n6 = sum(f.startswith("8-K") for f in forms), sum(f == "6-K" for f in forms)
    if not n8 and not n6:
        return None
    return "6-K" if n6 > n8 else "8-K"


def wanted(filing: dict, press_release_items: list[str]) -> bool:
    """8-Ks only when they carry a press-release-type item; every 6-K (no items field)."""
    if filing["form"].startswith("8-K"):
        items = {x.strip() for x in filing["items"].split(",") if x.strip()}
        return bool(items & set(press_release_items))
    return True


_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)
_HREF = re.compile(r'href="([^"]+)"', re.I)


def parse_filing_index(index_html: str) -> list[dict]:
    """Rows of the filing index page: description, document href, type (e.g. EX-99.1)."""
    rows = []
    for tr in _ROW.findall(index_html):
        cells = _CELL.findall(tr)
        if len(cells) < 4:
            continue
        href = _HREF.search(cells[2])
        if not href:
            continue
        rows.append({
            "description": html.unescape(_strip_tags(cells[1])).strip(),
            "href": href.group(1),
            "type": html.unescape(_strip_tags(cells[3])).replace("\xa0", " ").strip().upper(),
        })
    return rows


def press_release_docs(rows: list[dict], form: str, primary_document: str) -> list[str]:
    """Exhibit 99.x documents (press releases). A 6-K with no 99 exhibit uses its main document."""
    docs = [r["href"] for r in rows if r["type"].startswith("EX-99") and r["href"].lower().endswith((".htm", ".html", ".txt"))]
    if not docs and form == "6-K" and primary_document:
        docs = [primary_document]
    return docs


def _strip_tags(s: str) -> str:
    return re.sub(r"<[^>]+>", " ", s)


def html_to_text(doc: str) -> str:
    doc = re.sub(r"(?is)<(script|style|head)[^>]*>.*?</\1>", " ", doc)
    doc = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d|table)>", "\n", doc)
    doc = re.sub(r"(?i)</?(b|i|u|em|strong|span|font|a|sup|sub)(\s[^>]*)?>", "", doc)   # inline tags: no extra space
    text = html.unescape(_strip_tags(doc)).replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{2,}", "\n\n", text)
    return text.strip()


def filing_urls(cik: int, accession: str) -> tuple[str, str]:
    acc_nodash = accession.replace("-", "")
    base = ARCHIVE.format(cik=cik, acc_nodash=acc_nodash)
    return base, f"{base}/{accession}-index.htm"


def fetch_filings(http: Http, cik: int, ticker: str, forms: list[str], since: date,
                  press_release_items: list[str]) -> tuple[list[FilingRef], str | None, dict]:
    """New candidate filings for one company. Returns (filings, main form, raw submissions)."""
    data = http.get(SUBMISSIONS_URL.format(cik=cik)).json()
    out = []
    for f in parse_submissions(data, forms, since):
        if not wanted(f, press_release_items):
            continue
        base, index_url = filing_urls(cik, f["accession"])
        out.append(FilingRef(accession=f["accession"], cik=cik, ticker=ticker, form=f["form"],
                             filing_date=f["filing_date"], items=f["items"],
                             url=f"{base}/{f['primary_document']}" if f["primary_document"] else index_url))
    return out, main_form(data), data


def fetch_press_releases(http: Http, filing: FilingRef, primary_document: str = "") -> list[tuple[str, str]]:
    """[(url, plain text)] for each press-release exhibit of a filing. Filing documents never change, so cached."""
    base, index_url = filing_urls(filing.cik, filing.accession)
    rows = parse_filing_index(http.get(index_url, cache=True).text)
    out = []
    for href in press_release_docs(rows, filing.form, primary_document):
        url = href if href.startswith("http") else (f"https://www.sec.gov{href}" if href.startswith("/") else f"{base}/{href}")
        resp = http.get(url, cache=True)
        if resp is not None:
            out.append((url, html_to_text(resp.text)))
    return out
