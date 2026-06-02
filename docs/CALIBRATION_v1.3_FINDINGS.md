# Calibration findings — `default.v1` rubric (v1.3 factor-curve work)

**Date:** 2026-06-02
**Scope:** the v1.3 factor/blend-curve change — the **qualitative
independent-support floor** (`QualSupportFloor`) — addressing the conservative
under-fires that the v1.2 cutpoint retune provably could not reach. Companion
to `CALIBRATION_v1.1_FINDINGS.md` and the v1.2 notes in the corpus test and
`scoring.py` `Thresholds` docstring; read those first for the cutpoint history.

---

## Summary

v1.2 reached **12/18** ground-truth verdicts on the 18-case corpus with zero
false-MATERIAL, and established that the remaining misses are **order
inversions** no pair of cutpoints can resolve: the under-fired material cases
interleave, in composite space, with correctly-classified not-material cases.

v1.3 changes the **blend curve** rather than the cutpoints. It adds a one term
to the composite:

```
composite = max(  w_q·Q + w_l·L ,  floor(L)  )
floor(L)  = 0.62  when  L ≥ 0.60   (else 0.0 → inert; the blend governs)
```

Result: **14/18** raw match, still **zero false-MATERIAL**, cutpoints
unchanged (material 0.60, not_material 0.50). The two cases lifted to a
correct MATERIAL verdict — **cencora** and **att_snowflake** — are both
genuinely material on qualitative grounds with modest direct loss. No
not-material case is touched.

---

## The defect: the arithmetic mean contradicts Gerding's "independent support"

The composite is a co-equal arithmetic mean of the quantitative subscore `Q`
and the qualitative subscore `L`. An arithmetic mean lets a **low** input drag
down a **high** one. So an incident with a strong qualitative case (`L` high)
but a modest loss number (`Q` low) is averaged *below* the material line —
purely because the dollar figure is small.

That is the exact failure the Gerding statement (May 21, 2024) warns against:
qualitative harm — follow-on litigation/regulatory exposure, reputational
damage, customer- and vendor-relationship deterioration — can **independently**
support a materiality determination *even when the direct loss is bounded*. A
strict mean does not encode "independently"; it encodes "averaged with."

The two clearest victims:

| case | Q | L | blend (0.5/0.5) | GT | v1.2 verdict |
|------|----|----|----|----|----|
| `cencora_2024` | 0.199 | 0.700 | 0.450 | material | not_material ✗ |
| `att_snowflake_2024` | 0.323 | 0.650 | 0.487 | material | not_material ✗ |

`cencora` (pharma PII breach with active litigation/regulatory exposure) and
`att_snowflake` (entire customer base implicated, top-band reputation and
relationship harm) are textbook qualitative-materiality incidents. Their
qualitative subscores sit in the upper band, yet the modest loss number pulls
the blend a full ordinal band below ground truth.

---

## The fix: qualitative independent-support floor

When the qualitative subscore alone reaches the **upper band** (`L ≥ 0.60`),
the composite is floored at **0.62** — at, and just above, the material
cutpoint (0.60) — regardless of how small `Q` is. Below the trigger the floor
is inert and the blend governs unchanged. The mechanism literally encodes
"independently": a strong qualitative case sets a material floor that the
quantitative overlay can raise above but cannot pull below.

### Why the anchors are principled, not fitted

- **Trigger `L ≥ 0.60`** is the upper qualitative band — solidly above the
  0.50 moderate midpoint, toward "high" (severity 0.75). It is a round,
  legally-argued anchor. Critically, across the 18-case corpus **every**
  incident whose qualitative subscore reaches 0.60 is material on the public
  record, and the most qualitatively-serious *not*-material case —
  `microsoft_2024` (Midnight Blizzard) at **L = 0.575** — sits below the
  trigger. The floor therefore **structurally cannot manufacture a
  false-MATERIAL** from the corpus population; it is one-directional and
  conservative.

- **Floor value 0.62** clears the 0.60 material cutpoint with a small,
  non-fragile buffer rather than landing a triggered case on the knife edge.

### Bonus: it retires the v1.2 binding constraint

v1.2 flagged `unitedhealth_2024_q1` clearing the material cutpoint by only
**0.0025** (composite 0.6025) — the binding constraint for any future retune,
called out in `scoring.py`. Its qualitative subscore is 0.70, so the floor now
holds it at **0.625**, a real buffer. v1.3 *removes* that landmine rather than
tuning around it.

---

## What the floor provably cannot fix (and shouldn't)

Four misses remain, all documented in `KNOWN_BORDERLINE` (the gate permits each
only verdicts at or below ground truth — never a false-MATERIAL):

- **`frontier_2024`** (material, composite 0.539 → indeterminate). Blocked by
  the same order-inversion as Caesars: frontier's composite sits **just below**
  `caesars_2023` (0.541, ground-truth not_material). Any monotone lift that
  takes frontier to material takes caesars there too — a false-MATERIAL. Its
  qualitative subscore (0.525) is below the floor trigger, so the floor cannot
  (and must not) reach it.

- **`att_73m_2024`** (indeterminate → not_material) and **`unitedhealth_2024_feb`**
  (indeterminate → not_material). Both have qualitative subscores **below** the
  trigger (0.588 and 0.200). Their indeterminate ground truth is driven by
  *quantitative / availability-of-information* uncertainty at disclosure, not by
  qualitative strength — so a qualitative floor is the wrong instrument. The
  only threshold that would catch `att_73m` is a value fitted into the
  0.0125-wide gap between `microsoft` (0.575) and `att_73m` (0.588); that is an
  overfit unworthy of a legal-exhibit rubric, and was deliberately rejected.

- **`caesars_2023`** (not_material → indeterminate). The standing single
  documented exception to the no-false-MATERIAL invariant (its indeterminate
  result is the conservative "flag for investigation" direction; the corpus
  author graded it "defensible"). Unchanged by v1.3.

---

## Implementation

- `scoring.py`: `QualSupportFloor` (frozen config: `trigger=0.60`, `floor=0.62`)
  and `qualitative_support_floor(L, cfg)`. `Thresholds` docstring updated to
  retire the unh_q1 thin-buffer note.
- `determination.py`: `score_materiality` gains a `qual_support_floor`
  parameter; the floor is applied **per Monte Carlo iteration** via
  `_floored_composite` so a floored verdict's MC mass reflects the categorical
  qualitative rule (loss-draw uncertainty does not unfloor it). The
  weight-sensitivity sweep applies the floor in both perturbation loops, so a
  qual-weight perturbation that moves the matter across the trigger is correctly
  reported as a verdict flip. `MaterialityScore.qual_support_floor_applied`
  flags when the floor is binding at the point estimate. A floor below the
  material cutpoint raises `ValueError` (loud misconfiguration).
- `default.v1` (`default.py`): the COMPOSITE FORMULA section documents the
  `max(blend, floor)` form and its Gerding grounding (legal exhibit).
- Memo template: discloses, when the floor is binding, that the composite is
  qualitative-support-driven rather than a pure blend.
- Corpus gate: `cencora` and `att_snowflake` removed from `KNOWN_BORDERLINE`
  (they now match outright); the gate hard-requires them.

The floor is configurable per matter and disabled with `QualSupportFloor(floor=0.0)`.

---

## Attorney review required — draft for discussion only

The floor is a default starting position, like every other anchor in
`default.v1`. Firms are expected to fork the rubric per engagement and document
any deviation. Nothing here is legal advice.
