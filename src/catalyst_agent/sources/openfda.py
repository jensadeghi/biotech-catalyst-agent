"""openFDA: drug approvals and supplements (drugsfda) and device PMA decisions."""

from __future__ import annotations

import os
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
    """Panel-track supplements (new indications, major design changes) and indication changes. 30-day notices,
    real-time and manufacturing supplements are routine and are left out."""
    kind = (r.get("supplement_type") or "").lower()
    reason = (r.get("supplement_reason") or "").lower()
    return "panel track" in kind or "indication" in reason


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


def fetch_actions(http: Http, ticker: str, names: list[str], since: date) -> list[FdaAction]:
    """Approvals since `since` where the sponsor (drugs) or applicant (devices) matches one of `names`."""
    out: list[FdaAction] = []
    for name in names:
        r = http.get(DRUGSFDA, params=_params(f"sponsor_name:{_q(name)}"), allow_404=True)
        if r is not None:
            out += parse_drugsfda(r.json(), ticker, since)
        r = http.get(PMA, params=_params(f"applicant:{_q(name)} AND decision_date:[{since.isoformat()} TO {date.today().isoformat()}]",
                                         sort="decision_date:desc", limit=1000), allow_404=True)
        if r is not None:
            out += parse_pma(r.json(), ticker, since)
    uniq = {a.key: a for a in out}
    return sorted(uniq.values(), key=lambda a: a.date, reverse=True)
