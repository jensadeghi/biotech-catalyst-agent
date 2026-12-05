from datetime import date

from catalyst_agent.llm import extract
from catalyst_agent.models import CatalystKind

TEXT = """ACME Bio Reports Third Quarter 2026 Results
CAMBRIDGE, Mass., Nov. 10, 2026 -- ACME Bio, Inc. (Nasdaq: ACME) today reported results.
“We remain on track to report topline data from the Phase 3 EMERGE trial in the first half of 2027,” said the CEO.
The PDUFA target action date for ACMEZA in schizophrenia is March 15, 2027.
EMERGE has enrolled 210 of a planned 300 patients."""

URL = "https://www.sec.gov/Archives/edgar/data/1234567/000123456726000050/ex99-1.htm"


def test_quote_check_normalizes_punctuation_and_space():
    assert extract.quote_in_text('"We remain on track to report topline data from the Phase 3 EMERGE trial in the first half of 2027,"', TEXT)
    assert extract.quote_in_text("The PDUFA target action date for ACMEZA in   schizophrenia is March 15, 2027.", TEXT)
    assert not extract.quote_in_text("The PDUFA date is March 15, 2027.", TEXT)          # paraphrase
    assert not extract.quote_in_text("2027", TEXT)                                       # too short


def test_to_records_keeps_quoted_and_drops_unquoted():
    data = {"catalysts": [
        {"kind": "TOPLINE", "title": "Topline, Phase 3 EMERGE", "drug": "DRUG-1", "trial_name": "EMERGE", "nct_id": "nct05000001",
         "date_text": "first half of 2027", "window_start": "2027-01-01", "window_end": "2027-06-30",
         "quote": "report topline data from the Phase 3 EMERGE trial in the first half of 2027"},
        {"kind": "PDUFA", "title": "PDUFA, ACMEZA schizophrenia", "drug": "ACMEZA", "nct_id": "",
         "date_text": "March 15, 2027", "window_start": "2027-03-15", "window_end": "2027-03-15",
         "quote": "The PDUFA target action date for ACMEZA in schizophrenia is March 15, 2027."},
        {"kind": "ADCOMM", "title": "AdComm", "date_text": "Q1 2027", "window_start": "2027-01-01", "window_end": "2027-03-31",
         "quote": "An advisory committee meeting is planned for the first quarter of 2027."},
        {"kind": "TOPLINE", "title": "Bad window", "date_text": "2027", "window_start": "2027-12-31", "window_end": "2027-01-01",
         "quote": "We remain on track to report topline data"},
    ], "enrollment_updates": [
        {"trial_name": "EMERGE", "nct_id": None, "enrolled": 210, "target": 300, "complete": False,
         "quote": "EMERGE has enrolled 210 of a planned 300 patients."}]}
    cats, ups, dropped = extract.to_records(data, "ACME", URL, TEXT, date(2026, 11, 10))
    assert [c.kind for c in cats] == [CatalystKind.TOPLINE, CatalystKind.PDUFA]
    assert cats[0].nct_id == "NCT05000001" and cats[0].quote.url == URL
    assert cats[1].nct_id is None and cats[1].window_start == date(2027, 3, 15)
    assert len(dropped) == 2 and "quote not found" in dropped[0] and "unreadable date window" in dropped[1]
    assert ups[0].enrolled == 210 and ups[0].target == 300 and ups[0].as_of == date(2026, 11, 10)


def test_build_request_truncates_and_notes():
    req, note = extract.build_request("m", "ACME", "Acme Bio", URL, date(2026, 11, 10), "x" * 500, 100)
    assert note and "only the first 100" in note
    assert req.custom_id == extract.request_id(URL) and "x" * 100 + "\n</press_release>" in req.user and "x" * 101 not in req.user


def test_keyword_filter():
    assert extract.mentions_keyword(TEXT, ["PDUFA"]) and not extract.mentions_keyword("Board appointment", ["PDUFA"])
