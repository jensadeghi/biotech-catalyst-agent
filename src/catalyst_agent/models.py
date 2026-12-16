"""Typed records shared by every stage of the pipeline."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Tier(str, Enum):
    LARGE = "large"
    SMID = "smid"
    PRIVATE = "private"


class CompanyStatus(str, Enum):
    SEC = "sec"                    # resolves to a CIK; press releases read from 8-K / 6-K
    NO_SEC = "no_sec"              # foreign company without SEC filings
    UNVERIFIED = "unverified"      # ticker flagged as unverified in the Coverage Map
    PRIVATE = "private"
    PENDING_DEAL = "pending_deal"
    INACTIVE = "inactive"
    UNRESOLVED = "unresolved"      # expected an SEC filer but the ticker was not in SEC's file


class Company(BaseModel):
    ticker: str
    name: str | None = None
    tier: Tier
    status: CompanyStatus
    group: str = "coverage_map"
    prior_coverage: bool = False
    arenas: list[str] = Field(default_factory=list)
    sub_areas: list[str] = Field(default_factory=list)
    sponsor_aliases: list[str] = Field(default_factory=list)
    note: str | None = None
    # Filled by the resolver
    cik: int | None = None
    sec_title: str | None = None
    sec_form: Literal["8-K", "6-K"] | None = None

    @property
    def tracks_sec(self) -> bool:
        return self.cik is not None and self.status in (CompanyStatus.SEC, CompanyStatus.PENDING_DEAL, CompanyStatus.UNVERIFIED)

    @property
    def active(self) -> bool:
        return self.status != CompanyStatus.INACTIVE


class Endpoint(BaseModel):
    measure: str
    time_frame: str | None = None
    description: str | None = None


class Trial(BaseModel):
    nct_id: str
    title: str
    lead_sponsor: str
    tickers: list[str] = Field(default_factory=list)
    study_type: str | None = None
    phases: list[str] = Field(default_factory=list)
    status: str
    start_date: str | None = None
    primary_completion_date: str | None = None
    primary_completion_type: str | None = None   # ACTUAL | ESTIMATED
    completion_date: str | None = None
    enrollment: int | None = None
    enrollment_type: str | None = None           # ACTUAL | ESTIMATED
    primary_endpoints: list[Endpoint] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    interventions: list[str] = Field(default_factory=list)
    arm_count: int = 0
    has_results: bool = False
    last_update: str | None = None

    @property
    def url(self) -> str:
        return f"https://clinicaltrials.gov/study/{self.nct_id}"


class Quote(BaseModel):
    text: str
    url: str


class CatalystKind(str, Enum):
    PDUFA = "PDUFA"
    TOPLINE = "TOPLINE"
    ADCOMM = "ADCOMM"
    REGULATORY_SUBMISSION = "REGULATORY_SUBMISSION"
    DEVICE_DECISION = "DEVICE_DECISION"
    ENROLLMENT_COMPLETE = "ENROLLMENT_COMPLETE"
    PRIMARY_COMPLETION = "PRIMARY_COMPLETION"   # registry-implied, no quote needed
    OTHER = "OTHER"


class Catalyst(BaseModel):
    ticker: str
    kind: CatalystKind
    title: str                       # e.g. "Topline data, Phase 3 EMERGE (DT120, MDD)"
    drug: str | None = None
    nct_id: str | None = None
    date_text: str                   # as stated: "first half of 2027", "March 15, 2027"
    window_start: date
    window_end: date
    source: Literal["press_release", "registry"]
    quote: Quote | None = None       # required for press_release catalysts
    source_url: str
    as_of: date

    @property
    def key(self) -> str:
        what = (self.nct_id or self.drug or self.title).lower().strip()
        return f"{self.ticker}|{self.kind.value}|{what}"


class EnrollmentUpdate(BaseModel):
    ticker: str
    trial_name: str | None = None
    nct_id: str | None = None
    enrolled: int | None = None
    target: int | None = None
    complete: bool = False
    as_of: date
    quote: Quote


class FilingRef(BaseModel):
    accession: str
    cik: int
    ticker: str
    form: str
    filing_date: date
    items: str = ""
    url: str


class FdaAction(BaseModel):
    ticker: str
    source: Literal["drugsfda", "pma"]
    application: str          # NDA/BLA number or PMA number + supplement
    product: str
    action: str               # e.g. "Approval (ORIG)", "Supplement approved: Labeling"
    date: date
    url: str

    @property
    def key(self) -> str:
        return f"{self.source}|{self.application}|{self.action}|{self.date.isoformat()}"


class RatingLabel(str, Enum):
    ON_TRACK = "On track"
    AT_RISK = "At risk"
    OVERDUE = "Overdue"
    UNKNOWN = "Unknown"


class Rating(BaseModel):
    label: RatingLabel
    reasons: list[str] = Field(default_factory=list)


class Baseline(BaseModel):
    first_seen: date
    primary_completion_date: str | None = None
    enrollment: int | None = None


class TrialSummary(BaseModel):
    design: str
    primary_endpoint: str
    what_to_watch: str
    fingerprint: str          # hash of the trial fields the summary was written from
    model: str


class TrialState(BaseModel):
    trial: Trial
    baseline: Baseline
    rating: Rating
    registry_readout: date | None = None
    company_readout: Catalyst | None = None
    readout_disagreement_months: int | None = None
    summary: TrialSummary | None = None
    publications: list[str] = Field(default_factory=list)   # PubMed IDs


class Snapshot(BaseModel):
    generated_at: datetime
    as_of: date
    companies: list[Company]
    trials: dict[str, TrialState] = Field(default_factory=dict)
    catalysts: list[Catalyst] = Field(default_factory=list)
    enrollment_updates: list[EnrollmentUpdate] = Field(default_factory=list)
    fda_actions: list[FdaAction] = Field(default_factory=list)
    processed_filings: list[str] = Field(default_factory=list)   # accession numbers already read
    run_notes: list[str] = Field(default_factory=list)


class ChangeKind(str, Enum):
    DATE_SLIP = "date_slip"
    DATE_PULL_IN = "date_pull_in"
    STATUS = "status_change"
    ENROLLMENT_TARGET = "enrollment_target_change"
    ENDPOINT = "endpoint_change"
    ARMS = "arms_change"
    NEW_TRIAL = "new_trial"
    WITHDRAWN = "withdrawn_trial"
    DROPPED = "dropped_from_scope"
    RATING = "rating_change"
    NEW_CATALYST = "new_catalyst"
    CATALYST_MOVED = "catalyst_moved"
    FDA_ACTION = "fda_action"
    RESULTS_PUBLISHED = "results_published"


SEVERITY = {
    ChangeKind.WITHDRAWN: 0, ChangeKind.DATE_SLIP: 1, ChangeKind.CATALYST_MOVED: 1, ChangeKind.STATUS: 2,
    ChangeKind.RATING: 2, ChangeKind.FDA_ACTION: 2, ChangeKind.ENDPOINT: 3, ChangeKind.ENROLLMENT_TARGET: 3,
    ChangeKind.NEW_CATALYST: 4, ChangeKind.DATE_PULL_IN: 4, ChangeKind.ARMS: 5, ChangeKind.RESULTS_PUBLISHED: 5,
    ChangeKind.NEW_TRIAL: 6, ChangeKind.DROPPED: 7,
}


class Change(BaseModel):
    kind: ChangeKind
    ticker: str
    nct_id: str | None = None
    field: str | None = None
    old: str | None = None
    new: str | None = None
    detail: str
    url: str | None = None
    detected: date

    @property
    def severity(self) -> int:
        return SEVERITY[self.kind]
