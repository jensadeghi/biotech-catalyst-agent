"""One end-to-end run: fetch, extract, track, diff, render, save."""

from __future__ import annotations

import logging
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from . import render, store
from .config import load_config, load_sponsors, load_watchlist, path
from .dates import parse_registry_date
from .diff import diff_snapshots
from .llm import extract, summarize
from .llm.runner import Runner
from .models import Catalyst, Company, EnrollmentUpdate, FdaAction, FilingRef, Snapshot, Trial, TrialState
from .net import Http, TokenBucket
from .resolve import resolve
from .sources import ctgov, edgar, openfda, pubmed
from . import grouping
from .tracking import build_state

log = logging.getLogger(__name__)


@dataclass
class RunOptions:
    tickers: list[str] | None = None
    use_llm: bool = True
    today: date | None = None
    write_outputs: bool = True
    save_snapshot: bool = True


@dataclass
class Fetched:
    filings: list[tuple[FilingRef, str, str]] = field(default_factory=list)   # (filing, url, text) press releases
    empty_filings: list[str] = field(default_factory=list)                    # accessions with no press release
    trials: dict[str, Trial] = field(default_factory=dict)
    fda: list[FdaAction] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def make_http(cfg: dict) -> Http:
    http = Http({}, cache_dir=path("cache"))
    sec = TokenBucket(cfg["sec"]["requests_per_second"])          # one budget across both SEC hosts
    http.buckets.update({
        "www.sec.gov": sec, "data.sec.gov": sec,
        "clinicaltrials.gov": TokenBucket(cfg["ctgov"]["requests_per_second"]),
        "api.fda.gov": TokenBucket(cfg["openfda"]["requests_per_second"]),
        "eutils.ncbi.nlm.nih.gov": TokenBucket(10 if os.environ.get("NCBI_API_KEY") else cfg["pubmed"]["requests_per_second"]),
    })
    return http


def fetch_sec(http: Http, companies: list[Company], cfg: dict, since: date, processed: set[str], out: Fetched) -> None:
    for c in companies:
        if not c.tracks_sec:
            continue
        try:
            filings, form, data = edgar.fetch_filings(http, c.cik, c.ticker, cfg["sec"]["forms"], since,
                                                      cfg["sec"]["press_release_items"])
            c.sec_form = form
            primaries = {f["accession"]: f["primary_document"] for f in edgar.parse_submissions(data, cfg["sec"]["forms"], since)}
            for f in filings:
                if f.accession in processed:
                    continue
                docs = edgar.fetch_press_releases(http, f, primaries.get(f.accession, ""))
                if not docs:
                    out.empty_filings.append(f.accession)
                for url, text in docs:
                    out.filings.append((f, url, text))
        except Exception as e:
            out.errors.append(f"SEC {c.ticker}: {type(e).__name__}: {e}")
            log.exception("SEC fetch failed for %s", c.ticker)


def fetch_trials(http: Http, companies: list[Company], sponsors: dict, cfg: dict, today: date, out: Fetched) -> None:
    for c in companies:
        if not c.active:
            continue
        try:
            trials, notes = ctgov.fetch_company_trials(http, c, sponsors.get(c.ticker, []), cfg, today)
            out.notes += notes
            for t in trials:
                if t.nct_id in out.trials:
                    out.trials[t.nct_id].tickers = sorted(set(out.trials[t.nct_id].tickers + t.tickers))
                else:
                    out.trials[t.nct_id] = t
        except Exception as e:
            out.errors.append(f"ClinicalTrials.gov {c.ticker}: {type(e).__name__}: {e}")
            log.exception("CT.gov fetch failed for %s", c.ticker)


def fetch_fda(http: Http, companies: list[Company], sponsors: dict, cfg: dict, today: date, out: Fetched) -> None:
    since = today - timedelta(days=30 * int(cfg["openfda"]["lookback_months"]))
    for c in companies:
        if not c.active:
            continue
        names = sorted({n for n in [c.name, *c.sponsor_aliases] if n})
        if not names:
            continue
        try:
            out.fda += openfda.fetch_actions(http, c.ticker, names, since)
        except Exception as e:
            out.errors.append(f"openFDA {c.ticker}: {type(e).__name__}: {e}")
            log.exception("openFDA fetch failed for %s", c.ticker)


def run(opts: RunOptions | None = None) -> tuple[Snapshot, list, dict]:
    opts = opts or RunOptions()
    cfg = load_config()
    now = datetime.now(timezone.utc)
    today = opts.today or now.date()
    companies = load_watchlist()
    if opts.tickers:
        want = {t.upper() for t in opts.tickers}
        companies = [c for c in companies if c.ticker.upper() in want]
    sponsors = load_sponsors()
    prev = store.latest(path("snapshots"))
    http = make_http(cfg)
    notes: list[str] = []

    # 1. Resolve tickers
    if any(c.status.value in ("sec", "unverified", "pending_deal") for c in companies):
        try:
            notes += resolve(companies, edgar.load_ticker_map(http))
        except Exception as e:   # without SEC, companies named only by ticker cannot be searched elsewhere either
            notes.append(f"SEC ticker map unavailable ({type(e).__name__}: {e}); SEC filers without a watchlist name are skipped")
            log.error("SEC ticker map failed: %s", e)
            if prev:   # reuse last run's resolution
                known = {c.ticker: c for c in prev.companies}
                for c in companies:
                    k = known.get(c.ticker)
                    if k and k.cik:
                        c.cik, c.name, c.sec_title = k.cik, c.name or k.name, k.sec_title

    # 2. Fetch the three sources in parallel (each has its own rate limit)
    processed = set(prev.processed_filings) if prev else set()
    since = (prev.as_of - timedelta(days=14)) if prev else today - timedelta(days=int(cfg["sec"]["backfill_days"]))
    fx = Fetched()
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(fetch_sec, http, companies, cfg, since, processed, fx),
                pool.submit(fetch_trials, http, companies, sponsors, cfg, today, fx),
                pool.submit(fetch_fda, http, companies, sponsors, cfg, today, fx)]
        for j in jobs:
            j.result()

    # 3. LLM extraction from new press releases
    runner = Runner(cfg) if opts.use_llm else None
    catalysts: dict[str, Catalyst] = {}
    keep_after = today - timedelta(days=365)
    for c in (prev.catalysts if prev else []):
        if c.window_end >= keep_after and (not opts.tickers or c.ticker in {x.ticker for x in companies}):
            catalysts[c.key] = c
    updates: list[EnrollmentUpdate] = [u for u in (prev.enrollment_updates if prev else []) if u.as_of >= keep_after]
    newly_processed = set(fx.empty_filings)
    names = {c.ticker: c.name or c.ticker for c in companies}
    kw = cfg["llm"]["release_keywords"]
    to_send, meta = [], {}
    for f, url, text in fx.filings:
        if not extract.mentions_keyword(text, kw):
            newly_processed.add(f.accession)
            continue
        req, note = extract.build_request(cfg["llm"]["extract_model"], f.ticker, names.get(f.ticker, f.ticker), url,
                                          f.filing_date, text, int(cfg["llm"]["max_press_release_chars"]))
        if note:
            notes.append(note)
        if req.custom_id not in meta:
            to_send.append(req)
            meta[req.custom_id] = (f, url, text)
    accession_requests: dict[str, list[str]] = {}
    for cid, (f, _, _) in meta.items():
        accession_requests.setdefault(f.accession, []).append(cid)
    llm_stats = {"press releases sent to the model": 0}
    if runner and to_send:
        results = runner.run(to_send)
        llm_stats["press releases sent to the model"] = len(results)
        done_ok = set()
        for cid, res in results.items():
            f, url, text = meta[cid]
            if res.data is None:
                notes.append(f"{f.ticker}: extraction failed for {url}: {res.error}")
                continue
            done_ok.add(cid)
            cats, ups, dropped = extract.to_records(res.data, f.ticker, url, text, f.filing_date)
            notes += dropped
            for c in cats:
                old = catalysts.get(c.key)
                if old is None or c.as_of >= old.as_of:
                    catalysts[c.key] = c
            updates += ups
        for acc, cids in accession_requests.items():
            if all(cid in done_ok for cid in cids):
                newly_processed.add(acc)
    elif to_send:
        notes.append(f"LLM steps skipped: {len(to_send)} press releases left unread for the next run")

    # 4. Trial states, ratings, summaries
    prev_states = prev.trials if prev else {}
    states: dict[str, TrialState] = {}
    cat_list = list(catalysts.values())
    for nct, t in fx.trials.items():
        states[nct] = build_state(t, prev_states.get(nct), today, cfg, cat_list, updates)
    # Keep trials of companies whose fetch failed, so a source outage does not read as "dropped"
    failed = {e.split(":")[0].split()[-1] for e in fx.errors if e.startswith("ClinicalTrials.gov")}
    for nct, s in prev_states.items():
        if nct not in states and (s.trial.tickers or [""])[0] in failed:
            states[nct] = s
    if runner:
        model = cfg["llm"]["summary_model"]
        reqs = [summarize.build_request(model, s.trial) for s in states.values()
                if summarize.needs_summary(s.trial, s.summary, model)]
        for cid, res in runner.run(reqs).items():
            nct = cid[2:]
            if res.data is not None and nct in states:
                states[nct].summary = summarize.to_summary(res.data, states[nct].trial, model)
            elif res.error:
                notes.append(f"{nct}: summary failed: {res.error}")

    # 5. Publications for trials whose primary completion has passed
    for nct, s in states.items():
        pcd = parse_registry_date(s.trial.primary_completion_date)
        if pcd and pcd < today and pcd > today - timedelta(days=3 * 365):
            try:
                s.publications = sorted(set(s.publications) | set(pubmed.publications_for(http, nct)))
            except Exception as e:
                fx.errors.append(f"PubMed {nct}: {type(e).__name__}: {e}")

    # 6. Snapshot, diff, outputs
    fda = {a.key: a for a in (prev.fda_actions if prev else [])}
    fda.update({a.key: a for a in fx.fda})
    snap = Snapshot(
        generated_at=now, as_of=today, companies=companies, trials=states,
        catalysts=sorted(catalysts.values(), key=lambda c: (c.window_start, c.ticker)),
        enrollment_updates=updates, fda_actions=sorted(fda.values(), key=lambda a: a.date, reverse=True),
        processed_filings=sorted(processed | newly_processed),
        run_notes=notes + fx.notes + fx.errors + (runner.spend.notes if runner else []),
    )
    changes = diff_snapshots(prev, snap)
    stats = {
        "companies": len(companies),
        "SEC filers resolved": sum(1 for c in companies if c.cik),
        "trials tracked": len(states),
        "press-release documents read": len(fx.filings),
        **llm_stats,
        "company-guided catalysts": len(snap.catalysts),
        "FDA actions": len(snap.fda_actions),
        "changes": len(changes),
        "source errors": len(fx.errors),
        "HTTP requests by host": dict(http.request_counts),
    }
    if runner:
        sp = runner.spend
        stats["LLM tokens (input/output)"] = f"{sp.input_tokens:,} / {sp.output_tokens:,}"
        stats["LLM spend"] = f"${sp.spent_usd:.2f} of ${sp.cap_usd:.0f} cap"
    if opts.write_outputs:
        outdir = path("outputs")
        render.write_calendar_md(snap, outdir / "calendar.md")
        render.write_calendar_json(snap, outdir / "calendar.json")
        grouping.write_from_json(outdir / "calendar.json", outdir / "catalysts_by_type.md")
        render.write_changes_md(changes, snap, prev.as_of if prev else None, outdir / "changes.md")
        render.write_run_report(snap, stats, outdir / "run_report.md")
    if opts.save_snapshot:
        store.save(snap, path("snapshots"))
    http.close()
    return snap, changes, stats
