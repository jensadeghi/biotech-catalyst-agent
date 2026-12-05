from datetime import date

from catalyst_agent.models import (Baseline, Catalyst, CatalystKind, Endpoint, EnrollmentUpdate, Quote, RatingLabel)
from catalyst_agent.tracking import build_state, match_company_readout, rate, registry_readout
from conftest import make_trial

TODAY = date(2026, 12, 4)
Q = Quote(text="q", url="https://example.com")


def base(t, **kw):
    return Baseline(first_seen=date(2026, 1, 1), primary_completion_date=kw.get("pcd", t.primary_completion_date),
                    enrollment=kw.get("enrollment", t.enrollment))


def test_overdue_when_completion_passed_but_still_recruiting(cfg):
    t = make_trial(primary_completion_date="2026-10")
    r = rate(t, base(t), TODAY, cfg)
    assert r.label == RatingLabel.OVERDUE and "2026-10 has passed" in r.reasons[0]


def test_month_only_date_not_overdue_until_month_ends(cfg):
    t = make_trial(primary_completion_date="2026-12", primary_endpoints=[])
    assert rate(t, base(t), TODAY, cfg).label != RatingLabel.OVERDUE


def test_at_risk_when_follow_up_longer_than_time_left(cfg):
    t = make_trial(primary_completion_date="2027-03",
                   primary_endpoints=[Endpoint(measure="Annualized relapse rate", time_frame="52 weeks")])
    r = rate(t, base(t), TODAY, cfg)
    assert r.label == RatingLabel.AT_RISK and "52 weeks" not in r.reasons[0] and "follow-up" in r.reasons[0]


def test_at_risk_on_slip_and_cut(cfg):
    t = make_trial(primary_completion_date="2027-12", enrollment=200, status="ACTIVE_NOT_RECRUITING")
    r = rate(t, base(t, pcd="2027-06", enrollment=300), TODAY, cfg)
    assert r.label == RatingLabel.AT_RISK
    assert any("moved from 2027-06 to 2027-12" in x for x in r.reasons)
    assert any("cut from 300 to 200" in x for x in r.reasons)


def test_actual_enrollment_below_plan_is_not_a_cut(cfg):
    t = make_trial(enrollment=280, enrollment_type="ACTUAL", status="ACTIVE_NOT_RECRUITING")
    assert rate(t, base(t, enrollment=300), TODAY, cfg).label == RatingLabel.ON_TRACK


def test_pace_at_risk_and_on_track(cfg):
    # Started 2025-01; 60 of 300 by 2026-11 is ~3/month; needs 240 in ~6 months (pcd 2027-06 minus 6 weeks) -> At risk
    t = make_trial()
    slow = EnrollmentUpdate(ticker="ACME", nct_id=t.nct_id, enrolled=60, target=300, as_of=date(2026, 11, 10), quote=Q)
    r = rate(t, base(t), TODAY, cfg, slow)
    assert r.label == RatingLabel.AT_RISK and "patients/month" in r.reasons[0]
    fast = slow.model_copy(update={"enrolled": 270})
    assert rate(t, base(t), TODAY, cfg, fast).label == RatingLabel.ON_TRACK


def test_terminated_is_at_risk(cfg):
    t = make_trial(status="TERMINATED")
    assert rate(t, base(t), TODAY, cfg).label == RatingLabel.AT_RISK


def test_unknown_when_enrolling_without_numbers(cfg):
    t = make_trial(primary_completion_date="2028-06")
    assert rate(t, base(t), TODAY, cfg).label == RatingLabel.UNKNOWN


def test_registry_readout_and_company_match(cfg):
    t = make_trial()
    assert registry_readout(t, 3) == date(2027, 9, 30)
    guided = Catalyst(ticker="ACME", kind=CatalystKind.TOPLINE, title="Topline", drug="DRUG-1", date_text="first half of 2027",
                      window_start=date(2027, 1, 1), window_end=date(2027, 6, 30), source="press_release", quote=Q,
                      source_url="https://example.com", as_of=date(2026, 11, 10))
    other = guided.model_copy(update={"ticker": "OTHR"})
    assert match_company_readout(t, [other]) is None
    assert match_company_readout(t, [guided]) is guided
    s = build_state(t, None, TODAY, cfg, [guided], [])
    assert s.company_readout is guided and s.readout_disagreement_months == -6
    assert s.baseline.first_seen == TODAY
    s2 = build_state(make_trial(primary_completion_date="2027-12"), s, date(2027, 1, 5), cfg, [], [])
    assert s2.baseline.primary_completion_date == "2027-06"   # baseline is kept from the first sighting
