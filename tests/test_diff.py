from datetime import date, datetime, timezone

from catalyst_agent.diff import diff_snapshots, diff_trial
from catalyst_agent.models import (Catalyst, CatalystKind, ChangeKind, Company, Endpoint, FdaAction, Quote, RatingLabel,
                                   Snapshot)
from conftest import make_state, make_trial

D1, D2 = date(2026, 11, 1), date(2026, 12, 1)
ACME = Company(ticker="ACME", name="Acme Bio", tier="smid", status="sec")


def snap(as_of, trials=(), catalysts=(), fda=()):
    return Snapshot(generated_at=datetime(as_of.year, as_of.month, as_of.day, 11, tzinfo=timezone.utc), as_of=as_of,
                    companies=[ACME], trials={s.trial.nct_id: s for s in trials}, catalysts=list(catalysts),
                    fda_actions=list(fda))


def kinds(changes):
    return [c.kind for c in changes]


def test_slip_and_pull_in():
    old = make_state(make_trial())
    ch = diff_trial(old, make_state(make_trial(primary_completion_date="2027-12")), D2)
    assert kinds(ch) == [ChangeKind.DATE_SLIP] and "(+6 months)" in ch[0].detail
    ch = diff_trial(old, make_state(make_trial(primary_completion_date="2027-03")), D2)
    assert kinds(ch) == [ChangeKind.DATE_PULL_IN]


def test_withdrawn_and_status():
    old = make_state(make_trial())
    assert kinds(diff_trial(old, make_state(make_trial(status="WITHDRAWN")), D2)) == [ChangeKind.WITHDRAWN]
    assert kinds(diff_trial(old, make_state(make_trial(status="ACTIVE_NOT_RECRUITING")), D2)) == [ChangeKind.STATUS]


def test_enrollment_target_change_vs_enrollment_closing():
    old = make_state(make_trial())
    ch = diff_trial(old, make_state(make_trial(enrollment=250)), D2)
    assert kinds(ch) == [ChangeKind.ENROLLMENT_TARGET] and ch[0].detail == "Planned enrollment 300 -> 250"
    ch = diff_trial(old, make_state(make_trial(enrollment=312, enrollment_type="ACTUAL")), D2)
    assert kinds(ch) == [ChangeKind.STATUS] and "closed at 312" in ch[0].detail


def test_endpoint_arms_rating_publications():
    old = make_state(make_trial())
    new = make_state(make_trial(primary_endpoints=[Endpoint(measure="Change in MADRS", time_frame="Baseline to Week 8")],
                                arm_count=3), label=RatingLabel.AT_RISK, publications=["40123456"])
    assert set(kinds(diff_trial(old, new, D2))) == {ChangeKind.ENDPOINT, ChangeKind.ARMS, ChangeKind.RATING,
                                                     ChangeKind.RESULTS_PUBLISHED}


def test_no_changes_when_identical():
    s = make_state(make_trial())
    assert diff_trial(s, s, D2) == []


def test_snapshot_new_dropped_catalyst_fda():
    q = Quote(text="q", url="u")
    cat = Catalyst(ticker="ACME", kind=CatalystKind.TOPLINE, title="Topline EMERGE", drug="DRUG-1", date_text="1H 2027",
                   window_start=date(2027, 1, 1), window_end=date(2027, 6, 30), source="press_release", quote=q,
                   source_url="u", as_of=D1)
    moved = cat.model_copy(update={"date_text": "2H 2027", "window_start": date(2027, 7, 1), "window_end": date(2027, 12, 31)})
    fda = FdaAction(ticker="ACME", source="drugsfda", application="NDA215000", product="ACMEZA", action="Original approval",
                    date=date(2026, 11, 20), url="u")
    a, b = make_state(make_trial()), make_state(make_trial(nct_id="NCT05000002"))
    old = snap(D1, [a], [cat])
    new = snap(D2, [b], [moved], [fda])
    ch = diff_snapshots(old, new)
    assert kinds(ch) == [ChangeKind.CATALYST_MOVED, ChangeKind.FDA_ACTION, ChangeKind.NEW_TRIAL, ChangeKind.DROPPED]
    assert "from 1H 2027 to 2H 2027" in ch[0].detail
    assert diff_snapshots(None, new) == []


def test_dropped_only_for_covered_tickers():
    a = make_state(make_trial(tickers=["GONE"]))
    assert diff_snapshots(snap(D1, [a]), snap(D2)) == []
