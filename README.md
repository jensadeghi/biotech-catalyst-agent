# biotech-catalyst-agent

A catalyst calendar and change tracker for about 210 biotech and medtech companies, built only on public primary sources: ClinicalTrials.gov, SEC EDGAR, openFDA and PubMed.

## The problem it solves

A healthcare analyst covering a few hundred names has to know, for each one, when the next readout or FDA decision is, whether the trials behind it are actually on schedule, and what quietly changed since last month. Today that means:

- reading every 8-K and earnings release for guidance like "topline data in the first half of 2027";
- checking ClinicalTrials.gov records by hand, where sponsors move primary completion dates, cut enrollment targets or reword endpoints without a press release;
- comparing what management says against what the registry implies, and noticing when the two drift apart.

Nobody does this for 200 names every month, so slips are found late, usually on the day the stock moves.

This project does that work on a schedule and writes down only what it can source:

1. **Company-guided dates.** It reads new press-release exhibits (8-K Ex. 99, 6-K) and has a model pull out PDUFA, topline and AdComm dates. Every date must come with a sentence that appears word for word in the release; dates without one are dropped and logged.
2. **Registry-implied dates.** For each tracked trial, the expected topline is the registry's primary completion date plus a configurable lag (3 months).
3. **An On track / At risk / Overdue / Unknown rating per trial,** with the reason spelled out: completion date passed while still recruiting; less time left than the endpoint's follow-up; slipped against the first date we saw; enrollment target cut; or company-reported enrollment pace too slow to finish.
4. **A diff against last month:** date slips and pull-ins, status changes, withdrawals, endpoint and arm edits, enrollment changes, new or moved guidance, new FDA approvals, new PubMed papers that cite the trial.

## Sample output

From the first full run, on 5 December 2026: all 210 companies, with the LLM steps. Nothing below is hand-edited.

> As of 2026-12-05 · 210 companies · 2,144 tracked trials · On track: 997 · At risk: 449 · Overdue: 73 · Unknown: 625
>
> 1,158 press releases read, 1,001 sent to the model, 794 dated catalysts kept with a verbatim quote (673 fall in the next 24 months). Model spend $15.15 against a $40 cap.

**Company-guided catalysts** (from `calendar.md`; each date carries the sentence it came from)

| Due by | Ticker | Catalyst | Quote | Source |
| --- | --- | --- | --- | --- |
| 2027-02 | ARGX | Efgartigimod autoinjector PDUFA date | "PDUFA date of February 18, 2027" | [filing, 2026-10-22](https://www.sec.gov/Archives/edgar/data/1697862/000169786226000034/argxq326.htm) |
| 2027-03 | OCGN | OCU400 Phase 3 liMeliGhT topline data | "Ocugen is conducting the Phase 3 liMeliGhT clinical trial of OCU400, with topline data expected in the first quarter of 2027" | [filing, 2026-11-10](https://www.sec.gov/Archives/edgar/data/1372299/000110465926124836/tm2629434d1_ex99-1.htm) |
| 2027-05 | AXSM | AXS-12 PDUFA target action date (cataplexy in narcolepsy) | "The PDUFA target action date is May 1, 2027." | [filing, 2026-11-02](https://www.sec.gov/Archives/edgar/data/1579428/000119312526442628/axsm-ex99_1.htm) |
| 2027-06 | ARGX | Topline results from Phase 3 ADVANCE-NEXT study in primary ITP | "Topline results from Phase 3 ADVANCE-NEXT study in primary ITP expected in first half of 2027" | [filing, 2026-10-22](https://www.sec.gov/Archives/edgar/data/1697862/000169786226000034/a02earningspressreleaseq3.htm) |
| 2027-12 | TFX | BIOMAG-II one-year data vs. XIENCE DES | "BIOMAGTM-II: enrollment completed ahead of schedule; one-year data vs. XIENCETM Drug-Eluting Stent (DES) expected in late 2027" | [filing, 2026-11-05](https://www.sec.gov/Archives/edgar/data/96943/000009694326000107/ex992to11-5x2026req32026.htm) |

The tables below are from an earlier run on 4 December 2026 over eight of the tickers.

**Trials needing attention** (from `calendar.md`)

| Ticker | Trial | Phase | Rating | Why |
| --- | --- | --- | --- | --- |
| PLSE | [NCT07018596](https://clinicaltrials.gov/study/NCT07018596) NS-PFA Catheter Ablation of Paroxysmal Atrial Fibrillation With the Pulse Biosc… | NA | Overdue | Primary completion 2026-10 has passed but the status is still recruiting |
| GKOS | [NCT05966493](https://clinicaltrials.gov/study/NCT05966493) A Study to Evaluate the Safety and Efficacy of NEXAGON® (Lufepirsen Ophthalmic… | Ph2 | Overdue | Primary completion 2025-12 has passed but the status is still recruiting |
| ALNY | [NCT06679946](https://clinicaltrials.gov/study/NCT06679946) A Study to Evaluate Vutrisiran in Patients With Transthyretin Amyloidosis With… | Ph3 | At risk | Still enrolling with 16 months to primary completion, but the primary endpoint needs 36 months of follow-up |
| BSX | [NCT06510556](https://clinicaltrials.gov/study/NCT06510556) Feasibility Study of the FARAFLEX Mapping and PFA System | NA | At risk | Still enrolling with 2 months to primary completion, but the primary endpoint needs 12 months of follow-up |

**Registry-implied readouts** (primary completion + 3 months)

| Expected topline | Ticker | Trial | Phase | Status | Rating |
| --- | --- | --- | --- | --- | --- |
| 2026-12 | ARGX | [NCT06742190](https://clinicaltrials.gov/study/NCT06742190) A Study to Assess the Efficacy and Safety of Empasiprubart Versus IVI… | Ph3 | active not recruiting | On track |
| 2027-04 | BSX | [NCT07187115](https://clinicaltrials.gov/study/NCT07187115) A Global Study Comparing Pulsed Field Ablation With Electrographic Fl… | NA | active not recruiting | On track |
| 2028-03 | BSX | [NCT04394546](https://clinicaltrials.gov/study/NCT04394546) CHAMPION-AF Clinical Trial | NA | active not recruiting | On track |
| 2028-03 | ALNY | [NCT07223203](https://clinicaltrials.gov/study/NCT07223203) TRITON-PN: A Study to Evaluate the Efficacy and Safety of Nucresiran… | Ph3 | recruiting | Unknown |

**FDA actions** (openFDA, last 24 months; routine labeling and manufacturing supplements left out)

| Ticker | Product | Action | Date |
| --- | --- | --- | --- |
| MNKD | AFREZZA (BLA022472) | Supplement 29 approved (Efficacy) | 2026-05-29 |
| ARGX | VYVGART HYTRULO (BLA761304) | Supplement 18 approved (Efficacy) | 2026-05-08 |
| BSX | WATCHMAN FLX (P130013/S074) | Panel Track: approved | 2025-07-16 |
| ALNY | AMVUTTRA (NDA215515) | Supplement 6 approved (Efficacy) | 2025-03-20 |

## What it produces

| File | What it is |
| --- | --- |
| `outputs/calendar.md` | Company-guided catalysts by month (with the quote and link), trials needing attention, and registry-implied readouts for the next 24 months |
| `outputs/catalysts_by_type.md` | The same catalysts grouped by type: FDA decisions, other regulatory decisions, submissions, Phase 3 / Phase 2 / Phase 1 readouts, enrollment, trial starts, launches. Rebuild from an existing run at no cost with `catalyst-agent format --calendar outputs/calendar.json` |
| `outputs/page/` | A web page of the same catalysts by type, with a one-year stock chart when you hover over a ticker. Built on request with `catalyst-agent page` |
| `outputs/calendar.json` | The same data, machine-readable |
| `outputs/changes.md` | Everything that changed since the previous run, grouped by severity |
| `outputs/run_report.md` | Counts, HTTP requests per host, LLM tokens and spend, and items that need a human look |
| `data/snapshots/*.json.gz` | One dated snapshot per run; the diff is computed between consecutive snapshots |

An MCP server exposes the latest snapshot to any MCP client:

- `get_catalysts(ticker)`: guided and registry-implied catalysts, ratings and FDA actions for one ticker
- `get_changes(since_date)`: every change detected since a date
- `get_trial(nct_id)`: one trial's record, baseline, rating with reasons, expected readout, summary and PubMed IDs

## How it works

```
watchlist.yaml ──> resolve tickers (SEC company_tickers.json)
                      │
       ┌──────────────┼───────────────────┬──────────────────┐
  SEC EDGAR       ClinicalTrials.gov    openFDA            PubMed
  8-K / 6-K       by lead sponsor       drugsfda + PMA     by NCT ID
  press releases  (sponsors.yaml)       approvals          (after completion)
       │              │
  LLM extraction   tier scope, baseline,
  + quote check    rating, 3-bullet summary
       └──────┬───────┘
          snapshot ──diff vs previous──> calendar.md / .json, changes.md, run_report.md
```

Design choices worth knowing:

- **Every company-guided date is quoted.** The model returns the supporting sentence; the code checks it against the release text after normalizing punctuation and whitespace, and drops anything it cannot find.
- **Registry dates are labelled as estimates,** never mixed with guidance. When both exist for a trial, the calendar shows the gap in months.
- **Baselines are the first values seen,** so a trial that slips three times in small steps still shows the full slip.
- **Large caps are scoped to Phase 3 and pivotal device studies completing within 36 months;** small and mid caps keep every active interventional trial. Both rules live in `config.yaml`.
- **Sponsor matching is exact.** `catalyst-agent bootstrap` lists the lead-sponsor names ClinicalTrials.gov uses for each company and pre-accepts obvious matches into `sponsors.yaml` for a one-time review. Permanent fixes go in `sponsor_overrides.yaml`.
- **Rate limits are enforced per host:** one shared 8 requests/second budget across both SEC hosts (SEC's cap is 10), 1/s for ClinicalTrials.gov, 3/s for openFDA and PubMed. Filing documents never change, so they are cached on disk.
- **LLM cost is bounded.** Press releases only go to the model if they mention a catalyst keyword; each filing is read once; large runs use the Message Batches API at half price; a per-run spend cap defers the rest to the next run. Trial summaries are regenerated only when the registry record changes.
- **A source outage is not a change.** If a company's ClinicalTrials.gov fetch fails, its trials carry over from the last snapshot instead of showing as dropped.

## Setup

Requires Python 3.11+.

```bash
git clone https://github.com/jensadeghi/biotech-catalyst-agent && cd biotech-catalyst-agent
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && pip install -e .
cp .env.example .env    # then fill it in
```

`.env`:

| Variable | Needed for |
| --- | --- |
| `SEC_USER_AGENT` | SEC refuses automated requests without a name and contact address, e.g. `Jane Doe alias@example.com`. Any working alias is fine. Required: SEC refused a GitHub no-reply address |
| `ANTHROPIC_API_KEY` | Date extraction and trial summaries. Without it, run with `--no-llm` |
| `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_IDENTITY_TOKEN_FILE` | Keyless alternative to the API key (workload identity federation); the SDK uses these when no API key is set. The rule ID starts with `fdrl_` |
| `OPENFDA_API_KEY` | Optional; raises openFDA's daily limit |
| `NCBI_API_KEY` | Optional; raises PubMed's limit from 3 to 10 requests/second |

Model names, scope rules, rate limits and the spend cap are in `config.yaml`.

## Running it

```bash
catalyst-agent bootstrap                 # once: resolve tickers and write sponsors.yaml for review
catalyst-agent run                       # full run over the watchlist
catalyst-agent run --tickers PLSE,MNKD   # a subset
catalyst-agent run --no-llm              # registry, SEC and FDA only
catalyst-agent page --updates updates.yaml   # web page with stock charts; no model calls
catalyst-agent mcp                       # MCP server over stdio
pytest                                   # tests
```

The page loads its data from two files next to it, so view it through a server: `python -m http.server -d outputs/page`. Its prices are daily closes from Yahoo Finance's unofficial chart endpoint, saved when the page is built; rebuild to refresh them. `config.yaml` maps names whose watchlist entry is not their market symbol. `updates.yaml` lists news since the last full run, which the page flags on the rows it overtakes.

To use the MCP server from Claude Desktop or Claude Code, add:

```json
{"mcpServers": {"catalysts": {"command": "catalyst-agent", "args": ["mcp"], "cwd": "/path/to/biotech-catalyst-agent"}}}
```

## Scheduled runs

`.github/workflows/catalysts.yml` runs on demand (Actions → catalysts → Run workflow) and commits the new snapshot and outputs. A monthly schedule is written out in the file as a comment; uncomment it to run on the 1st of each month. Add `SEC_USER_AGENT` (and optionally `OPENFDA_API_KEY`, `NCBI_API_KEY`) under Settings → Secrets and variables → Actions.

For the LLM steps, the workflows authenticate to Anthropic without a stored key, through [workload identity federation](https://platform.claude.com/docs/en/manage-claude/workload-identity-federation): the job requests a short-lived GitHub OIDC token, and the Anthropic SDK exchanges it for an access token. Set it up once in the Claude Console under Workload identity → Connect workload → GitHub Actions, scoped to this repository, then add the IDs it shows as repository **variables** (they are identifiers, not secrets; secrets with the same names also work): `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, and optionally `ANTHROPIC_SERVICE_ACCOUNT_ID` and `ANTHROPIC_WORKSPACE_ID`. An `ANTHROPIC_API_KEY` secret still works as a fallback. `scripts/ci_llm_auth.sh` picks the method, checks it with a free API call before the run starts, and falls back to `--no-llm` if neither works.

If the keyless sign-in fails, the run's `llm_auth.log` says why. The usual causes: the rule ID is the issuer's (`fdis_`) or the rule's name instead of the rule's own ID (`fdrl_`); or the rule's subject allows only `main` while the run comes from another branch (allow any branch with the prefix `repo:<owner>/<repo>:ref:refs/heads/`). GitHub may write the subject with numeric IDs, as `repo:<owner>@<owner-id>/<repo>@<repo-id>:...`; the log prints the token's actual `sub`, so copy the prefix from there.

`.github/workflows/ci.yml` runs the tests on every push, then a real-data smoke run on eight tickers without the LLM steps. Put `[full-run]` in a commit message, or start it by hand with "full", to run the whole watchlist with the LLM steps (this is the run that costs money). A full run checks its Anthropic credentials first and stops before the pipeline starts if none work, so a missing setting never costs a long run without the LLM steps.

## Limits

- Guidance is only as current as the company's last 8-K or 6-K press release. Companies that announce only on their IR site, and private companies, are covered through the registry and FDA only.
- Primary completion plus a fixed lag is a rough readout estimate; event-driven trials and trials with long follow-up vary widely.
- Enrollment pace uses company-reported numbers; ClinicalTrials.gov shows only the target until enrollment closes.
