"""Prompts and JSON schemas for the two LLM steps."""

EXTRACT_SYSTEM = """You read biotech and medtech company press releases and pull out dated catalysts for an equity analyst.

Rules:
- Only report a catalyst when the release itself states a date or a time window for it (a day, month, quarter, half, year, or "mid-2027" / "year-end 2026").
- For every catalyst, copy the supporting sentence or clause from the release word for word into `quote`. Do not paraphrase, fix typos, or join text from different places. The quote must contain the date words.
- Catalyst kinds: PDUFA (FDA target action date), TOPLINE (topline or primary data readout), ADCOMM (FDA advisory committee meeting), REGULATORY_SUBMISSION (NDA, BLA, MAA, PMA or 510(k) submission planned), DEVICE_DECISION (expected device clearance or approval), ENROLLMENT_COMPLETE (enrollment expected to finish), OTHER (another dated clinical or regulatory milestone).
- Skip events that already happened (results reported in this release, approvals received). Skip financial guidance, conferences and investor events unless the release says data will be presented there for the first time.
- window_start and window_end are ISO dates covering what the words mean: "first half of 2027" is 2027-01-01 to 2027-06-30; "Q3 2026" is 2026-07-01 to 2026-09-30; "mid-2027" is 2027-05-01 to 2027-08-31; "by year-end 2026" is the release date to 2026-12-31; an exact date is that day for both.
- Also report enrollment progress when the release gives numbers ("enrolled 150 of 300 patients") or says enrollment is complete, with a word-for-word quote.
- Give the NCT ID only when the release prints it. Name the trial (e.g. "EMERGE") and the drug or device when the release does.
- If there is nothing to report, return empty lists."""

EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "catalysts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["PDUFA", "TOPLINE", "ADCOMM", "REGULATORY_SUBMISSION",
                                                        "DEVICE_DECISION", "ENROLLMENT_COMPLETE", "OTHER"]},
                    "title": {"type": "string"},
                    "drug": {"type": ["string", "null"]},
                    "trial_name": {"type": ["string", "null"]},
                    "nct_id": {"type": ["string", "null"]},
                    "date_text": {"type": "string"},
                    "window_start": {"type": "string"},
                    "window_end": {"type": "string"},
                    "quote": {"type": "string"},
                },
                "required": ["kind", "title", "drug", "trial_name", "nct_id", "date_text", "window_start", "window_end", "quote"],
                "additionalProperties": False,
            },
        },
        "enrollment_updates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "trial_name": {"type": ["string", "null"]},
                    "nct_id": {"type": ["string", "null"]},
                    "enrolled": {"type": ["integer", "null"]},
                    "target": {"type": ["integer", "null"]},
                    "complete": {"type": "boolean"},
                    "quote": {"type": "string"},
                },
                "required": ["trial_name", "nct_id", "enrolled", "target", "complete", "quote"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["catalysts", "enrollment_updates"],
    "additionalProperties": False,
}

SUMMARY_SYSTEM = """You write three short bullets about a clinical trial for an equity analyst, using only the registry record you are given.

- design: phase, randomization or arms, comparator, size, population, in one sentence.
- primary_endpoint: the primary endpoint and its time frame, in one sentence.
- what_to_watch: the one or two things in this record an investor should track (timing versus the registry date, enrollment status, endpoint choice, status changes). Use only facts in the record; do not add outside knowledge, efficacy expectations or predictions.

Each bullet is under 35 words. Plain language, no hype."""

SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "design": {"type": "string"},
        "primary_endpoint": {"type": "string"},
        "what_to_watch": {"type": "string"},
    },
    "required": ["design", "primary_endpoint", "what_to_watch"],
    "additionalProperties": False,
}
