# v1.1 backlog

## Calibration remediation — STATUS: #1–#5 LANDED 2026-05-26 (5/6 corpus)

All five items below are implemented; the corpus runner now gates
(`GATING = True`) and reproduces **5 of 6** ground-truth verdicts. The sixth,
Caesars, is a proven order-inversion that cutpoint tuning cannot resolve and is
encoded as `KNOWN_BORDERLINE` (allowed not_material OR indeterminate, never a
false material). Full write-up: `docs/CALIBRATION_v1.1_FINDINGS.md`. The
remaining Caesars fix is a factor-level change deferred to **v1.2** (see that
doc's "Deferred to v1.2"). History of the original diagnosis is in
`docs/CALIBRATION_v1.0_FINDINGS.md`.

1. **Structural-zero renormalization.** When a quant sub-factor is legitimately
   zero (no fine assessed → `score_regulatory_fine`; no PII exfil →
   `score_customer_exposure`), suppress it and renormalize the remaining quant
   weights instead of blending in a zero at full weight. Today the
   regulatory-fine (0.25) + customer-count (0.20) slots silently cap the quant
   subscore at ~0.55 for operational incidents. See findings §"problem #1";
   weights at `default.py:134-137`. **Validate:** `clorox_2023`, `caesars_2023`
   should stop collapsing to indeterminate. (Folds in the earlier
   `default.v1.ops` idea — prefer suppress+renormalize over a separate ops
   rubric; an explicit business-interruption-revenue-loss sub-weight is a
   secondary option to evaluate, and keeping v1.0 selectable as a flagged
   variant remains open.)

2. **ALE-vs-revenue denominator fix.** `score_ale_vs_revenue` divides a
   typically quarter-sized disclosed loss by *annual* revenue
   (`scoring.py:163-174`, divisor `annual_revenue_usd` at line 171), diluting it
   ~4× below the SAB-99 curve (`scoring.py:121-122`). Make the factor
   period-aware. See findings §"problem #2". **Validate:** `mgm_2023` (~2.5% of
   a quarter must not read as ~0.7% of a year).

3. **Blend / cutpoint retune — GATED ON #1 AND #2.** Only after the structural
   distortions are removed, retune the 0.50/0.50 quant/qual blend
   (`scoring.py:91-92`) and the `material=0.65 / not_material=0.35` cutpoints
   (`scoring.py:61-62`, currently uncited constants). Do NOT retune around the
   bugs. See findings §"problem #3" and §"Uncalibrated verdict cutpoints".
   **Validate:** both `unitedhealth_2024_feb` (should be indeterminate, not a
   confident not_material) and `unitedhealth_2024_q1` (should reach material).

4. **Item 1.05 conditional rendering.** `render_all` emits a full
   "Material Cybersecurity Incidents" Item 1.05 draft regardless of verdict
   (`drafter.py:71-108`, unconditional render at line 104) — so an indeterminate
   matter produces a self-contradictory filing. Gate the Item 1.05 body on
   `verdict == "material"` or add a "NOT FOR FILING" guard header. See findings
   §"Artifact A". **Validate:** the indeterminate cases (`clorox_2023`,
   `caesars_2023`, `unitedhealth_2024_feb`).

5. **Artifact placeholder bugs.** (a) Suppress the customer-exposure clause when
   `customers_exposed == 0` — today it renders "approximately 0 of … (0.0%)"
   (`item_105.md.j2:15`). (b) Stop the literal `[date]` marker leaking from
   `memo.re` into the rendered memo (`render_context.py:542-544`); bind it to
   `incident_date_long`. See findings §"Artifact B".

## Polish (independent of calibration)

- Rename `memo.from_` to `memo_from` or add a Pydantic alias so on-disk JSON
  shows `from` not `from_`.
- Display logic: render `P(material) >= 0.999` as `> 99.9%` instead of `100.0%`.
- Add `--log-format json` flag for structured pipe-able output.

## v1.2 calibration — known regression for v1.3 target

v1.2 cutpoint retune (not_material 0.25->0.50) regressed unitedhealth_2024_feb
from MATCH (INDET under v1.1) to MISS (NMAT under v1.2). This is an
order-inversion, not a threshold error: unh_feb @ 0.318 ranks below newpark
@ 0.477, but unh_feb wants INDET and newpark wants NMAT. No not_material
cutpoint separates them -- any line that restores unh_feb to INDET drags
newpark (and halliburton, microchip) back to INDET, losing 4 rescues. Net
trade was +4/-1 plus elimination of the vfc false-MATERIAL. Real fix is v1.3
factor-curve work (customer-exposure vs qual blend), not a cutpoint move.
Direction of the miss: engine under-flags (NMAT where GT is INDET) -- a
missed investigation flag, conservative for issuer burden, not for catching
the incident.

## v1.3 calibration -- SHIPPED (qualitative independent-support floor)

v1.3 changes the blend curve, not the cutpoints: composite = max(w_q*Q +
w_l*L, floor(L)) where floor(L)=0.62 when qual subscore L>=0.60 (upper band),
else inert. Encodes Gerding 2024's holding that qualitative harm independently
supports materiality -- corrects the arithmetic-mean defect where a modest
quant subscore drags down a strong qual subscore. Cutpoints UNCHANGED
(material 0.60, not_material 0.50). Result: corpus 12/18 -> 14/18, still zero
false-MATERIAL. Lifts cencora (L=0.70) and att_snowflake (L=0.65), both
genuinely material on qualitative grounds, NMAT -> MAT; both removed from
KNOWN_BORDERLINE so the gate now hard-requires them. Structurally safe: the
most qualitatively-serious not-material case (microsoft, L=0.575) sits below
the 0.60 trigger, so the floor cannot manufacture a false-MATERIAL from the
corpus population. Bonus: retires the v1.2 unh_q1 thin-buffer constraint
(was clearing 0.60 by 0.0025; now floored to 0.625).

The original v1.3 hypothesis (temper customer-exposure by operational/
financial impact) was REJECTED: it cannot separate caesars (NMAT) from
att_snowflake (MAT), which are near-identical on quant and differ only on
qual. Four misses remain, all documented: frontier (0.539, provably blocked
-- sits just below caesars 0.541, any lift makes caesars a false-MATERIAL),
att_73m + unh_feb (qual below trigger; their INDET is quant/info-driven, not
qual -- the only catching threshold ~0.585 is an overfit, deliberately not
chased), and caesars (standing documented exception). See
docs/CALIBRATION_v1.3_FINDINGS.md.

## v1.5 calibration — SHIPPED (cust desat + ops independent-support floor)

v1.5 again changes factor curves / floors, not cutpoints (material 0.60,
not_material 0.50 unchanged). Two levers:

1. **Customer-exposure desaturation** — soft ceiling 0.70 at 100% exposure
   (was 1.0 by 50%). Fixes the caesars↔frontier order inversion enough that
   caesars lands NMAT (~0.49) and is REMOVED from KNOWN_BORDERLINE.
2. **Ops independent-support floor** — for `customers_exposed == 0`, BI≥12
   soft-floors composite to 0.51 (INDET); (BI≥14 & Q≥0.50) or (BI≥12 &
   Q≥0.60) floors to 0.62 (MAT). Modest BI reweight 0.15→0.22 (ale
   0.40→0.37, cust 0.20→0.16). Rescues krispy_kreme + sonic_automotive to
   MAT and autonation to INDET.

Corpus **17/24 → 21/24**, still **zero false-MATERIAL**. Residuals in
KNOWN_BORDERLINE: frontier, att_73m, unitedhealth_2024_feb. See
docs/CALIBRATION_v1.5_FINDINGS.md.
