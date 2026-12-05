"""Baselines, expected readouts and the On track / At risk / Overdue / Unknown rating."""

from __future__ import annotations

from datetime import date

from .dates import add_months, follow_up_months, months_between, parse_registry_date
from .models import Baseline, Catalyst, CatalystKind, EnrollmentUpdate, Rating, RatingLabel, Trial, TrialState

RECRUITING_STATES = {"RECRUITING", "NOT_YET_RECRUITING", "ENROLLING_BY_INVITATION"}
CLOSED_ENROLLMENT = {"ACTIVE_NOT_RECRUITING", "COMPLETED"}


def baseline_for(trial: Trial, previous: TrialState | None, today: date) -> Baseline:
    """The first registry values we saw for a trial; slips are measured against these."""
    if previous is not None:
        return previous.baseline
    return Baseline(first_seen=today, primary_completion_date=trial.primary_completion_date, enrollment=trial.enrollment)


def registry_readout(trial: Trial, lag_months: int) -> date | None:
    pcd = parse_registry_date(trial.primary_completion_date)
    return add_months(pcd, lag_months) if pcd else None


def _mentions(trial: Trial, name: str | None) -> bool:
    if not name or len(name) < 3:
        return False
    n = name.lower()
    hay = " ".join([trial.title, *trial.interventions]).lower()
    return n in hay


def match_company_readout(trial: Trial, catalysts: list[Catalyst]) -> Catalyst | None:
    """Most recent company-guided topline for this trial: by NCT ID, else by drug or trial name in the record."""
    hits = [c for c in catalysts
            if c.kind == CatalystKind.TOPLINE and c.source == "press_release" and trial.tickers and c.ticker in trial.tickers
            and (c.nct_id == trial.nct_id or (c.nct_id is None and _mentions(trial, c.drug)))]
    return max(hits, key=lambda c: c.as_of) if hits else None


def match_enrollment(trial: Trial, updates: list[EnrollmentUpdate]) -> EnrollmentUpdate | None:
    hits = [u for u in updates if trial.tickers and u.ticker in trial.tickers
            and (u.nct_id == trial.nct_id or (u.nct_id is None and _mentions(trial, u.trial_name)))]
    return max(hits, key=lambda u: u.as_of) if hits else None


def rate(trial: Trial, baseline: Baseline, today: date, cfg: dict, enrollment: EnrollmentUpdate | None = None) -> Rating:
    """Rules, in order of precedence (see the plan): Overdue, At risk (timing, slips, cuts, pace), On track, Unknown."""
    tcfg = cfg["trials"]
    pcd = parse_registry_date(trial.primary_completion_date)
    status = trial.status
    reasons: list[str] = []

    if status in ("SUSPENDED", "TERMINATED", "WITHDRAWN"):
        return Rating(label=RatingLabel.AT_RISK, reasons=[f"Registry status is {status.replace('_', ' ').lower()}"])

    # 1. Overdue
    if pcd and pcd < today and status in RECRUITING_STATES:
        return Rating(label=RatingLabel.OVERDUE, reasons=[
            f"Primary completion {trial.primary_completion_date} has passed but the status is still {status.replace('_', ' ').lower()}"])

    follow = max((f for f in (follow_up_months(e.time_frame) for e in trial.primary_endpoints) if f), default=None)

    # 2. Still enrolling with less time left than the endpoint's follow-up
    if pcd and status in RECRUITING_STATES and follow is not None:
        left = months_between(today, pcd)
        if left < follow:
            reasons.append(f"Still enrolling with {max(left, 0):.0f} months to primary completion, but the primary endpoint needs {follow:.0f} months of follow-up")

    # 3. Slips and cuts versus baseline
    base_pcd = parse_registry_date(baseline.primary_completion_date)
    if pcd and base_pcd and pcd > base_pcd:
        reasons.append(f"Primary completion moved from {baseline.primary_completion_date} to {trial.primary_completion_date} since first tracked")
    if baseline.enrollment and trial.enrollment and trial.enrollment < baseline.enrollment and trial.enrollment_type != "ACTUAL":
        reasons.append(f"Planned enrollment cut from {baseline.enrollment} to {trial.enrollment}")

    # 4. Company-reported pace
    if enrollment and not enrollment.complete and enrollment.enrolled and pcd and status in RECRUITING_STATES:
        target = enrollment.target or trial.enrollment
        start = parse_registry_date(trial.start_date, end_of_month=False)
        if target and start and target > enrollment.enrolled:
            elapsed = months_between(start, enrollment.as_of)
            enroll_by = add_months(pcd, -int(round(follow or 0)))
            available = months_between(enrollment.as_of, enroll_by)
            if elapsed > 0:
                observed = enrollment.enrolled / elapsed
                if available <= 0:
                    reasons.append(f"Company reported {enrollment.enrolled} of {target} enrolled on {enrollment.as_of}, with no time left to finish enrollment before primary completion")
                else:
                    required = (target - enrollment.enrolled) / available
                    if required > observed * float(tcfg["pace_margin"]):
                        reasons.append(f"Needs {required:.1f} patients/month to finish on time; pace so far is {observed:.1f} ({enrollment.enrolled} of {target} as of {enrollment.as_of})")

    if reasons:
        return Rating(label=RatingLabel.AT_RISK, reasons=reasons)

    # 5. On track
    if status in CLOSED_ENROLLMENT or (enrollment and enrollment.complete):
        return Rating(label=RatingLabel.ON_TRACK, reasons=["Enrollment closed and primary completion has not slipped"])
    if enrollment and enrollment.enrolled:
        return Rating(label=RatingLabel.ON_TRACK, reasons=["Company-reported enrollment pace is enough to finish on time"])
    if pcd and status in RECRUITING_STATES and follow is not None and months_between(today, pcd) >= follow:
        return Rating(label=RatingLabel.UNKNOWN, reasons=["Enrolling, no enrollment numbers reported yet; timing still feasible"])

    # 6. Unknown
    return Rating(label=RatingLabel.UNKNOWN, reasons=["Not enough data to judge"])


def build_state(trial: Trial, previous: TrialState | None, today: date, cfg: dict, catalysts: list[Catalyst],
                updates: list[EnrollmentUpdate]) -> TrialState:
    baseline = baseline_for(trial, previous, today)
    enrollment = match_enrollment(trial, updates)
    reg = registry_readout(trial, int(cfg["trials"]["readout_lag_months"]))
    comp = match_company_readout(trial, catalysts)
    disagree = None
    if reg and comp:
        mid = comp.window_start + (comp.window_end - comp.window_start) / 2
        disagree = round(months_between(reg, mid))
    return TrialState(
        trial=trial, baseline=baseline, rating=rate(trial, baseline, today, cfg, enrollment),
        registry_readout=reg, company_readout=comp, readout_disagreement_months=disagree,
        summary=previous.summary if previous else None,
        publications=previous.publications if previous else [],
    )
