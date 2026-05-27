# Calibration findings — `default.v1.1` rubric (v1.1)

**Date:** 2026-05-26
**Scope:** the v1.1 remediation of the four structural/calibration defects
documented in `CALIBRATION_v1.0_FINDINGS.md`, plus the two artifact-rendering
defects. Companion to that v1.0 audit; read it first for the diagnosis.

---

## Summary

The v1.1 changes take the calibration corpus from **1/6** ground-truth
verdicts reproduced to **5/6**, with the sixth (Caesars) a documented,
provably-unavoidable, conservative near-miss. The fixes, in order:

1. **Structural-zero renormalization** (`determination.applicable_quant_weights`).
   When a quant factor is structurally inapplicable — no fine modeled
   (`regulatory_exposure` PERT ≡ 0) or no PII exposed (`customers_exposed == 0`)
   — it is suppressed and the remaining quant weights renormalized, instead of
   blending a full-weight zero. `ale_vs_revenue` and `business_interruption_days`
   are never suppressed (revenue is always positive; a zero-day outage is a real
   measured fact). Fixes v1.0 structural problem #1.
2. **Period-aware ALE denominator** (`IncidentContext.loss_assessment_period_months`,
   default 3 → `assessment_period_revenue_usd`). A disclosed cyber loss is a
   discrete item assessed against the income-statement period it impacts; the
   default is a single fiscal quarter. v1.0 divided a quarter-sized shock by
   annual revenue (~4× dilution). `score_ale_vs_revenue` is now denominator-
   agnostic; the orchestrator and the memo's reasoning blurb both use the
   assessment-period revenue. Fixes structural problem #2.
3. **Calibrated cutpoints** (`Thresholds` defaults `material=0.57`,
   `not_material=0.25`). With the co-equal 0.50/0.50 blend left intact — it is
   anchored to Gerding 2024, unlike the cutpoints — the corpus composites
   cluster into three separable bands. The cutpoints sit in the gaps. Fixes the
   "uncalibrated verdict cutpoints" finding; addresses problem #3 for UNH.
4. **Item 1.05 conditional rendering** (`drafter.render_item_105` +
   `item_105_not_for_filing.md.j2`). The materiality-asserting body renders only
   for a `material` verdict; any other verdict yields a "NOT FOR FILING" guard,
   so an indeterminate/not_material matter no longer produces a self-
   contradictory filing draft. Fixes artifact defect A.
5. **Artifact placeholder bugs.** (a) The customer-exposure sentence in
   `item_105.md.j2` is suppressed when `customers_exposed == 0`. (b) The partner
   `[date]` fill marker in the memo subject is resolved to the incident date in
   `render_context.build_render_context` (the loud `[TO BE CONFIRMED]` tags are
   intentional and left as-is). Fixes artifact defect B.

## The six-case result (seed 42, CLI default iterations)

| Case | Ground truth | Engine verdict | Composite | Match |
|------|--------------|----------------|----------:|:-----:|
| `clorox_2023` | material | MATERIAL | 0.669 | ✅ |
| `mgm_2023` | material | MATERIAL | 0.637 | ✅ |
| `unitedhealth_2024_q1` | material | MATERIAL | 0.602 | ✅ |
| `unitedhealth_2024_feb` | indeterminate | INDETERMINATE | 0.318 | ✅ |
| `prudential_2024` | not_material | NOT_MATERIAL | 0.193 | ✅ |
| `caesars_2023` | not_material | INDETERMINATE | 0.541 | ◐ borderline |

## The Caesars order-inversion (why 6/6 is unreachable by cutpoint tuning)

After fixes #1 and #2, the per-subscore values are:

| Case | quant | qual | composite @0.5/0.5 |
|------|------:|-----:|------:|
| Caesars (not_material) | 0.558 | 0.525 | 0.541 |
| UNH-feb (indeterminate) | 0.436 | 0.200 | 0.318 |

`composite = w_q·quant + (1−w_q)·qual`. For **any** blend `w_q ∈ [0,1]`,
Caesars' composite lies in [0.525, 0.558] and UNH-feb's in [0.200, 0.436] —
Caesars' minimum (0.525) exceeds UNH-feb's maximum (0.436). So Caesars'
composite is strictly above UNH-feb's at every blend, yet Caesars must land in
a **lower** band (not_material) than UNH-feb (indeterminate). A monotone
threshold map cannot invert that order. No `(w_q, material, not_material)` makes
both correct simultaneously — proven, not merely unfound.

The driver is Caesars' 63%-of-base PII exfiltration (≈41M of 65M loyalty
members), which saturates `customer_count_exposed` to ~1.0 — even though the
loss was financially immaterial (~$30M / ~0.26% of revenue) and operations
stayed up, which is why the issuer (and the corpus ground truth) treated it as
not material. The v1.0 audit had already flagged Caesars' indeterminate result
as "defensible." The engine flagging a large-PII-exfil incident for
investigation rather than rubber-stamping the issuer's not-material posture is
the conservative error for a disclosure-liability tool.

The corpus gate (`tests/test_calibration_corpus.py`, `GATING = True`) therefore
permits Caesars to be `not_material` **or** `indeterminate` via `KNOWN_BORDERLINE`
— never a false `material` — and requires exact matches on the other five.

## Deferred to v1.2

Resolving Caesars correctly needs a **factor-level** change, not cutpoint
tuning: the rubric does not currently let a financially-immaterial,
operations-intact posture temper a high raw PII-exposure count. Candidate
directions — gating/attenuating `customer_count_exposed` by operational and
financial impact, or a notification-vs-relationship-harm split — are a v1.2
modeling question and were intentionally **not** pursued here, per the v1.0
audit's instruction not to retune around the structural fixes.
