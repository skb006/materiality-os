"""FastAPI workbench for Materiality OS.

Serves the counsel-facing UI under ``/`` and JSON endpoints under ``/api``.
Deterministic FAIR + rubric scoring — no LLM in the decision loop.

Run::

    pip install -e ".[web]"
    matos-web
    # → http://127.0.0.1:8000
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from materiality_os.cli import IncidentDossier
from materiality_os.drafting import (
    build_render_context,
    render_item_105,
    render_item_801,
    render_memo,
)
from materiality_os.fair import simulate
from materiality_os.formatting import format_probability_pct
from materiality_os.materiality import score_materiality

_REPO_ROOT = Path(__file__).resolve().parents[2]
_WEB_DIR = _REPO_ROOT / "web"
_INCIDENTS_DIR = _REPO_ROOT / "incidents"
_CALIBRATION_DIR = _INCIDENTS_DIR / "calibration"

# UI default is lighter than CLI (50k) so interactive runs stay responsive.
_DEFAULT_UI_ITERATIONS = 10_000

app = FastAPI(
    title="Materiality OS",
    description=(
        "Decision-support workbench for SEC Form 8-K Item 1.05 "
        "cybersecurity materiality determinations. ATTORNEY REVIEW REQUIRED."
    ),
    version="0.1.0",
)


class RunRequest(BaseModel):
    """Inline ``dossier`` and/or bundled ``dossier_id``.

    If both are provided, the inline dossier is scored and ``dossier_id`` is
    used only to look up calibration ground truth for side-by-side compare.
    """

    dossier_id: str | None = None
    dossier: dict[str, Any] | None = None
    seed: int = Field(default=42, ge=0)
    n_iterations: int = Field(
        default=_DEFAULT_UI_ITERATIONS, ge=1_000, le=50_000
    )


class RunResponse(BaseModel):
    incident_id: str
    entity_name: str
    ticker: str
    verdict: str
    verdict_label: str
    composite: float
    quant_subscore: float
    qual_subscore: float
    p_material_pct: str
    p_not_material_pct: str
    p_indeterminate_pct: str
    composite_mc_band: tuple[float, float]
    ale: float
    p50: float
    var95: float
    var99: float
    fair_seed: int
    n_iterations: int
    rubric_name: str
    qual_support_floor_applied: bool
    ops_support_floor_applied: bool = False
    verdict_phrase: str
    memo_md: str
    item_105_md: str
    item_801_md: str
    attorney_review_required: bool = True
    # Calibration compare (null when not a corpus case / no sidecar).
    ground_truth: str | None = None
    ground_truth_label: str | None = None
    matches_ground_truth: bool | None = None
    dossier_id: str | None = None


_VERDICT_LABEL = {
    "material": "MATERIAL",
    "not_material": "NOT MATERIAL",
    "indeterminate_pending_investigation": "INDETERMINATE — PENDING INVESTIGATION",
}


def _dossier_catalog() -> list[dict[str, str]]:
    """Bundled samples: Scenario A plus calibration corpus."""
    items: list[dict[str, str]] = []
    scenario_a = _INCIDENTS_DIR / "scenario_a.json"
    if scenario_a.exists():
        items.append(
            {
                "id": "scenario_a",
                "label": "Northbridge Scenario A (demo)",
                "path": str(scenario_a.relative_to(_REPO_ROOT)),
            }
        )
    for path in sorted(_CALIBRATION_DIR.glob("*.json")):
        if path.name.endswith(".expected.json"):
            continue
        stem = path.stem
        label = stem.replace("_", " ")
        exp = _CALIBRATION_DIR / f"{stem}.expected.json"
        gt = ""
        if exp.exists():
            try:
                gt = json.loads(exp.read_text()).get("expected_verdict", "")
            except json.JSONDecodeError:
                gt = ""
        items.append(
            {
                "id": stem,
                "label": label,
                "ground_truth": gt,
                "path": str(path.relative_to(_REPO_ROOT)),
            }
        )
    return items


def _load_dossier_by_id(dossier_id: str) -> IncidentDossier:
    if dossier_id == "scenario_a":
        path = _INCIDENTS_DIR / "scenario_a.json"
    else:
        path = _CALIBRATION_DIR / f"{dossier_id}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"unknown dossier_id: {dossier_id}")
    try:
        return IncidentDossier.model_validate(json.loads(path.read_text()))
    except Exception as exc:  # noqa: BLE001 — surface as 400
        raise HTTPException(
            status_code=400, detail=f"dossier failed validation: {exc}"
        ) from exc


def _ground_truth_for(dossier_id: str | None) -> str | None:
    if not dossier_id or dossier_id == "scenario_a":
        return None
    exp = _CALIBRATION_DIR / f"{dossier_id}.expected.json"
    if not exp.is_file():
        return None
    try:
        return json.loads(exp.read_text()).get("expected_verdict")
    except json.JSONDecodeError:
        return None


def _score(
    dossier: IncidentDossier,
    *,
    seed: int,
    n_iterations: int,
    dossier_id: str | None = None,
) -> RunResponse:
    fair = simulate(dossier.fair_inputs, n_iterations=n_iterations, seed=seed)
    det = score_materiality(dossier.materiality_inputs, fair)
    ctx = build_render_context(dossier.materiality_inputs, det)
    memo_md = render_memo(ctx)
    item_105_md = render_item_105(ctx)
    item_801_md = render_item_801(ctx)

    gt = _ground_truth_for(dossier_id)
    matches: bool | None = None
    if gt is not None:
        matches = det.verdict == gt

    inc = dossier.materiality_inputs.incident
    return RunResponse(
        incident_id=inc.incident_id,
        entity_name=inc.entity_name,
        ticker=inc.ticker,
        verdict=det.verdict,
        verdict_label=_VERDICT_LABEL.get(det.verdict, det.verdict.upper()),
        composite=det.score.composite,
        quant_subscore=det.score.quant_subscore,
        qual_subscore=det.score.qual_subscore,
        p_material_pct=format_probability_pct(det.p_material_mc),
        p_not_material_pct=format_probability_pct(det.p_not_material_mc),
        p_indeterminate_pct=format_probability_pct(det.p_indeterminate_mc),
        composite_mc_band=det.composite_score_mc_p5_p95,
        ale=det.fair_ale,
        p50=det.fair_p50,
        var95=det.fair_var95,
        var99=det.fair_var99,
        fair_seed=det.fair_seed,
        n_iterations=det.fair_n_iterations,
        rubric_name=det.score.rubric_name,
        qual_support_floor_applied=det.score.qual_support_floor_applied,
        ops_support_floor_applied=det.score.ops_support_floor_applied,
        verdict_phrase=ctx.verdict_phrase,
        memo_md=memo_md,
        item_105_md=item_105_md,
        item_801_md=item_801_md,
        ground_truth=gt,
        ground_truth_label=(
            _VERDICT_LABEL.get(gt, gt.upper()) if gt else None
        ),
        matches_ground_truth=matches,
        dossier_id=dossier_id,
    )


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "product": "materiality-os"}


@app.get("/api/dossiers")
def list_dossiers() -> dict[str, Any]:
    return {"dossiers": _dossier_catalog()}


@app.get("/api/dossiers/{dossier_id}")
def get_dossier(dossier_id: str) -> dict[str, Any]:
    dossier = _load_dossier_by_id(dossier_id)
    return dossier.model_dump(mode="json", by_alias=True)


@app.post("/api/run", response_model=RunResponse)
def run_determination(req: RunRequest) -> RunResponse:
    if req.dossier is not None:
        try:
            dossier = IncidentDossier.model_validate(req.dossier)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(
                status_code=400,
                detail=f"dossier failed validation: {exc}",
            ) from exc
        return _score(
            dossier,
            seed=req.seed,
            n_iterations=req.n_iterations,
            dossier_id=req.dossier_id,
        )
    if req.dossier_id:
        dossier = _load_dossier_by_id(req.dossier_id)
        return _score(
            dossier,
            seed=req.seed,
            n_iterations=req.n_iterations,
            dossier_id=req.dossier_id,
        )
    raise HTTPException(
        status_code=400, detail="dossier_id or dossier is required"
    )


@app.post("/api/run/zip")
def run_and_zip(req: RunRequest) -> StreamingResponse:
    """Same as ``/api/run`` but returns a ZIP of the four counsel artifacts."""
    result = run_determination(req)
    buf = io.BytesIO()
    folder = result.incident_id
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{folder}/materiality_memo.md", result.memo_md)
        zf.writestr(f"{folder}/item_105_draft.md", result.item_105_md)
        zf.writestr(
            f"{folder}/item_801_alternative_draft.md", result.item_801_md
        )
        meta = result.model_dump(
            mode="json",
            exclude={"memo_md", "item_105_md", "item_801_md"},
        )
        zf.writestr(
            f"{folder}/run_summary.json",
            json.dumps(meta, indent=2) + "\n",
        )
    buf.seek(0)
    filename = f"{result.incident_id}-drafts.zip"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        },
    )


@app.get("/")
def workbench_page() -> FileResponse:
    index = _WEB_DIR / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=404, detail="workbench UI not found")
    return FileResponse(index)


if _WEB_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=_WEB_DIR), name="static")


def main() -> None:
    import uvicorn

    uvicorn.run(
        "materiality_os.api:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
    )


if __name__ == "__main__":
    main()
