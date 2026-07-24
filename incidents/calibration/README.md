# Calibration corpus

Real, publicly-disclosed cybersecurity incidents whose materiality outcome
is known from the public record. This is the project's **calibration
corpus** — the labeled ground-truth set used as a regression gate for the
`default.v1` rubric.

Each incident is two files:

| File | Role |
|------|------|
| `<case>.json` | A schema-valid `IncidentDossier`, runnable via `matos --incident`. Carries real tickers; anonymize only at the published-teardown layer, never here. |
| `<case>.expected.json` | Ground truth: `expected_verdict`, the company's `actual_filing`, `public_sources` (citations), and a one-paragraph `rationale`. |

The dossiers are kept schema-pure (the `IncidentDossier` model is
`extra="forbid"`), so ground truth lives in the sidecar, not inside the
dossier.

## Corpus size

**24 cases** (18 through v1.3 + 6 added in the v1.4 expansion).

### Original / v1.2–v1.3 set (18)

| Case | Issuer | Ground truth |
|------|--------|--------------|
| `clorox_2023` | Clorox | material |
| `mgm_2023` | MGM Resorts | material |
| `unitedhealth_2024_feb` | UnitedHealth / Change (day-one) | indeterminate |
| `unitedhealth_2024_q1` | UnitedHealth / Change (Q1) | material |
| `prudential_2024` | Prudential | not_material |
| `caesars_2023` | Caesars | not_material |
| `amex_2024` | American Express | not_material |
| `att_73m_2024` | AT&T (73M) | indeterminate |
| `att_snowflake_2024` | AT&T (Snowflake) | material |
| `cencora_2024` | Cencora | material |
| `frontier_2024` | Frontier | material |
| `halliburton_2024` | Halliburton | not_material |
| `hpe_2023` | HPE | not_material |
| `loandepot_2024` | loanDepot | material |
| `microchip_2024` | Microchip | not_material |
| `microsoft_2024` | Microsoft | not_material |
| `newpark_2024` | Newpark | not_material |
| `vfc_2023` | VF Corp | indeterminate |

### v1.4 expansion (6)

| Case | Issuer | Ground truth | Why added |
|------|--------|--------------|-----------|
| `krispy_kreme_2024` | Krispy Kreme (DNUT) | material | Item 1.05 ops outage; quantified ~$14M hit; no PII |
| `sonic_automotive_2024` | Sonic Automotive (SAH) | material | CDK vendor cluster; 8.01→1.05 escalation; ~$0.64 EPS |
| `unfi_2025` | United Natural Foods | material | Grocery distribution outage; $350–400M sales impact |
| `dicks_2024` | Dick's Sporting Goods | not_material | Post-Gerding Item 8.01 express not-material |
| `dropbox_sign_2024` | Dropbox (Sign) | not_material | Early 1.05 anti-pattern; company said not material |
| `autonation_2024` | AutoNation | indeterminate | CDK 8.01-only peer to Sonic (no 1.05 escalation) |

## Running it

```bash
python tests/test_calibration_corpus.py
# or
pytest -s tests/test_calibration_corpus.py
```

`GATING = True`: every case must match ground truth, except entries in
`KNOWN_BORDERLINE` (allowed only at-or-below GT; never false-MATERIAL).

v1.5 factor work (cust desaturation + ops floor): raw match **21/24**.
Residual borderline under-fires: `frontier_2024`, `att_73m_2024`,
`unitedhealth_2024_feb`. Still **zero false-MATERIAL**. See
`docs/CALIBRATION_v1.5_FINDINGS.md`.

## Provenance & ethics

Dossier values were reconstructed from public filings and coverage; every
non-verbatim assumption is recorded in the sidecar `rationale`. Real tickers
stay in these source fixtures; anonymization happens only at any
external/published teardown layer.
