# Materiality OS

A Python library and CLI for US securities counsel evaluating whether a
client's cybersecurity incident is *material* under SEC Form 8-K Item 1.05,
and for drafting the associated disclosure.

> **ATTORNEY REVIEW REQUIRED.** Every artifact produced by this tool is a
> draft for discussion among counsel. Nothing here is legal advice.

## Who this is for

Securities lawyers at Am Law 200 firms advising public-company clients on
cyber-incident disclosure under the SEC's July 2023 final rule (effective
December 2023) requiring Item 1.05 disclosure of material cybersecurity
incidents within four business days of a materiality determination.

## What it does

- Models incident loss exposure with a **FAIR (Factor Analysis of
  Information Risk) Monte Carlo** engine — PERT-distributed inputs,
  configurable seed, ALE / VaR95 / VaR99 / percentile outputs.
- Produces a **materiality determination** combining quantitative factors
  (revenue at risk, regulatory exposure, customer count exposed,
  business-interruption duration) and the qualitative factors articulated
  by SEC Director of Corporation Finance Erik Gerding in his May 21, 2024
  statement[^gerding]: likelihood of litigation/regulatory action,
  customer/vendor relationship harm, reputational harm, competitive harm.
- Renders the determination as a board/counsel-facing memo, and drafts
  the corresponding **Item 1.05 8-K** (or **Item 8.01** alternative for
  not-yet-material disclosures).

## Quickstart

```bash
# Install (uv recommended)
git clone <repo> materiality-os && cd materiality-os
uv sync

# Run on the bundled Northbridge Scenario A incident dossier
uv run matos --incident incidents/scenario_a.json
```

Produces four files in `outputs/NBR-2026-03-14/`: a board-facing materiality memo, an Item 1.05 8-K draft, an Item 8.01 voluntary-disclosure alternative, and a `render_context.json` snapshot for audit reproducibility.

### Counsel workbench (web UI)

```bash
uv sync --extra web
uv run matos-web
# open http://127.0.0.1:8000
```

Load a bundled calibration dossier (or paste JSON), run the deterministic
engine, and inspect the memo / Item 1.05 / Item 8.01 drafts in the browser.

The CLI writes four files to `outputs/<incident-id>/`:

| File | Audience |
|------|----------|
| `materiality_memo.md` | Internal counsel / disclosure committee |
| `item_105_draft.md` | Public 8-K Item 1.05 filing draft |
| `item_801_alternative_draft.md` | 8-K Item 8.01 voluntary-disclosure alternative |
| `render_context.json` | Frozen snapshot for reproducibility audit |

CLI flags (all three):

| Flag | Default | Purpose |
|------|---------|---------|
| `--incident` | required | Path to an IncidentDossier JSON file |
| `--output-dir` | `./outputs` | Parent directory for the `<incident-id>/` folder |
| `--seed` | `42` | FAIR Monte Carlo seed — same seed + same inputs is bit-identical |

## Incident dossier format

The `--incident` flag takes a single JSON file bundling both halves of
the engine input — the rubric inputs (`materiality_inputs`) and the
loss-magnitude PERT estimates (`fair_inputs`). See
`references/incident_schema.md` for the full field-by-field schema, and
`incidents/scenario_a.json` for a worked example matching the
Northbridge Industrial Holdings fixture used in the test suite.

## Roadmap

- **v1.0 (this release)**: law-firm-facing library + CLI, FAIR Monte
  Carlo engine, default.v1 rubric, four-file draft pack, single bundled
  Northbridge dossier.
- **v1.1 (partner demos — shipped under `demos/`)**:
  - `demos/01_walkthrough.ipynb` — 15-minute partner walkthrough using
    the Northbridge ransomware scenario.
  - `demos/02_three_scenarios.py` — same incident with three different
    fact developments (clearly material / clearly not / borderline)
    showing the engine differentiates on facts.
  - `demos/onepager.md` — 90-second summary for managing partners.
- **v1.1 (planned, cont.)**: incident JSON schema aligned to a VERIS
  four-A subset for issuer-side tooling compatibility (vocabulary
  already borrowed in v1.0).
- **v2.0 (planned)**: REST API, multi-incident dashboard, audit trail,
  law-firm white-labeling, issuer-role and auditor-role views.

## Non-goals (v1.0)

- No multi-tenant SaaS, no database persistence beyond local JSON, no real
  SEC EDGAR integration, no authentication. The optional ``web`` extra
  serves a local counsel workbench (FastAPI) for demos — not a hosted product.
- Every draft must be reviewed by an attorney before any external use.

[^gerding]: Erik Gerding, *Disclosure of Cybersecurity Incidents
    Determined To Be Material and Other Cybersecurity Incidents* (May 21,
    2024) (statement of SEC Director of Corporation Finance).
