# Calibration findings — v1.5 ops / customer-exposure factor work

**Date:** 2026-07-24
**Scope:** desaturate the customer-exposure score curve; add an operational
independent-support floor for zero-PII multi-week BI; modest BI reweight
within `QUANT_WEIGHTS`. Cutpoints **unchanged** (material 0.60,
not_material 0.50).

## Changes

1. **Customer-exposure desaturation.** Breakpoints now extend to 100% with
   a soft ceiling of **0.70** (was saturating at 1.0 by 50%). PII headcount
   fraction alone can no longer dominate the quant subscore; relationship
   and litigation harm remain on the qualitative side (Gerding 2024).
2. **Ops independent-support floor** (`OpsSupportFloor`). When
   `customers_exposed == 0`:
   - BI ≥ 12 → soft floor **0.51** (clears not_material → INDET)
   - (BI ≥ 14 & Q ≥ 0.50) **or** (BI ≥ 12 & Q ≥ 0.60) → material floor
     **0.62**
   - Inert when any customer PII was exposed
3. **Quant reweight.** ALE 0.40→0.37, cust 0.20→0.16, BI 0.15→0.22
   (regulatory unchanged at 0.25). Funds duration signal for zero-PII ops
   after applicable-quant renorm.

## Corpus outcome (24 cases)

| metric | v1.4 | v1.5 |
|--------|------|------|
| raw match | 17/24 (71%) | **21/24 (88%)** |
| false-MATERIAL | 0 | **0** |

### Rescued

| case | GT | was | now | driver |
|------|----|-----|-----|--------|
| `caesars_2023` | NMAT | INDET | **NMAT** | cust desat (comp ~0.49) |
| `krispy_kreme_2024` | MAT | INDET | **MAT** | ops floor (BI=12, Q≥0.60) |
| `sonic_automotive_2024` | MAT | NMAT | **MAT** | ops floor (BI=20) |
| `autonation_2024` | INDET | NMAT | **INDET** | ops soft floor (BI=14, Q&lt;0.50) |

### Guardrails (still NMAT / MAT as required)

- NMAT: microsoft, newpark, dicks, dropbox_sign, caesars
- MAT: mgm, unfi, clorox, unitedhealth_q1, cencora, att_snowflake

### Residual `KNOWN_BORDERLINE` (3)

| case | GT | engine | note |
|------|----|--------|------|
| `frontier_2024` | MAT | INDET | still near caesars band; lift risks false-MATERIAL |
| `att_73m_2024` | INDET | NMAT | qual below floors; info-driven INDET |
| `unitedhealth_2024_feb` | INDET | NMAT | same family |

## Non-goals / deferred

- No cutpoint retune
- No LLM in the decision loop
- frontier / att_73m / unh_feb remain explicit residuals for a later pass
  (likely richer availability-of-information / competitive-position signals)
