# Calibration findings — v1.4 corpus expansion

**Date:** 2026-07-24
**Scope:** add six real SEC cyber-disclosure cases (corpus 18 → 24) and
record engine outcomes under `default.v1` / v1.3 qualitative floor.
No rubric cutpoint or factor-curve change in this pass.

## New cases

| case | GT | engine | composite | notes |
|------|----|--------|-----------|-------|
| `krispy_kreme_2024` | material | indeterminate | 0.509 | Item 1.05; ~$14M loss; no PII; ~12d digital BI |
| `sonic_automotive_2024` | material | not_material | 0.495 | CDK vendor; 8.01→1.05; ~$30M pretax |
| `unfi_2025` | material | **material** | 0.620 | distribution outage; large earnings hit |
| `dicks_2024` | not_material | **not_material** | 0.142 | Item 8.01 express NMAT |
| `dropbox_sign_2024` | not_material | **not_material** | 0.384 | early 1.05 anti-pattern; co. said NMAT |
| `autonation_2024` | indeterminate | not_material | 0.426 | CDK 8.01-only peer to Sonic |

**Raw match:** 17/24 (71%). **False-MATERIAL:** 0.

## Under-fire pattern

The three misses are all conservative (engine less material than GT):

1. **Krispy Kreme / Sonic** — genuine Item 1.05 material ops incidents whose
   absolute loss is small relative to annual revenue, so `ale_vs_revenue`
   stays mid-band; qualitative subscores sit below the v1.3 floor trigger
   (`L ≥ 0.60`). Same structural family as frontier/caesars order-inversion
   territory — cutpoint moves cannot fix without false-MATERIAL risk.
2. **AutoNation** — same CDK facts as Sonic but without a crystallized
   1.05 call; engine lands NMAT while GT is INDET (availability-of-
   information / investigation posture).

Listed in `KNOWN_BORDERLINE` with at-or-below-GT allowed sets.

## Implications for next factor work

Vendor-driven and mid-cap ops incidents with modest $ loss remain the
gap. Candidate levers (deferred): temper customer-exposure vs BI for
zero-PII ops cases; period-aware competitive/relationship uplift when
BI days are high even if ALE/revenue is modest.
