import json
from datetime import date
from pathlib import Path

import pytest
import yaml

from catalyst_agent.models import Baseline, Endpoint, Rating, RatingLabel, Trial, TrialState

FIX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parents[1]


def fixture(name: str):
    p = FIX / name
    return json.loads(p.read_text()) if p.suffix == ".json" else p.read_text()


@pytest.fixture
def cfg():
    return yaml.safe_load((ROOT / "config.yaml").read_text())


def make_trial(**kw) -> Trial:
    base = dict(nct_id="NCT05000001", title="A Phase 3 Study of DRUG-1 in MDD", lead_sponsor="Acme Bio, Inc.",
                tickers=["ACME"], study_type="INTERVENTIONAL", phases=["PHASE3"], status="RECRUITING",
                start_date="2025-01", primary_completion_date="2027-06", enrollment=300, enrollment_type="ESTIMATED",
                primary_endpoints=[Endpoint(measure="Change in MADRS", time_frame="Baseline to Week 6")],
                interventions=["DRUG-1", "Placebo"], arm_count=2)
    base.update(kw)
    return Trial(**base)


def make_state(trial: Trial, label=RatingLabel.UNKNOWN, first_seen=date(2026, 1, 1), **kw) -> TrialState:
    return TrialState(trial=trial, baseline=Baseline(first_seen=first_seen, primary_completion_date=trial.primary_completion_date,
                                                     enrollment=trial.enrollment),
                      rating=Rating(label=label, reasons=[]), **kw)
