"""Writes calendar.md, calendar.json, changes.md and run_report.md from a snapshot."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from .dates import add_months
from .models import Change, ChangeKind, RatingLabel, Snapshot

HORIZON_MONTHS = 24


def _cell(s: str | None, limit: int = 220) -> str:
    s = (s or "").replace("|", "\\|").replace("\n", " ").strip()
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def _phase(phases: list[str]) -> str:
    return "/".join(p.replace("PHASE", "Ph").replace("EARLY_Ph1", "Early Ph1") for p in phases) or "n/a"


def calendar_entries(snap: Snapshot) -> dict:
    """Upcoming catalysts within the horizon: company-guided (quoted) and registry-implied (primary completion + lag)."""
    today, end = snap.as_of, add_months(snap.as_of, HORIZON_MONTHS)
    guided = sorted((c for c in snap.catalysts if c.window_end >= today and c.window_start <= end),
                    key=lambda c: (c.window_end, c.window_start, c.ticker))
    registry = []
    for nct, s in snap.trials.items():
        if s.registry_readout and today <= s.registry_readout <= end:
            registry.append({
                "expected_topline": s.registry_readout.isoformat(), "ticker": (s.trial.tickers or ["?"])[0],
                "nct_id": nct, "title": s.trial.title, "phase": _phase(s.trial.phases), "status": s.trial.status,
                "primary_completion": s.trial.primary_completion_date, "enrollment": s.trial.enrollment,
                "rating": s.rating.label.value, "rating_reasons": s.rating.reasons,
                "company_guidance": s.company_readout.date_text if s.company_readout else None,
                "guidance_vs_registry_months": s.readout_disagreement_months, "url": s.trial.url,
            })
    registry.sort(key=lambda r: (r["expected_topline"], r["ticker"]))
    return {"guided": guided, "registry": registry}


def write_calendar_json(snap: Snapshot, path: Path) -> None:
    e = calendar_entries(snap)
    out = {
        "as_of": snap.as_of.isoformat(),
        "company_guided": [json.loads(c.model_dump_json()) for c in e["guided"]],
        "registry_implied": e["registry"],
        "fda_actions": [json.loads(a.model_dump_json()) for a in snap.fda_actions],
        "ratings": dict(Counter(s.rating.label.value for s in snap.trials.values())),
    }
    path.write_text(json.dumps(out, indent=1))


def write_calendar_md(snap: Snapshot, path: Path) -> None:
    e = calendar_entries(snap)
    ratings = Counter(s.rating.label.value for s in snap.trials.values())
    lines = [
        "# Catalyst calendar", "",
        f"As of {snap.as_of.isoformat()} · {len(snap.companies)} companies · {len(snap.trials)} tracked trials · "
        + " · ".join(f"{k}: {ratings.get(k, 0)}" for k in [r.value for r in RatingLabel]), "",
        "Company-guided dates carry the exact sentence from the press release. Registry dates are primary completion "
        "from ClinicalTrials.gov plus the configured lag, so they are an estimate, not guidance.", "",
        f"## Company-guided catalysts, next {HORIZON_MONTHS} months", "",
        "Grouped by the latest date the guidance allows, so \"2H 2026\" and \"by year-end\" both sit under December 2026.", "",
    ]
    if not e["guided"]:
        lines += ["_None found in press releases read so far._", ""]
    by_month = defaultdict(list)
    for c in e["guided"]:
        by_month[c.window_end.strftime("%Y-%m")].append(c)
    for month in sorted(by_month):
        lines += [f"### Due by {date.fromisoformat(month + '-01').strftime('%B %Y')}", "",
                  "| When | Ticker | Catalyst | Quote | Source |", "| --- | --- | --- | --- | --- |"]
        for c in by_month[month]:
            q = c.quote.text if c.quote else ""
            lines.append(f"| {_cell(c.date_text, 40)} | {c.ticker} | {_cell(c.title, 90)} | \"{_cell(q)}\" | [{c.as_of}]({c.source_url}) |")
        lines.append("")
    attention = [s for s in snap.trials.values() if s.rating.label in (RatingLabel.OVERDUE, RatingLabel.AT_RISK)]
    attention.sort(key=lambda s: (s.rating.label != RatingLabel.OVERDUE, (s.trial.tickers or ["?"])[0]))
    lines += ["## Trials needing attention", "", f"{len(attention)} trials are Overdue or At risk.", "",
              "| Ticker | Trial | Phase | Rating | Why |", "| --- | --- | --- | --- | --- |"]
    for s in attention:
        lines.append(f"| {(s.trial.tickers or ['?'])[0]} | [{s.trial.nct_id}]({s.trial.url}) {_cell(s.trial.title, 80)} | "
                     f"{_phase(s.trial.phases)} | {s.rating.label.value} | {_cell('; '.join(s.rating.reasons), 260)} |")
    lines += ["", f"## Registry-implied readouts, next {HORIZON_MONTHS} months", "",
              "| Expected topline | Ticker | Trial | Phase | Status | Rating | Company guidance |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in e["registry"]:
        g = r["company_guidance"] or ""
        if g and r["guidance_vs_registry_months"] is not None and abs(r["guidance_vs_registry_months"]) >= 3:
            g += f" ({r['guidance_vs_registry_months']:+d} mo vs registry)"
        lines.append(f"| {r['expected_topline'][:7]} | {r['ticker']} | [{r['nct_id']}]({r['url']}) {_cell(r['title'], 70)} | "
                     f"{r['phase']} | {r['status'].replace('_', ' ').lower()} | {r['rating']} | {_cell(g, 60)} |")
    path.write_text("\n".join(lines) + "\n")


GROUPS = [
    ("Slips, withdrawals and moved guidance", {ChangeKind.WITHDRAWN, ChangeKind.DATE_SLIP, ChangeKind.CATALYST_MOVED}),
    ("Status, rating and FDA changes", {ChangeKind.STATUS, ChangeKind.RATING, ChangeKind.FDA_ACTION}),
    ("Documentation changes", {ChangeKind.ENDPOINT, ChangeKind.ENROLLMENT_TARGET, ChangeKind.ARMS}),
    ("New catalysts, pull-ins and publications", {ChangeKind.NEW_CATALYST, ChangeKind.DATE_PULL_IN, ChangeKind.RESULTS_PUBLISHED}),
    ("New and dropped trials", {ChangeKind.NEW_TRIAL, ChangeKind.DROPPED}),
]


def write_changes_md(changes: list[Change], snap: Snapshot, previous_as_of: date | None, path: Path) -> None:
    lines = ["# Changes since the last run", ""]
    if previous_as_of is None:
        lines += [f"First run ({snap.as_of}). Every trial and catalyst is new, so changes start with the next run.", ""]
    else:
        lines += [f"{previous_as_of} -> {snap.as_of} · {len(changes)} changes", ""]
    for title, kinds in GROUPS:
        rows = [c for c in changes if c.kind in kinds]
        if not rows:
            continue
        lines += [f"## {title} ({len(rows)})", "", "| Ticker | What changed | Link |", "| --- | --- | --- |"]
        for c in rows:
            link = f"[{c.nct_id or 'source'}]({c.url})" if c.url else ""
            lines.append(f"| {c.ticker} | {_cell(c.detail, 300)} | {link} |")
        lines.append("")
    path.write_text("\n".join(lines) + "\n")


def write_run_report(snap: Snapshot, stats: dict, path: Path) -> None:
    lines = ["# Run report", "", f"Run at {snap.generated_at.isoformat(timespec='minutes')} for as-of date {snap.as_of}.", ""]
    lines += ["## Counts", ""]
    for k, v in stats.items():
        lines.append(f"- {k}: {v}")
    needs = [n for n in snap.run_notes if "not in SEC" in n or "unverified" in n or "no sponsor" in n or "no reviewed" in n]
    other = [n for n in snap.run_notes if n not in needs]
    lines += ["", f"## Needs review ({len(needs)})", ""] + [f"- {n}" for n in needs]
    lines += ["", f"## Notes ({len(other)})", ""] + [f"- {n}" for n in other]
    path.write_text("\n".join(lines) + "\n")
