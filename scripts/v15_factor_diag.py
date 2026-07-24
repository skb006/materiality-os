"""v1.5 diagnostic: factor-space dump for the full 24-case calibration corpus.

Prints Q/L/composite, BI days, customer %, applicable weights, and GT vs
engine verdict — used to validate customer-exposure desaturation and the
ops independent-support floor without flipping guardrail NMAT cases.

Run from repo root::

    python scripts/v15_factor_diag.py
"""
from __future__ import annotations

import json
from pathlib import Path

from materiality_os.cli import IncidentDossier
from materiality_os.fair import simulate
from materiality_os.materiality import score_materiality
from materiality_os.materiality.determination import (
    _build_qual_factor_scores,
    _build_quant_component_arrays,
    applicable_quant_weights,
)

SEED = 42
CORPUS = Path("incidents/calibration")

SHORT = {
    "material": "MAT",
    "not_material": "NMAT",
    "indeterminate_pending_investigation": "INDET",
}


def run_one(path: Path) -> dict:
    sidecar = CORPUS / f"{path.stem}.expected.json"
    expected = json.loads(sidecar.read_text())["expected_verdict"]
    dossier = IncidentDossier.model_validate(json.loads(path.read_text()))
    mi = dossier.materiality_inputs
    fair = simulate(dossier.fair_inputs, seed=SEED)
    det = score_materiality(mi, fair)

    qa = _build_quant_component_arrays(
        fair.samples, fair.n_iterations, mi, fair_seed=fair.seed
    )
    aw = applicable_quant_weights(mi)
    quant_comp = {k: float(v.mean()) for k, v in qa.items()}
    qs = _build_qual_factor_scores(mi.qualitative.factors)
    inc = mi.incident
    cust_ratio = (
        inc.customers_exposed / inc.total_customer_count
        if inc.total_customer_count
        else 0.0
    )

    return {
        "case": path.stem,
        "exp": expected,
        "act": det.verdict,
        "comp": det.score.composite,
        "qss": det.score.quant_subscore,
        "qls": det.score.qual_subscore,
        "bi_days": inc.business_interruption_days,
        "cust_ratio": cust_ratio,
        "s_ale": quant_comp["ale_vs_revenue"],
        "s_reg": quant_comp["regulatory_fine_exposure"],
        "s_cust": quant_comp["customer_count_exposed"],
        "s_bi": quant_comp["business_interruption_days"],
        "applic": sorted(aw.keys()),
        "aw": {k: round(v, 3) for k, v in aw.items()},
        "qual_floor": det.score.qual_support_floor_applied,
        "ops_floor": getattr(det.score, "ops_support_floor_applied", False),
        "qual": {f.value: qs[f] for f in qs},
    }


def main() -> None:
    rows = [
        run_one(p)
        for p in sorted(CORPUS.glob("*.json"))
        if not p.name.endswith(".expected.json")
    ]
    rows.sort(key=lambda r: r["comp"])
    match = sum(1 for r in rows if r["exp"] == r["act"])
    hdr = (
        f"{'case':<24}{'exp':<6}{'act':<6}{'comp':>6}{'qss':>6}{'qls':>6}"
        f"{'BI':>5}{'custR':>7}{'sCust':>6}{'sBI':>5}  flags"
    )
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        flag = "" if r["exp"] == r["act"] else " <<MISS"
        tags = []
        if "regulatory_fine_exposure" not in r["applic"]:
            tags.append("noREG")
        if "customer_count_exposed" not in r["applic"]:
            tags.append("noCUST")
        if r["qual_floor"]:
            tags.append("qFloor")
        if r["ops_floor"]:
            tags.append("opsFloor")
        print(
            f"{r['case']:<24}{SHORT[r['exp']]:<6}{SHORT[r['act']]:<6}"
            f"{r['comp']:>6.3f}{r['qss']:>6.3f}{r['qls']:>6.3f}"
            f"{r['bi_days']:>5.0f}{r['cust_ratio']:>7.3f}"
            f"{r['s_cust']:>6.2f}{r['s_bi']:>5.2f}"
            f"{flag} {' '.join(tags)}"
        )
    print()
    print(f"match rate: {match}/{len(rows)} ({100 * match / len(rows):.0f}%)")


if __name__ == "__main__":
    main()
