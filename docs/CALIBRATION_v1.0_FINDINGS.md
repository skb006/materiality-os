# Calibration findings — `default.v1` rubric (v1.0)

**Date:** 2026-05-23
**Scope:** the `default.v1` materiality rubric as shipped in v1.0.
**Status:** diagnostic / audit trail. No code changed. Remediation is tracked
as the v1.1 backlog in `MEMORY.md`; this document is the evidence behind it.

---

## Summary

Run against a corpus of six real, publicly-disclosed 8-K cybersecurity
incidents whose correct materiality outcome is known from the public record,
the v1.0 engine reproduces the ground-truth verdict in **1 of 6 cases**. The
single match is the trivial low-end case (Prudential). Every incident that was
actually material is returned as `indeterminate`, and the one genuinely
unknowable case is returned as a confident `not_material`. Notably,
**`P(material)` is 0.0% in all six** — across 50,000 Monte Carlo iterations the
composite never crosses the 0.65 threshold, even for the largest disclosed
cyber loss in SEC history.

This is not six unrelated bugs. It is one miscalibrated quantitative subscore,
manifesting through three mechanisms, plus two artifact-rendering defects and an
uncalibrated set of verdict cutpoints.

## Method

Corpus and harness live in `incidents/calibration/` and
`tests/test_calibration_corpus.py`. Each dossier is run through the real
pipeline (`simulate` → `score_materiality`) at the CLI defaults (seed 42,
50,000 iterations) and its verdict compared to the paired `.expected.json`
ground-truth sidecar. Reproduce with:

```bash
python tests/test_calibration_corpus.py
```

## The six-case result

| Case | Ground truth | Engine verdict | Composite | P(material) | Match |
|------|--------------|----------------|----------:|------------:|:-----:|
| `clorox_2023` | material | INDETERMINATE | 0.457 | 0.0% | ❌ |
| `mgm_2023` | material | INDETERMINATE | 0.500 | 0.0% | ❌ |
| `unitedhealth_2024_feb` | indeterminate | NOT MATERIAL | 0.230 | 0.0% | ❌ |
| `unitedhealth_2024_q1` | material | INDETERMINATE | 0.497 | 0.0% | ❌ |
| `prudential_2024` | not_material | NOT MATERIAL | 0.182 | 0.0% | ✅ |
| `caesars_2023` | not_material | INDETERMINATE | 0.415 | 0.0% | ◐ defensible |

Severity-distinct incidents (Caesars 0.415, Clorox 0.457, MGM 0.500) flatten
into the same indeterminate band — the engine does not discriminate by severity
in the range where determinations are actually contested.

---

## Structural problem #1 — zero-valued quant sub-weights still consume their weight

The quantitative subscore is a fixed-weight blend of four factors
(`default.py:134-137`):

| Quant factor | Weight |
|--------------|-------:|
| `ale_vs_revenue` | 0.40 |
| `regulatory_fine_exposure` | 0.25 |
| `customer_count_exposed` | 0.20 |
| `business_interruption_days` | 0.15 |

When a factor is legitimately zero for a given fact pattern, its weight is
**not** renormalized away — the zero is blended in at full weight, dragging the
subscore down. For the dominant modern incident type (operational/supply-chain
disruption with no PII exfiltration and no fine assessed), two of the four
factors are structurally zero:

- `score_regulatory_fine` returns 0.0 when the modal fine is $0
  (`scoring.py:194-209`).
- `score_customer_exposure` returns 0.0 when `customers_exposed == 0`
  (`scoring.py:177-191`).

That zeroes the combined 0.25 + 0.20 = **0.45 of the quant weight**, capping
the quant subscore at ~0.55 no matter how severe the actual harm. Clorox is the
clean demonstration: a 42-day operational shutdown scores `business_interruption`
= 1.00 but carries only the 0.15 weight, while a documented ~20% quarterly
revenue decline never enters the quant denominators at all. Observed quant
subscore ≈ 0.29 against a healthy qualitative subscore of 0.625 — the 0.50/0.50
blend drags 0.625 down to 0.457 → INDETERMINATE.

**Fix direction (v1.1 #1):** when a quant factor is structurally inapplicable,
suppress it and renormalize the remaining quant weights, rather than blending in
a zero. Validate against `clorox_2023` and `caesars_2023`.

## Structural problem #2 — ALE-vs-revenue uses an annual denominator against a quarter-sized shock

`score_ale_vs_revenue` divides loss by **annual** revenue
(`scoring.py:163-174`, the divisor is `annual_revenue_usd` at line 171), against
a SAB-99-anchored curve with breakpoints at 0.5% / 1% / 5% / 10% / 20%
(`scoring.py:121-122`). Disclosed cyber losses are typically reported as an
impact to a **quarter**, so dividing by annual revenue dilutes the ratio ~4×.

MGM is the clean demonstration: the disclosed ~$100M EBITDAR impact is ~2.5% of
a single quarter's ~$4.0B revenue — unambiguously material — but ÷ ~$15.5B
annual revenue = ~0.7%, which the curve scores at ~0.28. The headline
quantitative fact is diluted below the SAB-99 anchor purely by the choice of
denominator period, landing MGM at a dead-center composite of 0.500.

**Fix direction (v1.1 #2):** make the ALE-vs-revenue factor period-aware (e.g.,
compare a single-event/quarter loss against the relevant period's revenue, or
annualize consistently). Validate against `mgm_2023`.

## Structural problem #3 — mega-cap scale blindness

Because every quantitative factor is a ratio against issuer revenue or net
income, very large issuers are structurally hard to ever score as material. For
UnitedHealth (~$372B revenue, ~$22B net income), even an ~$870M Q1 loss is
~0.24% of revenue, and the ~$2.5–2.7B full-year impact — the largest disclosed
cyber loss on record — never lifts the composite past the indeterminate band
(Q1 snapshot composite 0.497).

The same scale blindness pushes the **Feb snapshot the wrong way**: with impact
genuinely unknown, the engine returns a *confident* `not_material` (composite
0.230) rather than `indeterminate`. So across the two snapshots the engine
tracks direction (0.230 → 0.497) but lands both verdicts wrong — over-confident
not-material when the answer was unknown, and stuck at indeterminate when the
answer was clearly material.

**Fix direction (v1.1 #3, gated on #1 and #2):** retune the quant/qual blend
(`scoring.py:91-92`) and verdict cutpoints once the structural distortions above
are removed; do not retune around them. Validate against both UnitedHealth
snapshots.

---

## Artifact-rendering defects

### A. The Item 1.05 draft renders unconditionally

`render_all` writes all four artifacts "always … regardless of verdict"
(`drafter.py:71-108`, docstring lines 81-82); `render_item_105` is called
unconditionally at `drafter.py:104`. For an **indeterminate** matter this
produces a complete *"Material Cybersecurity Incidents"* Item 1.05 filing whose
own body states that materiality has not been determined. Filing an Item 1.05 is
itself the materiality assertion, so the artifact is internally contradictory
and a real disclosure-liability footgun.

**Fix direction (v1.1 #4):** gate the Item 1.05 body on `verdict == "material"`,
or emit a prominent "NOT FOR FILING — materiality not determined" guard header
otherwise.

### B. Placeholder and zero-value leakage

- The customer-exposure sentence renders unconditionally
  (`item_105.md.j2:15`): for a non-PII incident it emits "approximately **0** of
  the Company's 10,000 customers … (**0.0%**)", which reads as a rendering bug.
- The memo header passes `inputs.memo` through verbatim
  (`render_context.py:542-544`); when a matter supplies the partner-fill marker
  `[date]` in `memo.re`, the literal `[date]` leaks into the rendered memo next
  to a real `**DATE:**` line.

**Fix direction (v1.1 #5):** suppress the customer-exposure clause when
`customers_exposed == 0`; require/normalize the memo header so `[date]` never
renders (bind `memo_re`'s date to `incident_date_long`).

---

## Uncalibrated verdict cutpoints

The verdict cutpoints — `material = 0.65`, `not_material = 0.35`
(`scoring.py:61-62`) — and the co-equal 0.50/0.50 quant/qual blend
(`scoring.py:91-92`) carry no empirical calibration. The module docstring is
candid that breakpoints are "configurable starting positions, not substantive
law" (`scoring.py:17-19`), and the blend cites Gerding's co-equal framing
(`scoring.py:77-78`, `default.py:18-19`) — a defensible *qualitative* anchor —
but the specific numeric cutpoints have no backtest behind them. A sophisticated
reviewer will press on exactly this: the product promises *defensible*
determinations, yet the threshold that converts a score into a verdict is an
uncited constant. The calibration corpus is the labeled set that should justify
(or move) these numbers.

---

## Citations

- **SEC Press Release 2024-174** (Oct 22, 2024), *SEC Charges Four Companies
  with Misleading Cyber Disclosures* — enforcement against issuers that
  misstated/downplayed the materiality and impact of cyber incidents; the
  backdrop that makes a defensible, documented determination valuable.
- **Erik Gerding**, *Disclosure of Cybersecurity Incidents Determined To Be
  Material and Other Cybersecurity Incidents*, SEC Division of Corporation
  Finance (May 21, 2024) — qualitative harm can independently support
  materiality; voluntary disclosure of non-material incidents belongs under
  Item 8.01, not Item 1.05. Source of the 0.50/0.50 co-equal blend.
- **SEC Staff Accounting Bulletin No. 99** (SAB-99, 1999) — materiality is not a
  mechanical percentage test; the ~5% quantitative reference point is a starting
  point, not dispositive, and qualitative factors can render a quantitatively
  small item material. Anchor for the ALE-vs-revenue and regulatory-fine curves
  (`scoring.py:116-139`).

## Remediation

Tracked as the prioritized v1.1 backlog in `MEMORY.md`, each item naming the
findings section above and the calibration corpus case(s) that should validate
it. When the fixes land, flip `GATING = True` in
`tests/test_calibration_corpus.py` to make the corpus the regression gate.
