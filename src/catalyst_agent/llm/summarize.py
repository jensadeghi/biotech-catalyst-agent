"""Three-bullet trial summaries, rewritten only when the trial fields they rest on change."""

from __future__ import annotations

import hashlib
import json

from ..models import Trial, TrialSummary
from .prompts import SUMMARY_SCHEMA, SUMMARY_SYSTEM
from .runner import LlmRequest

_FIELDS = ("title", "lead_sponsor", "phases", "status", "start_date", "primary_completion_date", "enrollment",
           "enrollment_type", "primary_endpoints", "conditions", "interventions", "arm_count")


def record_for_prompt(t: Trial) -> dict:
    d = t.model_dump(include=set(_FIELDS))
    d["nct_id"] = t.nct_id
    return d


def fingerprint(t: Trial) -> str:
    return hashlib.sha1(json.dumps(record_for_prompt(t), sort_keys=True, default=str).encode()).hexdigest()[:16]


def needs_summary(t: Trial, existing: TrialSummary | None, model: str) -> bool:
    return existing is None or existing.fingerprint != fingerprint(t) or existing.model != model


def build_request(model: str, t: Trial) -> LlmRequest:
    return LlmRequest(custom_id=f"s-{t.nct_id}", model=model, system=SUMMARY_SYSTEM,
                      user="Registry record:\n" + json.dumps(record_for_prompt(t), indent=1, default=str),
                      schema=SUMMARY_SCHEMA, max_tokens=1500)


def to_summary(data: dict, t: Trial, model: str) -> TrialSummary:
    return TrialSummary(design=data["design"].strip(), primary_endpoint=data["primary_endpoint"].strip(),
                        what_to_watch=data["what_to_watch"].strip(), fingerprint=fingerprint(t), model=model)
