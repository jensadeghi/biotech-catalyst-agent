"""Field-by-field diff between two snapshots."""

from __future__ import annotations

from datetime import date

from .dates import months_between, parse_registry_date
from .models import Change, ChangeKind, Snapshot, TrialState


def _fmt_endpoints(s: TrialState) -> list[str]:
    return [f"{e.measure} [{e.time_frame or ''}]" for e in s.trial.primary_endpoints]


def diff_trial(old: TrialState, new: TrialState, today: date) -> list[Change]:
    o, n = old.trial, new.trial
    ticker = (n.tickers or o.tickers or ["?"])[0]
    out: list[Change] = []

    def add(kind, field, ov, nv, detail):
        out.append(Change(kind=kind, ticker=ticker, nct_id=n.nct_id, field=field, old=None if ov is None else str(ov),
                          new=None if nv is None else str(nv), detail=detail, url=n.url, detected=today))

    if o.primary_completion_date != n.primary_completion_date:
        od, nd = parse_registry_date(o.primary_completion_date), parse_registry_date(n.primary_completion_date)
        if od and nd:
            m = round(months_between(od, nd))
            kind = ChangeKind.DATE_SLIP if nd > od else ChangeKind.DATE_PULL_IN
            add(kind, "primary_completion_date", o.primary_completion_date, n.primary_completion_date,
                f"Primary completion moved {o.primary_completion_date} -> {n.primary_completion_date} ({m:+d} months)")
        else:
            add(ChangeKind.DATE_SLIP, "primary_completion_date", o.primary_completion_date, n.primary_completion_date,
                f"Primary completion changed {o.primary_completion_date} -> {n.primary_completion_date}")
    if o.status != n.status:
        kind = ChangeKind.WITHDRAWN if n.status == "WITHDRAWN" else ChangeKind.STATUS
        add(kind, "status", o.status, n.status, f"Status {o.status.replace('_', ' ').lower()} -> {n.status.replace('_', ' ').lower()}")
    if o.enrollment != n.enrollment and not (o.enrollment_type == "ESTIMATED" and n.enrollment_type == "ACTUAL"):
        add(ChangeKind.ENROLLMENT_TARGET, "enrollment", o.enrollment, n.enrollment,
            f"Planned enrollment {o.enrollment} -> {n.enrollment}")
    elif o.enrollment_type == "ESTIMATED" and n.enrollment_type == "ACTUAL":
        add(ChangeKind.STATUS, "enrollment", f"{o.enrollment} (planned)", f"{n.enrollment} (actual)",
            f"Enrollment closed at {n.enrollment} patients (planned {o.enrollment})")
    if _fmt_endpoints(old) != _fmt_endpoints(new):
        add(ChangeKind.ENDPOINT, "primary_endpoints", "; ".join(_fmt_endpoints(old)), "; ".join(_fmt_endpoints(new)),
            "Primary endpoint wording or time frame edited")
    if o.arm_count != n.arm_count:
        add(ChangeKind.ARMS, "arm_count", o.arm_count, n.arm_count, f"Arms {o.arm_count} -> {n.arm_count}")
    if old.rating.label != new.rating.label:
        add(ChangeKind.RATING, "rating", old.rating.label.value, new.rating.label.value,
            f"Rating {old.rating.label.value} -> {new.rating.label.value}: {'; '.join(new.rating.reasons)}")
    new_pubs = set(new.publications) - set(old.publications)
    if new_pubs:
        add(ChangeKind.RESULTS_PUBLISHED, "publications", None, ", ".join(sorted(new_pubs)),
            "New PubMed record(s) citing this trial: " + ", ".join(f"PMID {p}" for p in sorted(new_pubs)))
    return out


def diff_snapshots(old: Snapshot | None, new: Snapshot) -> list[Change]:
    today = new.as_of
    if old is None:
        return []
    out: list[Change] = []
    covered = {c.ticker for c in new.companies}
    for nct, ns in new.trials.items():
        os_ = old.trials.get(nct)
        if os_ is None:
            t = ns.trial
            out.append(Change(kind=ChangeKind.NEW_TRIAL, ticker=(t.tickers or ["?"])[0], nct_id=nct, detail=
                              f"New trial: {t.title} ({'/'.join(t.phases) or 'phase n/a'}, {t.status.replace('_', ' ').lower()})",
                              url=t.url, detected=today))
        else:
            out += diff_trial(os_, ns, today)
    for nct, os_ in old.trials.items():
        if nct not in new.trials and (os_.trial.tickers or ["?"])[0] in covered:
            out.append(Change(kind=ChangeKind.DROPPED, ticker=(os_.trial.tickers or ["?"])[0], nct_id=nct,
                              detail=f"No longer in scope: {os_.trial.title} (completed, out of the tier's window, or sponsor changed)",
                              url=os_.trial.url, detected=today))
    old_cats = {c.key: c for c in old.catalysts}
    for c in new.catalysts:
        if c.source != "press_release":
            continue
        prev = old_cats.get(c.key)
        if prev is None:
            out.append(Change(kind=ChangeKind.NEW_CATALYST, ticker=c.ticker, nct_id=c.nct_id, new=c.date_text,
                              detail=f"{c.title}: {c.date_text}", url=c.source_url, detected=today))
        elif (prev.window_start, prev.window_end) != (c.window_start, c.window_end):
            kind = ChangeKind.CATALYST_MOVED
            out.append(Change(kind=kind, ticker=c.ticker, nct_id=c.nct_id, field="window", old=prev.date_text, new=c.date_text,
                              detail=f"{c.title}: guidance moved from {prev.date_text} to {c.date_text}", url=c.source_url, detected=today))
    old_fda = {a.key for a in old.fda_actions}
    for a in new.fda_actions:
        if a.key not in old_fda:
            out.append(Change(kind=ChangeKind.FDA_ACTION, ticker=a.ticker, new=a.action,
                              detail=f"{a.product}: {a.action} on {a.date} ({a.application})", url=a.url, detected=today))
    return sorted(out, key=lambda c: (c.severity, c.ticker, c.nct_id or ""))
