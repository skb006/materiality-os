#!/usr/bin/env python3
"""Three fact-development variants of the Northbridge ransomware scenario.

Shows that the engine differentiates on facts: clearly material, clearly
not material, and borderline / indeterminate — same issuer skeleton,
different loss and qualitative severity.

Run from repo root:

    uv run python demos/02_three_scenarios.py
"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from materiality_os.cli import IncidentDossier
from materiality_os.fair import simulate
from materiality_os.formatting import format_probability_pct
from materiality_os.materiality import score_materiality

_REPO = Path(__file__).resolve().parent.parent
_BASE = _REPO / "incidents" / "scenario_a.json"
_SEED = 42
_N_ITER = 10_000  # faster than CLI default for a live demo

_VERDICT_LABEL = {
    "material": "MATERIAL",
    "not_material": "NOT MATERIAL",
    "indeterminate_pending_investigation": "INDETERMINATE",
}


def _load_base() -> dict:
    return json.loads(_BASE.read_text())


def _variant_material(payload: dict) -> dict:
    """Scenario A as shipped — confirmed exfil, severe qual, large loss."""
    return deepcopy(payload)


def _variant_not_material(payload: dict) -> dict:
    """Same issuer; contained event, no exfil, low loss, mild qualitative."""
    out = deepcopy(payload)
    mi = out["materiality_inputs"]
    mi["incident"]["customers_exposed"] = 0
    mi["incident"]["business_interruption_days"] = 0.5
    mi["incident"]["incident_summary"] = (
        "Brief ransomware attempt on a non-production lab segment; "
        "isolated within hours; no confirmed exfiltration; operations "
        "unaffected beyond a half-day investigation pause."
    )
    mi["incident_disclosure_text"] = (
        "The Company identified and contained a limited ransomware attempt "
        "affecting a non-production environment. No customer data was "
        "acquired. Operations were not materially interrupted."
    )
    for factor in mi["qualitative"]["factors"].values():
        factor["severity"] = "low"
        factor["confidence"] = "high"
        factor["evidence_notes"] = (
            "No press coverage; no customer notification obligations "
            "triggered; no regulator outreach to date."
        )
    mi["regulatory_exposure"] = {
        "min": 0.0,
        "most_likely": 0.0,
        "max": 0.0,
        "confidence": 4.0,
    }
    fi = out["fair_inputs"]
    fi["threat_event_frequency"] = {
        "min": 0.2,
        "most_likely": 0.5,
        "max": 1.0,
        "confidence": 4.0,
    }
    fi["vulnerability"] = {
        "min": 0.01,
        "most_likely": 0.03,
        "max": 0.08,
        "confidence": 4.0,
    }
    fi["primary_loss_magnitude"] = {
        "min": 50_000.0,
        "most_likely": 150_000.0,
        "max": 400_000.0,
        "confidence": 4.0,
    }
    fi["secondary_loss_magnitude"] = {
        "min": 25_000.0,
        "most_likely": 75_000.0,
        "max": 200_000.0,
        "confidence": 4.0,
    }
    fi["notes"] = "Demo variant — clearly not material (contained, no exfil)."
    return out


def _variant_borderline(payload: dict) -> dict:
    """Ambiguous scope: some interruption, partial customer impact, mid qual.
    Tuned to land in the indeterminate band (between not_material and
    material cutpoints) under seed 42.
    """
    out = deepcopy(payload)
    mi = out["materiality_inputs"]
    mi["incident"]["customers_exposed"] = 800
    mi["incident"]["business_interruption_days"] = 3.0
    mi["incident"]["incident_summary"] = (
        "Unauthorized access to a customer-support CRM segment; forensic "
        "scope still open on whether contract pricing fields were copied; "
        "three days of partial call-center disruption; AG notices under review."
    )
    mi["incident_disclosure_text"] = (
        "The Company is investigating unauthorized access to a customer-"
        "support system. The scope of data potentially affected and the "
        "duration of operational impact remain under review."
    )
    for name, severity in (
        ("reputation", "moderate"),
        ("customer_vendor_relationships", "high"),
        ("competitiveness", "moderate"),
        ("litigation_regulatory", "moderate"),
    ):
        mi["qualitative"]["factors"][name]["severity"] = severity
        mi["qualitative"]["factors"][name]["confidence"] = "medium"
        mi["qualitative"]["factors"][name]["evidence_notes"] = (
            "Facts still developing; preliminary view only."
        )
    mi["regulatory_exposure"] = {
        "min": 500_000.0,
        "most_likely": 4_000_000.0,
        "max": 15_000_000.0,
        "confidence": 4.0,
    }
    fi = out["fair_inputs"]
    fi["threat_event_frequency"] = {
        "min": 1.5,
        "most_likely": 3.0,
        "max": 7.0,
        "confidence": 4.0,
    }
    fi["vulnerability"] = {
        "min": 0.08,
        "most_likely": 0.18,
        "max": 0.40,
        "confidence": 4.0,
    }
    fi["primary_loss_magnitude"] = {
        "min": 3_000_000.0,
        "most_likely": 12_000_000.0,
        "max": 40_000_000.0,
        "confidence": 4.0,
    }
    fi["secondary_loss_magnitude"] = {
        "min": 4_000_000.0,
        "most_likely": 15_000_000.0,
        "max": 50_000_000.0,
        "confidence": 4.0,
    }
    fi["notes"] = "Demo variant — borderline / investigation ongoing."
    return out


def _run(label: str, payload: dict) -> dict:
    dossier = IncidentDossier.model_validate(payload)
    fair = simulate(dossier.fair_inputs, n_iterations=_N_ITER, seed=_SEED)
    det = score_materiality(dossier.materiality_inputs, fair)
    return {
        "label": label,
        "verdict": det.verdict,
        "composite": det.score.composite,
        "p_material": det.p_material_mc,
        "ale": det.fair_ale,
    }


def main() -> None:
    base = _load_base()
    rows = [
        _run("Clearly MATERIAL", _variant_material(base)),
        _run("Clearly NOT MATERIAL", _variant_not_material(base)),
        _run("Borderline / INDETERMINATE", _variant_borderline(base)),
    ]

    print("Materiality OS — three Northbridge fact developments")
    print(f"(seed={_SEED}, n_iterations={_N_ITER:,})")
    print()
    print(f"{'Variant':<32} {'Verdict':<16} {'Composite':>10} {'P(mat)':>10} {'ALE':>14}")
    print("-" * 86)
    for r in rows:
        print(
            f"{r['label']:<32} "
            f"{_VERDICT_LABEL[r['verdict']]:<16} "
            f"{r['composite']:>10.3f} "
            f"{format_probability_pct(r['p_material']):>10} "
            f"${r['ale']:>12,.0f}"
        )
    print()
    print(
        "ATTORNEY REVIEW REQUIRED — demo outputs are drafts for discussion, "
        "not legal advice."
    )


if __name__ == "__main__":
    main()
