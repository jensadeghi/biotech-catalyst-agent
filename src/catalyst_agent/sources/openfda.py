"""openFDA: drug approvals and supplements (drugsfda) and device PMA decisions."""

from __future__ import annotations

import os
import re
from datetime import date, datetime

from ..models import FdaAction
from ..net import Http

DRUGSFDA = "https://api.fda.gov/drug/drugsfda.json"
PMA = "https://api.fda.gov/device/pma.json"


def _params(search: str, limit: int = 100, **extra) -> dict:
    p = {"search": search, "limit": limit, **extra}
    if os.environ.get("OPENFDA_API_KEY"):
        p["api_key"] = os.environ["OPENFDA_API_KEY"]
    return p


def _q(name: str) -> str:
    return '"' + name.replace('"', "") + '"'


def parse_drugsfda(data: dict, ticker: str, since: date) -> list[FdaAction]:
    out = []
    for app in data.get("results", []):
        appno = app.get("application_number", "")
        products = sorted({p.get("brand_name", "") for p in app.get("products") or [] if p.get("brand_name")})
        product = ", ".join(products) or (app.get("openfda") or {}).get("generic_name", [""])[0]
        for sub in app.get("submissions") or []:
            if sub.get("submission_status") != "AP" or not sub.get("submission_status_date"):
                continue
            d = datetime.strptime(sub["submission_status_date"], "%Y%m%d").date()
            if d < since:
                continue
            kind = sub.get("submission_type", "")
            klass = sub.get("submission_class_code_description") or sub.get("submission_class_code") or ""
            if kind != "ORIG" and "EFFICACY" not in (sub.get("submission_class_code") or "").upper():
                continue   # labeling, manufacturing and other routine supplements are not catalysts
            action = "Original approval" if kind == "ORIG" else f"Supplement {sub.get('submission_number', '')} approved"
            if klass:
                action += f" ({klass})"
            out.append(FdaAction(
                ticker=ticker, source="drugsfda", application=appno, product=product, action=action, date=d,
                url=f"https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo={appno[3:] if appno[:3] in ('NDA', 'BLA', 'AND') else appno}",
            ))
    return out


def _material_pma_supplement(r: dict) -> bool:
    """Panel-track supplements: new indications or major design changes, reviewed like an original PMA. 30-day notices,
    real-time, 180-day and special supplements are routine (their 'Labeling Change - Indications/instructions/...'
    reason is a catch-all that also covers shelf life and trade names), so they are left out."""
    return "panel track" in (r.get("supplement_type") or "").lower()


def parse_pma(data: dict, ticker: str, since: date) -> list[FdaAction]:
    out = []
    for r in data.get("results", []):
        if not r.get("decision_date"):
            continue
        d = date.fromisoformat(r["decision_date"])
        if d < since:
            continue
        pma, sup = r.get("pma_number", ""), r.get("supplement_number", "")
        if sup and not _material_pma_supplement(r):
            continue
        app = f"{pma}/{sup}" if sup else pma
        what = r.get("supplement_type") or "Original PMA"
        reason = r.get("supplement_reason")
        action = f"{what}: {r.get('decision_code', '')}" + (f" ({reason})" if reason else "")
        out.append(FdaAction(
            ticker=ticker, source="pma", application=app, product=r.get("trade_name") or r.get("generic_name") or "",
            action=action, date=d,
            url=f"https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpma/pma.cfm?id={pma}{sup}",
        ))
    return out


def _words(name: str) -> list[str]:
    return re.sub(r"[^A-Z0-9 ]+", " ", name.upper()).split()


def same_company(name: str, fda_name: str) -> bool:
    """openFDA abbreviates sponsors ('ALNYLAM PHARMS INC'), so match the first word exactly and the second by its
    first five letters: Alnylam Pharmaceuticals ~ ALNYLAM PHARMS INC, but Boston Scientific !~ BOSTON MEDICAL."""
    a, b = _words(name), _words(fda_name)
    if not a or not b or a[0] != b[0]:
        return False
    return len(a) == 1 or (len(b) > 1 and a[1][:5] == b[1][:5])


def fetch_actions(http: Http, ticker: str, names: list[str], since: date) -> list[FdaAction]:
    """Approvals since `since` where the sponsor (drugs) or applicant (devices) is one of `names`."""
    out: list[FdaAction] = []
    window = f"[{since.isoformat()} TO {date.today().isoformat()}]"
    for name in names:
        words = _words(name)
        if not words:
            continue
        # sponsor_name is an exact-match field ('sponsor_name:ALNYLAM' finds nothing), so use a trailing wildcard
        r = http.get(DRUGSFDA, params=_params(f"sponsor_name:{words[0]}*", limit=1000), allow_404=True)
        if r is not None:
            data = r.json()
            data["results"] = [a for a in data.get("results", []) if same_company(name, a.get("sponsor_name", ""))]
            out += parse_drugsfda(data, ticker, since)
        r = http.get(PMA, params=_params(f"applicant:{words[0]} AND decision_date:{window}", sort="decision_date:desc",
                                         limit=1000), allow_404=True)
        if r is not None:
            data = r.json()
            data["results"] = [x for x in data.get("results", []) if same_company(name, x.get("applicant", ""))]
            out += parse_pma(data, ticker, since)
    uniq = {a.key: a for a in out}
    return sorted(uniq.values(), key=lambda a: a.date, reverse=True)
