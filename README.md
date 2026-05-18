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
uv sync                          # core deps
uv sync --extra demo             # + matplotlib/seaborn/jupyter for the notebook

# Run on the bundled demo incident
uv run matos demos/northbridge_scenario_c.json
```

## Demo

- `demos/01_walkthrough.ipynb` — 15-minute partner walkthrough using the
  Northbridge Industrial Holdings ransomware scenario.
- `demos/02_three_scenarios.py` — same incident with three different fact
  developments (clearly material / clearly not / borderline) showing the
  engine differentiates on facts.
- `demos/onepager.md` — 90-second summary for managing partners.

## Roadmap

- v1.0 (this release): law-firm-facing library + CLI + demo assets.
- v1.1: incident JSON schema aligned to a VERIS four-A subset for
  issuer-side tooling compatibility (vocabulary already borrowed in v1.0).
- v2.0: REST API, multi-incident dashboard, audit trail, law-firm
  white-labeling, issuer-role and auditor-role views.

## Incident schema

The CLI accepts a JSON incident file whose top-level structure borrows
VERIS' four-A vocabulary (`actor`, `action`, `asset`, `attribute`) with
legal/financial sub-fields beneath. The vocabulary is compatible with
NIST SP 800-61 incident-category language but does not structurally bind
to it. See `references/incident_schema.md` (TODO) for the full schema.

## Non-goals (v1.0)

- No FastAPI endpoints, no React UI, no database persistence beyond
  local JSON, no real SEC EDGAR integration, no authentication.
- Every draft must be reviewed by an attorney before any external use.

[^gerding]: Erik Gerding, *Disclosure of Cybersecurity Incidents
    Determined To Be Material and Other Cybersecurity Incidents* (May 21,
    2024) (statement of SEC Director of Corporation Finance).
