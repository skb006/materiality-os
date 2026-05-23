# Calibration corpus

Six real, publicly-disclosed 8-K cybersecurity incidents whose correct
materiality outcome is known from the public record. This is the project's
**calibration corpus** — the labeled ground-truth set the v1.0 rubric never
had. It exists to (a) document v1.0's calibration gap and (b) become the
**v1.1 regression gate** once the rubric fixes land.

Each incident is two files:

| File | Role |
|------|------|
| `<case>.json` | A schema-valid `IncidentDossier`, runnable via `matos --incident`. Carries real tickers; anonymize only at the published-teardown layer, never here. |
| `<case>.expected.json` | Ground truth: `expected_verdict`, the company's `actual_filing`, `public_sources` (citations), and a one-paragraph `rationale`. |

The dossiers are kept schema-pure (the `IncidentDossier` model is
`extra="forbid"`), so ground truth lives in the sidecar, not inside the
dossier.

## The corpus

| Case | Issuer | Ground truth | Why it's in the corpus |
|------|--------|--------------|------------------------|
| `clorox_2023` | Clorox (Aug 2023) | material | Anchor: clearly-material operational incident, no PII breach, no fine. |
| `mgm_2023` | MGM Resorts (Sep 2023) | material | Quarter-sized loss (~2.5% of quarterly revenue); filed 7.01. |
| `unitedhealth_2024_feb` | UnitedHealth / Change Healthcare (Feb snapshot) | indeterminate_pending_investigation | Day-one, impact genuinely unknown. |
| `unitedhealth_2024_q1` | UnitedHealth / Change Healthcare (Q1 snapshot) | material | Largest disclosed cyber loss on record. Pair with the Feb snapshot to test evolving-determination tracking. |
| `prudential_2024` | Prudential (Feb 2024) | not_material | Low-end anchor; company stated not reasonably likely to be material. |
| `caesars_2023` | Caesars (Sep 2023) | not_material | Severity-contrast pair to MGM (same attacker, far smaller impact); closest-to-borderline. |

## Running it

```bash
# Emit the verdict match-rate table directly:
python tests/test_calibration_corpus.py

# Or within the suite (stdout is captured by default, so use -s to see it):
pytest -s tests/test_calibration_corpus.py
```

`tests/test_calibration_corpus.py` is **non-gating today** (`GATING = False`):
it asserts only that every dossier loads and runs, and prints the table. v1.0
matches **1 of 6** (only `prudential_2024`). The five misses are diagnosed in
`docs/CALIBRATION_v1.0_FINDINGS.md`.

## Turning it into the v1.1 gate

After the rubric fixes land (see the v1.1 backlog in `MEMORY.md`), set
`GATING = True` in `tests/test_calibration_corpus.py`. The suite will then fail
unless the engine reproduces all six ground-truth verdicts. Each fix in the
backlog names the corpus case(s) that should validate it.

## Provenance & ethics

Dossier values were reconstructed from public filings and coverage; every
non-verbatim assumption is recorded in the sidecar `rationale` and the
companion build notes. Per engagement convention, real tickers stay in these
source fixtures and anonymization happens only at any external/published
teardown layer.
