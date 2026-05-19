# IncidentDossier JSON schema (v1.0)

The `--incident` flag of `matos` takes a single JSON file whose top-level
shape is the `IncidentDossier` wrapper defined in
`materiality_os.cli`. All fields are required unless marked *(default)*.

## Top level — `IncidentDossier`

| Field | Type | Constraint |
|---|---|---|
| `materiality_inputs` | object | `MaterialityInputs` (rubric inputs) |
| `fair_inputs` | object | `FAIRInputs` (loss-magnitude PERTs) |

Extra keys at any level are rejected (`extra="forbid"`).

## `materiality_inputs` — `MaterialityInputs`

| Field | Type | Constraint |
|---|---|---|
| `memo` | object *(default)* | `MemoMetadata`; defaults to bold `[TO BE CONFIRMED]` placeholders |
| `incident` | object | `IncidentContext` |
| `qualitative` | object | `QualitativeFactors` |
| `regulatory_exposure` | object | `PERTEstimate` (USD); pass `{min:0, most_likely:0, max:0}` for a documented zero position |
| `user_role` | string *(default `"law_firm"`)* | one of `law_firm` / `issuer` / `auditor` (v1.0 ignores non-`law_firm`) |
| `incident_disclosure_text` | string \| null *(default null)* | 8-K-voice rewrite of `incident.incident_summary`; when null, the 8-K draft uses the raw summary with a `[TO BE CONFIRMED]` marker |

## `materiality_inputs.memo` — `MemoMetadata`

| Field | Type | Constraint |
|---|---|---|
| `to` | string *(default `**[TO BE CONFIRMED]**`)* | memo recipient |
| `from_` | string *(default `**[TO BE CONFIRMED]**`)* | memo author (trailing underscore avoids Python reserved word) |
| `re` | string *(default `**[TO BE CONFIRMED]**`)* | subject line |

## `materiality_inputs.incident` — `IncidentContext`

| Field | Type | Constraint |
|---|---|---|
| `entity_name` | string | length ≥ 1; issuer legal name |
| `ticker` | string | length ≥ 1; first 3 chars (right-padded with `X`) seed the `incident_id` prefix |
| `annual_revenue_usd` | number | > 0; denominator for ALE-vs-revenue |
| `net_income_usd` | number | signed; denominator for regulatory-fine ratio (engine uses `abs()`) |
| `total_customer_count` | integer | > 0 |
| `customers_exposed` | integer | ≥ 0 and ≤ `total_customer_count` |
| `business_interruption_days` | number | ≥ 0; fractional values accepted |
| `incident_summary` | string | length ≥ 20; renders verbatim in the memo |
| `incident_date` | string | ISO date (`YYYY-MM-DD`); supplies the `incident_id` suffix |

`incident_id` is a computed field of the form `<3-char-prefix>-<YYYY-MM-DD>` and must not be written into the JSON.

## `materiality_inputs.qualitative` — `QualitativeFactors`

| Field | Type | Constraint |
|---|---|---|
| `factors` | object | map keyed by `GerdingFactor`; all four keys required |

Required `GerdingFactor` keys (StrEnum values): `reputation`, `customer_vendor_relationships`, `competitiveness`, `litigation_regulatory`.

## `materiality_inputs.qualitative.factors[<GerdingFactor>]` — `QualitativeFactor`

| Field | Type | Constraint |
|---|---|---|
| `severity` | string | one of `none` / `low` / `moderate` / `high` / `severe` |
| `evidence_notes` | string | length ≥ 20; renders verbatim in the memo |
| `confidence` | string | one of `low` / `medium` / `high` (any `low` aggregates the matter confidence to `low`) |

## `materiality_inputs.regulatory_exposure` — `PERTEstimate`

| Field | Type | Constraint |
|---|---|---|
| `min` | number | ≥ 0 |
| `most_likely` | number | ≥ 0 and ≥ `min` |
| `max` | number | ≥ 0 and ≥ `most_likely` |
| `confidence` | number *(default `4.0`)* | PERT lambda; `[1.0, 20.0]` |

## `fair_inputs` — `FAIRInputs`

| Field | Type | Constraint |
|---|---|---|
| `threat_event_frequency` | object | `PERTEstimate`; attempts per year |
| `vulnerability` | object | `PERTEstimate`; all three points must lie in `[0, 1]` |
| `primary_loss_magnitude` | object | `PERTEstimate`; direct loss per event (USD) |
| `secondary_loss_magnitude` | object | `PERTEstimate`; secondary loss per event (USD) |
| `notes` | string \| null *(default null)* | free-form provenance |

Each `PERTEstimate` sub-object uses the schema above.

## Cross-references

- Worked example: `incidents/scenario_a.json` (Northbridge Industrial Holdings, Scenario A — material).
- Conftest fixture parity: `tests/conftest.py::scenario_a_inputs` and `::scenario_a_fair_inputs` are the source of truth for the example; the JSON file mirrors them and `tests/test_cli.py::test_scenario_a_json_matches_conftest_*` asserts parity.
- Pydantic source: `src/materiality_os/materiality/inputs.py`, `src/materiality_os/fair/inputs.py`, `src/materiality_os/fair/pert.py`, `src/materiality_os/cli.py` (wrapper).
