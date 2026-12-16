"""Groups catalysts by type (FDA decisions, Phase 3 readouts, Phase 2 readouts, ...) and renders catalysts_by_type.md.

Works from calendar.json alone, so existing results can be regrouped without fetching anything or calling the model.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

# (key, heading) in display order
GROUPS = [
    ("fda_decision", "FDA decisions (PDUFA dates)"),
    ("other_decision", "Other regulatory decisions (device clearances, EU, Japan and other regulators)"),
    ("submission", "Regulatory submissions (NDA, BLA, MAA, PMA, 510(k))"),
    ("ph3", "Phase 3 and pivotal readouts"),
    ("ph2", "Phase 2 readouts"),
    ("ph1", "Phase 1 and Phase 1/2 readouts"),
    ("readout_other", "Other data readouts (phase not stated)"),
    ("enrollment", "Enrollment milestones"),
    ("trial_start", "Trial starts"),
    ("launch", "Launches"),
    ("other", "Other milestones"),
]
HEADINGS = dict(GROUPS)

REGISTRY_GROUPS = [
    ("Ph3", "Phase 3 (incl. Phase 2/3)"),
    ("Ph2", "Phase 2 (incl. Phase 1/2)"),
    ("Ph1", "Phase 1"),
    ("NA", "Device and other studies with no drug phase"),
    ("Ph4", "Phase 4"),
]

_PHASE = re.compile(r"\b(?:phase|ph)\s*-?\s*(1b?/2[ab]?|2[ab]?/3|3|iii|2[ab]?|ii|1[ab]?|i)\b", re.I)
_PIVOTAL = re.compile(r"\bpivotal\b|\bregistrational\b", re.I)
_READOUT = re.compile(r"\b(data|results?|readout|read-out|topline|top-line|interim|analys[ie]s|proof-of-concept|"
                      r"present\w*|updates?|study completion|complete the|completion of)\b", re.I)
_START = re.compile(r"\b(initiat\w*|start\w*|begin\w*|commenc\w*|first patient|first participant|dosing of the first|dose the first)\b", re.I)
_LAUNCH = re.compile(r"\b(launch\w*|commerciali[sz]\w*|available to (?:US )?patients)\b", re.I)
_DECISION = re.compile(r"\b(approv\w*|clearance|cleared|decision|CHMP|opinion|authori[sz]ation granted)\b", re.I)
_SUBMIT = re.compile(r"\b(submi\w*|fil(?:e|ed|ing)\b|NDA|BLA|MAA|sNDA|sBLA|PMA|510\(k\))", re.I)
_ENROLL = re.compile(r"\benrol\w*", re.I)


def phase_of(text: str, registry_phase: str | None = None) -> str | None:
    """'Ph3', 'Ph2' or 'Ph1' from the linked trial's registry phase if known, else from the text."""
    if registry_phase:
        if "Ph3" in registry_phase:
            return "Ph3"
        if "Ph2" in registry_phase:
            return "Ph2" if "Ph1" not in registry_phase else "Ph1"
        if "Ph1" in registry_phase:
            return "Ph1"
    m = _PHASE.search(text)
    if m:
        p = m.group(1).lower()
        if "3" in p or p == "iii":
            return "Ph3"
        return "Ph1" if p.startswith("1") or p == "i" else "Ph2"
    if _PIVOTAL.search(text):
        return "Ph3"
    return None


def classify(c: dict, registry_phase: dict[str, str] | None = None) -> str:
    """Group key for one company-guided catalyst from calendar.json."""
    kind = (c.get("kind") or "OTHER").upper()
    quote = (c.get("quote") or {}).get("text") or ""
    title = c.get("title") or ""
    text = f"{title} {quote}"
    if kind == "PDUFA":
        return "fda_decision"
    if kind == "DEVICE_DECISION":
        return "other_decision"
    if kind == "REGULATORY_SUBMISSION":
        return "submission"
    if kind == "ENROLLMENT_COMPLETE":
        return "enrollment"
    phase = phase_of(text, (registry_phase or {}).get(c.get("nct_id") or ""))
    if kind != "TOPLINE" and _ENROLL.search(title):
        return "enrollment"
    if kind == "TOPLINE" or _READOUT.search(title):
        return {"Ph3": "ph3", "Ph2": "ph2", "Ph1": "ph1"}.get(phase or "", "readout_other")
    # The model files everything else under OTHER; sort it by what the title says.
    if _START.search(title):
        return "trial_start"
    if _LAUNCH.search(title):
        return "launch"
    if _DECISION.search(title):
        return "other_decision"
    if _SUBMIT.search(title):
        return "submission"
    if _ENROLL.search(title):
        return "enrollment"
    return "other"


def group(cal: dict) -> dict[str, list[dict]]:
    phases = {r["nct_id"]: r.get("phase") or "" for r in cal.get("registry_implied", [])}
    out: dict[str, list[dict]] = defaultdict(list)
    for c in cal.get("company_guided", []):
        out[classify(c, phases)].append(c)
    for items in out.values():
        items.sort(key=lambda c: (c["window_end"], c["window_start"], c["ticker"]))
    return out


def _registry_group(phase: str) -> str:
    if "Ph3" in phase:
        return "Ph3"
    if "Ph2" in phase:
        return "Ph2"
    if "Ph1" in phase:
        return "Ph1"
    if "Ph4" in phase:
        return "Ph4"
    return "NA"


def _cell(s: str | None, limit: int = 200) -> str:
    s = (s or "").replace("|", "\\|").replace("\n", " ").strip()
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def render(cal: dict) -> str:
    groups = group(cal)
    guided_n = sum(len(v) for v in groups.values())
    reg = defaultdict(list)
    for r in cal.get("registry_implied", []):
        reg[_registry_group(r.get("phase") or "")].append(r)
    lines = [
        "# Catalysts by type", "",
        f"As of {cal.get('as_of')}. {guided_n} company-guided catalysts and {len(cal.get('registry_implied', []))} "
        "registry-implied readouts in the next 24 months, grouped by type.", "",
        "Company-guided dates carry the exact sentence from the press release. \"Due by\" is the latest date the "
        "guidance allows, so \"2H 2026\" is due by 2026-12. Registry dates are primary completion plus a fixed lag: "
        "an estimate, not guidance.", "",
        "## Contents", "",
    ]
    for key, heading in GROUPS:
        if groups.get(key):
            lines.append(f"- {heading}: {len(groups[key])}")
    lines.append(f"- Registry-implied readouts: {sum(len(v) for v in reg.values())}")
    lines.append("")

    for key, heading in GROUPS:
        items = groups.get(key)
        if not items:
            continue
        lines += [f"## {heading}", "", "| Due by | Ticker | Catalyst | Guidance | Quote | Source |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for c in items:
            q = (c.get("quote") or {}).get("text") or ""
            lines.append(f"| {c['window_end'][:7]} | {c['ticker']} | {_cell(c.get('title'), 110)} | "
                         f"{_cell(c.get('date_text'), 30)} | \"{_cell(q, 200)}\" | [{c.get('as_of')}]({c.get('source_url')}) |")
        lines.append("")

    lines += ["## Registry-implied readouts", "",
              "From ClinicalTrials.gov primary completion dates plus the configured lag. Where the company has also "
              "guided, its wording is shown.", ""]
    for key, heading in REGISTRY_GROUPS:
        items = sorted(reg.get(key, []), key=lambda r: (r["expected_topline"], r["ticker"]))
        if not items:
            continue
        lines += [f"### {heading} ({len(items)})", "",
                  "| Expected topline | Ticker | Trial | Status | Rating | Company guidance |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for r in items:
            lines.append(f"| {r['expected_topline'][:7]} | {r['ticker']} | [{r['nct_id']}]({r['url']}) {_cell(r.get('title'), 80)} | "
                         f"{(r.get('status') or '').replace('_', ' ').lower()} | {r.get('rating')} | "
                         f"{_cell(r.get('company_guidance'), 50)} |")
        lines.append("")

    fda = cal.get("fda_actions", [])
    if fda:
        lines += ["## Recent FDA actions", "", "| Date | Ticker | Product | Action |", "| --- | --- | --- | --- |"]
        for a in fda:
            lines.append(f"| {a.get('date')} | {a.get('ticker')} | [{_cell(a.get('product'), 60)} ({a.get('application')})]"
                         f"({a.get('url')}) | {_cell(a.get('action'), 80)} |")
        lines.append("")
    return "\n".join(lines) + "\n"


def write_from_json(calendar_json: Path, out: Path) -> dict[str, int]:
    cal = json.loads(Path(calendar_json).read_text())
    out.write_text(render(cal))
    return {k: len(v) for k, v in group(cal).items()}
