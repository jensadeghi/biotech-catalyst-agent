from catalyst_agent import grouping


def _c(kind, title, quote="", nct=None, end="2027-03-31"):
    return {"ticker": "ABC", "kind": kind, "title": title, "quote": {"text": quote}, "nct_id": nct,
            "window_start": "2027-01-01", "window_end": end, "date_text": "1Q 2027",
            "source_url": "https://example.com", "as_of": "2026-11-01"}


def test_phase_of_text_and_registry():
    assert grouping.phase_of("Phase 3 topline data") == "Ph3"
    assert grouping.phase_of("Phase 2b results") == "Ph2"
    assert grouping.phase_of("Phase 1/2 data") == "Ph1"
    assert grouping.phase_of("pivotal study results") == "Ph3"
    assert grouping.phase_of("data", "Ph2/Ph3") == "Ph3"
    assert grouping.phase_of("data", "Ph1/Ph2") == "Ph1"
    assert grouping.phase_of("data") is None


def test_classify_kinds_and_titles():
    assert grouping.classify(_c("PDUFA", "PDUFA date")) == "fda_decision"
    assert grouping.classify(_c("REGULATORY_SUBMISSION", "Submit BLA")) == "submission"
    assert grouping.classify(_c("TOPLINE", "Topline data from Phase 3 trial")) == "ph3"
    assert grouping.classify(_c("TOPLINE", "Topline data", nct="NCT1"), {"NCT1": "Ph2"}) == "ph2"
    assert grouping.classify(_c("TOPLINE", "Topline data")) == "readout_other"
    assert grouping.classify(_c("OTHER", "Present interim Phase 1 data at ASH")) == "ph1"
    assert grouping.classify(_c("OTHER", "Complete enrollment in Phase 3 trial")) == "enrollment"
    assert grouping.classify(_c("OTHER", "Initiate Phase 2 trial")) == "trial_start"
    assert grouping.classify(_c("OTHER", "US commercial launch")) == "launch"
    assert grouping.classify(_c("OTHER", "CHMP opinion expected")) == "other_decision"
    assert grouping.classify(_c("OTHER", "Close acquisition")) == "other"


def test_render_groups_in_order():
    cal = {"as_of": "2026-12-05",
           "company_guided": [_c("OTHER", "Initiate Phase 2 trial"), _c("PDUFA", "PDUFA date", "a | b"),
                              _c("TOPLINE", "Phase 3 topline", end="2027-06-30")],
           "registry_implied": [{"nct_id": "NCT9", "url": "https://ct.gov/NCT9", "ticker": "ABC", "title": "T",
                                 "phase": "Ph3", "status": "RECRUITING", "rating": "on_track",
                                 "expected_topline": "2027-09-30", "company_guidance": None}],
           "fda_actions": []}
    md = grouping.render(cal)
    assert md.index("## FDA decisions") < md.index("## Phase 3 and pivotal readouts") < md.index("## Trial starts")
    assert "- Phase 3 and pivotal readouts: 1" in md
    assert "a \\| b" in md
    assert "### Phase 3 (incl. Phase 2/3) (1)" in md
