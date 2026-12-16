"""ClinicalTrials.gov API v2: fetch studies by lead sponsor and parse them into Trial records."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from datetime import date

from ..dates import add_months, parse_registry_date
from ..models import Company, Endpoint, Tier, Trial
from ..net import Http

BASE = "https://clinicaltrials.gov/api/v2/studies"


def parse_study(study: dict) -> Trial:
    """Turn one raw API v2 study object into a Trial."""
    ps = study.get("protocolSection", {})
    ident = ps.get("identificationModule", {})
    status = ps.get("statusModule", {})
    sponsor = ps.get("sponsorCollaboratorsModule", {})
    design = ps.get("designModule", {})
    outcomes = ps.get("outcomesModule", {})
    arms = ps.get("armsInterventionsModule", {})
    enroll = design.get("enrollmentInfo", {}) or {}
    pcd = status.get("primaryCompletionDateStruct", {}) or {}
    return Trial(
        nct_id=ident.get("nctId", ""),
        title=ident.get("briefTitle") or ident.get("officialTitle") or "",
        lead_sponsor=(sponsor.get("leadSponsor") or {}).get("name", ""),
        study_type=design.get("studyType"),
        phases=list(design.get("phases") or []),
        status=status.get("overallStatus", "UNKNOWN"),
        start_date=(status.get("startDateStruct") or {}).get("date"),
        primary_completion_date=pcd.get("date"),
        primary_completion_type=pcd.get("type"),
        completion_date=(status.get("completionDateStruct") or {}).get("date"),
        enrollment=enroll.get("count"),
        enrollment_type=enroll.get("type"),
        primary_endpoints=[
            Endpoint(measure=o.get("measure", ""), time_frame=o.get("timeFrame"), description=o.get("description"))
            for o in outcomes.get("primaryOutcomes") or []
        ],
        conditions=list((ps.get("conditionsModule") or {}).get("conditions") or []),
        interventions=[i.get("name", "") for i in arms.get("interventions") or []],
        arm_count=len(arms.get("armGroups") or []),
        has_results=bool(study.get("hasResults")),
        last_update=(status.get("lastUpdatePostDateStruct") or {}).get("date"),
    )


def iter_studies(http: Http, sponsor_query: str, page_size: int = 1000) -> Iterator[dict]:
    """All studies whose sponsor matches `sponsor_query` (fuzzy match; filter on lead sponsor afterwards)."""
    params = {"query.spons": sponsor_query, "pageSize": page_size, "countTotal": "false"}
    while True:
        data = http.get(BASE, params=params).json()
        yield from data.get("studies", [])
        token = data.get("nextPageToken")
        if not token:
            return
        params = {**params, "pageToken": token}


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def sponsor_matches(lead_sponsor: str, accepted: Iterable[str]) -> bool:
    lead = _norm(lead_sponsor)
    return any(lead == _norm(a) for a in accepted)


def in_scope(trial: Trial, tier: Tier, cfg: dict, today: date) -> bool:
    """Tier rules from config.yaml: large caps keep late-stage near-term trials; SMID keeps all active ones."""
    tcfg = cfg["trials"]
    active = trial.status in tcfg["active_statuses"]
    if tier == Tier.LARGE:
        if not active:
            return False
        lc = tcfg["large_cap"]
        late = any(p in trial.phases for p in lc["phases"])
        pivotal_device = (trial.phases in ([], ["NA"]) and trial.study_type == "INTERVENTIONAL"
                          and (trial.enrollment or 0) >= lc["pivotal_device_min_enrollment"])
        if not (late or pivotal_device):
            return False
        pcd = parse_registry_date(trial.primary_completion_date)
        return pcd is None or pcd <= add_months(today, lc["primary_completion_within_months"])
    if tcfg["smid"]["interventional_only"] and trial.study_type != "INTERVENTIONAL":
        return False
    if active:
        return True
    if trial.status == "COMPLETED":
        done = parse_registry_date(trial.primary_completion_date) or parse_registry_date(trial.completion_date)
        return done is not None and done >= add_months(today, -tcfg["recent_completed_months"])
    if trial.status in ("SUSPENDED", "TERMINATED", "WITHDRAWN"):   # recent ones only, so the diff can report them
        updated = parse_registry_date(trial.last_update)
        return updated is not None and updated >= add_months(today, -tcfg["recent_completed_months"])
    return False


def fetch_company_trials(http: Http, company: Company, accepted_sponsors: list[str], cfg: dict,
                         today: date) -> tuple[list[Trial], list[str]]:
    """Trials led by any accepted sponsor name, filtered to the company's tier scope.

    Returns (trials, notes). When no reviewed sponsor list exists yet, the company's own name and aliases are used
    as exact matches, which is conservative: it can miss a subsidiary but never pulls in an unrelated sponsor.
    """
    names = accepted_sponsors or [n for n in [company.name, *company.sponsor_aliases] if n]
    notes = []
    if not names:
        return [], [f"{company.ticker}: no sponsor name to search ClinicalTrials.gov"]
    if not accepted_sponsors:
        notes.append(f"{company.ticker}: no reviewed sponsors.yaml entry; matched on {names}")
    seen: dict[str, Trial] = {}
    for q in names:
        for raw in iter_studies(http, q, cfg["ctgov"]["page_size"]):
            t = parse_study(raw)
            if not sponsor_matches(t.lead_sponsor, names) or t.nct_id in seen:
                continue
            if in_scope(t, company.tier, cfg, today):
                t.tickers = [company.ticker]
                seen[t.nct_id] = t
    return list(seen.values()), notes


def candidate_sponsors(http: Http, query: str, page_size: int = 1000) -> dict[str, int]:
    """Lead-sponsor names returned for a query, with study counts (used by `bootstrap`)."""
    counts: dict[str, int] = {}
    for raw in iter_studies(http, query, page_size):
        name = (((raw.get("protocolSection") or {}).get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name")
        if name:
            counts[name] = counts.get(name, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))
