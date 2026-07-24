# Materiality OS — 90-second partner summary

**ATTORNEY REVIEW REQUIRED.** Every artifact is a draft for counsel discussion. Nothing here is legal advice.

## The problem

A public company suffers a cybersecurity incident. SEC Form 8-K Item 1.05 requires disclosure of a *material* cyber incident within **four business days** of the materiality determination. Counsel must reach a **defensible** call — quantitative and qualitative — and leave a board-ready record. Guesswork and opaque AI are not acceptable to this audience.

## What Materiality OS does

From one incident dossier JSON it produces, **deterministically** (seeded FAIR Monte Carlo, no LLM in the decision loop):

1. **Materiality memo** — Basic / Gerding-factor reasoning for the disclosure committee  
2. **FAIR loss quantification** — ALE, VaR95/99, MC verdict probabilities  
3. **Item 1.05 8-K draft** (gated: full body only when verdict is material)  
4. **Item 8.01 alternative** — Gerding voluntary-disclosure path  

## Why partners should care

- **Defensible, not decisive** — the tool documents the call; counsel makes it  
- **Reproducible** — same seed + same inputs → bit-identical numbers and drafts  
- **Calibrated** — gated against an 18-case public 8-K corpus (zero false-MATERIAL posture)  
- **Counsel-ready artifacts** — memo + filing drafts in minutes, not overnight  

## How to run (15-minute walkthrough)

```bash
uv sync
uv run matos --incident incidents/scenario_a.json
# → outputs/NBR-2026-03-14/{materiality_memo,item_105_draft,item_801_alternative_draft,render_context}.md|json
```

Partner demos:

```bash
# Interactive notebook (Northbridge Scenario A)
uv sync --extra demo
uv run jupyter notebook demos/01_walkthrough.ipynb

# Three fact variants side-by-side (material / not / borderline)
uv run python demos/02_three_scenarios.py
```

## One sentence

Materiality OS makes the Item 1.05 call *defensible* — FAIR quantification, Gerding qualitative factors, and filing drafts from a single dossier, under a four-day clock.
