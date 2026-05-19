# scenario_b_clorox.json — build notes & assumptions

Companion to `incidents/scenario_b_clorox.json`. Records every value that was
**assumed** rather than supplied verbatim, and the mapping decisions made to fit
the public Clorox August 2023 8-K incident into the existing `IncidentDossier`
schema. No schema, model, template, or test was changed; this fixture validates
against the unmodified `IncidentDossier` Pydantic model.

The dossier carries **real Clorox values** (ticker `CLX`, "The Clorox Company").
Per the engagement convention, anonymization happens at the output/teardown
layer, not in this source fixture.

## Identity / financials (supplied verbatim)
- ticker `CLX`, entity `The Clorox Company`, incident_date `2023-08-11`
  → `incident_id` derives to `CLX-2023-08-11` via the `@computed_field` (not stored).
- `annual_revenue_usd = 7_400_000_000` (pre-incident TTM ~FY23).
- `net_income_usd = 700_000_000` (FY23, approx).
- `business_interruption_days = 42` (Aug 11 detection → ~late-Sept normalized
  order processing). NB: the BI scoring curve saturates at 30 days, so 42 maps
  to a score of 1.0 — anything ≥30 is treated identically by the rubric.

## Assumptions / TODOs

- **`total_customer_count = 10_000` — ILLUSTRATIVE, NON-SCORING.**
  // TODO: confirm a real denominator if ever needed for the memo prose.
  Required field (`gt=0`); the spec only fixed `customers_exposed = 0`
  (no consumer PII breach). Because exposed = 0, the customer-exposure subscore
  is `0` regardless of this denominator, so the value does not affect the score.
  Chosen as a round, clearly-illustrative count of direct trade/retail accounts.
  Renders in the memo only as "0 of ~10,000 exposed (0.0%)".

- **`customers_exposed = 0` — deliberate, do not inflate.**
  The Clorox incident was an operational / supply-chain disruption, not a data
  exfiltration. Clorox publicly disclosed no indication of consumer PII
  acquisition. Zeroing this is a factual position, not a data gap.

- **`regulatory_exposure = PERT(0, 0, 0)` — documented zero-exposure position.**
  Per the model docstring, counsel with no current view passes an explicit
  `PERT(0,0,0)` rather than omitting the field. No formal regulatory fine was
  assessed at incident time (pre-Gerding-era enforcement context).

- **Memo header (`to` / `from_` / `re`).**
  // TODO: replace with the real engagement header per matter.
  `to` adapted to Clorox (`[GC, The Clorox Company]`); `from_` and the `re`
  partner-fill `[date]` marker mirror scenario_a's convention verbatim.

- **`incident_disclosure_text` — 8-K voice, faithful paraphrase.**
  // TODO: replace with the verbatim filed 8-K Item 8.01 text before any real
  filing use. Written in 8-K voice and supplied so the Item 1.05 draft renders
  without a sentence-final `[TO BE CONFIRMED]` marker (mirrors scenario_a, which
  also supplies this field). Tracks the substance of Clorox's Aug 14, 2023 8-K:
  unauthorized activity detected, systems taken offline, manual workarounds to
  keep servicing customers, no indication of consumer-PII acquisition.

## FAIR mapping decision (single realized event)

The spec frames the loss as ONE distribution (min ~$35M / most-likely ~$49M /
max ~$200M) with **loss-event frequency 1.0** ("the incident has already
occurred — single event, not annualized"). The schema, however, has no
`lef`/`min_loss`/`max_loss` fields — it uses the four FAIR PERTs and computes
`loss = (TEF × Vuln) × (PLM + SLM)` per iteration. Translation:

- `threat_event_frequency = PERT(1, 1, 1)` and `vulnerability = PERT(1, 1, 1)`
  → degenerate, so `LEF = TEF × Vuln = 1.0` deterministically. This is the
  standard FAIR way to model a known-occurred single event: collapse the
  frequency side to certainty.
- `primary_loss_magnitude = PERT(35M, 49M, 200M)` — carries the full disclosed
  loss range. The mode ($49M) and lower half are the disclosed direct
  incremental costs (Feb 2024 10-Q); the upper tail ($200M) folds in the
  revenue-decline impact (20% Q1 decline × ~$1.4B Q1 sales ≈ $280M revenue
  effect, haircut to ~$200M for partial recovery and gross-margin reality).
- `secondary_loss_magnitude = PERT(0, 0, 0)` — held at zero because
  regulatory/litigation/fine exposure is captured separately (the
  `regulatory_exposure` PERT and the `litigation_regulatory` qualitative
  factor), avoiding double-counting.
- All PERT `confidence` (lambda) = 4.0 — the classical Beta-PERT shape, same as
  scenario_a.

  // TODO (alternative split, not used): a FAIR-purist split would be
  PLM = PERT(35M, 49M, 80M) for direct costs and SLM = PERT(0, 0, 120M) for the
  revenue-decline tail (same total min/most-likely/max). Rejected here because
  it (a) invents two breakpoints not in the spec, and (b) changes the loss
  distribution shape (sum-of-two-PERTs ≠ single PERT), which would shift the
  composite away from the value reported to and approved by the requester.

## Engine defaults (not dossier fields, not stored in the JSON)
- `iterations = 50_000` — the engine/CLI default used automatically by
  `simulate()` when the CLI calls it with no `n_iterations`.
- `seed = 42` — the CLI `--seed` default. (Tests use 10_000 iters; the CLI uses
  50_000 — criterion 3/4 runs the CLI, so 50_000 applies.)

## Expected vs. observed (recorded honestly)
The spec's expected band was composite ∈ [0.72, 0.85], P(material) ≥ 0.95,
verdict `material`. With the exact values above, the engine returns a markedly
lower composite and a `indeterminate_pending_investigation` verdict. This is a
structural property of the Clorox fact pattern, not a tuning artifact:
`customers_exposed = 0` zeros the 0.20 customer-exposure quant weight,
`regulatory_fine = 0` zeros the 0.25 regulatory-fine quant weight, and an
ALE ≈ 1% of $7.4B revenue yields a low ALE-vs-revenue score. Per the spec's
instruction, inputs were NOT adjusted to force the expected band. See the run
report / `outputs/CLX-2023-08-11/` for the observed figures.
