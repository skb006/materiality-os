"""v1.3 diagnostic: dump per-case factor-space coordinates for the 18-case
corpus so we can see WHERE the 5 order-inversion misses live relative to the
binding-constraint cases (newpark, vfc, unh_q1, caesars).

Read-only. Prints quant components (post-applicability renorm), qual
components, subscores, composite, GT vs engine verdict.
"""
from __future__ import annotations

import json
from pathlib import Path

from materiality_os.cli import IncidentDossier
from materiality_os.fair import simulate
from materiality_os.materiality import score_materiality
from materiality_os.materiality.default import QUAL_WEIGHTS, QUANT_WEIGHTS
from materiality_os.materiality.determination import (
    _build_qual_factor_scores,
    _build_quant_component_arrays,
    applicable_quant_weights,
)

SEED = 42
CORPUS = Path("incidents/calibration")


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
    cust_ratio = inc.customers_exposed / inc.total_customer_count

    return {
        "case": path.stem,
        "exp": expected,
        "act": det.verdict,
        "comp": det.score.composite,
        "qss": det.score.quant_subscore,
        "qls": det.score.qual_subscore,
        "cust_ratio": cust_ratio,
        "s_ale": quant_comp["ale_vs_revenue"],
        "s_reg": quant_comp["regulatory_fine_exposure"],
        "s_cust": quant_comp["customer_count_exposed"],
        "s_bi": quant_comp["business_interruption_days"],
        "applic": sorted(aw.keys()),
        "qual": {f.value: qs[f] for f in qs},
    }


SHORT = {
    "material": "MAT",
    "not_material": "NMAT",
    "indeterminate_pending_investigation": "INDET",
}


def main() -> None:
    rows = [
        run_one(p)
        for p in sorted(CORPUS.glob("*.json"))
        if not p.name.endswith(".expected.json")
    ]
    rows.sort(key=lambda r: r["comp"])
    hdr = (
        f"{'case':<22}{'exp':<6}{'act':<6}{'comp':>6}{'qss':>6}{'qls':>6}"
        f"{'custR':>7}{'s_ale':>6}{'s_reg':>6}{'s_cust':>7}{'s_bi':>6}  flag"
    )
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        flag = "" if r["exp"] == r["act"] else "  <<MISS"
        no_reg = "" if "regulatory_fine_exposure" in r["applic"] else " noREG"
        no_cust = "" if "customer_count_exposed" in r["applic"] else " noCUST"
        print(
            f"{r['case']:<22}{SHORT[r['exp']]:<6}{SHORT[r['act']]:<6}"
            f"{r['comp']:>6.3f}{r['qss']:>6.3f}{r['qls']:>6.3f}"
            f"{r['cust_ratio']:>7.3f}{r['s_ale']:>6.2f}{r['s_reg']:>6.2f}"
            f"{r['s_cust']:>7.2f}{r['s_bi']:>6.2f}{flag}{no_reg}{no_cust}"
        )
    print()
    print("Qual factor detail (lit/cust/rep/comp severity scores):")
    for r in rows:
        q = r["qual"]
        print(
            f"  {r['case']:<22} "
            + " ".join(f"{k}={v:.2f}" for k, v in q.items())
        )


if __name__ == "__main__":
    main()
