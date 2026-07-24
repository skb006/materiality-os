"""matos — command-line driver for the materiality determination engine.

Single subcommand surface (the default invocation): given an
``IncidentDossier`` JSON file, run the FAIR Monte Carlo simulation, score
the rubric, render the four counsel-facing drafts, and print a summary.

The dossier wrapper (``IncidentDossier``) carries both halves of the
engine's input: ``materiality_inputs`` (rubric inputs — issuer
financials, qualitative grades, regulatory PERT) and ``fair_inputs``
(loss-magnitude PERTs for the Monte Carlo run). They are bundled into a
single JSON file because, in counsel workflow, a matter is one dossier;
splitting it across two files invites mismatched-version errors when the
matter facts are revised under deadline pressure.

The CLI surface is intentionally narrow (three flags). Adding a flag
requires updating the integration tests AND the README quickstart;
treat that as a deliberate, separately-reviewed change.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import typer
from pydantic import BaseModel, ConfigDict, ValidationError
from rich.console import Console
from rich.table import Table

from materiality_os.drafting import render_all
from materiality_os.fair import FAIRInputs, simulate
from materiality_os.formatting import format_probability_pct
from materiality_os.materiality import MaterialityInputs, score_materiality

logger = logging.getLogger("materiality_os.cli")

app = typer.Typer(
    name="matos",
    help=(
        "Materiality OS — score a cybersecurity incident against SEC "
        "Item 1.05 and render counsel-facing drafts."
    ),
    add_completion=False,
    no_args_is_help=True,
)


class DossierLoadError(Exception):
    """Counsel-facing load failure — printed as a single line, no traceback."""


class IncidentDossier(BaseModel):
    """Single-file wrapper bundling the two engine inputs.

    Kept as a frozen, extra-forbidding model so a typo in a JSON key
    surfaces as a validation error rather than silently scoring a partial
    dossier.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    materiality_inputs: MaterialityInputs
    fair_inputs: FAIRInputs


def _load_dossier(path: Path) -> IncidentDossier:
    """Load and validate an incident dossier JSON file.

    Errors raise ``DossierLoadError`` so the CLI prints a single-line
    message and exits non-zero — no stack trace, no Rich usage panel that
    wraps mid-phrase.
    """
    if not path.exists():
        raise DossierLoadError(f"incident file not found: {path}")
    raw = path.read_text()
    # Two-stage parse: json.loads first so a syntax error surfaces with
    # the exact line/column counsel can fix, then model_validate on the
    # parsed dict so a schema violation surfaces with the offending field.
    # (Pydantic's model_validate_json conflates the two failure modes into
    # a single ValidationError.)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DossierLoadError(
            f"{path} is not valid JSON: line {exc.lineno} col {exc.colno} — "
            f"{exc.msg}"
        ) from exc
    try:
        return IncidentDossier.model_validate(payload)
    except ValidationError as exc:
        first = exc.errors()[0]
        raise DossierLoadError(
            f"{path} does not match IncidentDossier schema: "
            f"{exc.error_count()} validation error(s); first: "
            f"{first['loc']} — {first['msg']}"
        ) from exc


def _build_summary_table(
    *,
    incident_id: str,
    verdict: str,
    composite: float,
    p_material_mc: float,
    mc_band: tuple[float, float],
    ale_mean: float,
    ale_p50: float,
    output_dir: Path,
    rubric_name: str,
    seed: int,
    n_iterations: int,
) -> Table:
    """Construct the Rich summary table.

    Row order matches the verification spec: verdict, composite,
    p_material_mc, MC band (composite 5/95), ALE mean, ALE P50,
    output dir. Rubric / seed / iteration metadata trails so the table
    reads top-down from decision to provenance.
    """
    table = Table(
        title=f"Materiality OS — {incident_id}",
        title_style="bold",
        show_header=True,
        header_style="bold",
    )
    table.add_column("Field", style="bold")
    table.add_column("Value")

    table.add_row("Verdict", _format_verdict(verdict))
    table.add_row("Composite score", f"{composite:.3f}")
    table.add_row("P(material) — MC", format_probability_pct(p_material_mc))
    table.add_row(
        "Composite 5/95 MC band",
        f"[{mc_band[0]:.3f}, {mc_band[1]:.3f}]",
    )
    table.add_row("ALE (mean)", f"${ale_mean:,.0f}")
    table.add_row("ALE (P50)", f"${ale_p50:,.0f}")
    table.add_row("Output dir", str(output_dir))
    table.add_row("Rubric", rubric_name)
    table.add_row("MC seed / iterations", f"{seed} / {n_iterations:,}")
    return table


def _format_verdict(verdict: str) -> str:
    """Render the verdict literal as the human-facing phrase used in the
    memo. Kept in sync with VERDICT_PHRASES (drafting layer) by mirroring
    the same three keys — drift here surfaces in test_cli's parity check."""
    return {
        "material": "MATERIAL",
        "not_material": "NOT MATERIAL",
        "indeterminate_pending_investigation": (
            "INDETERMINATE — PENDING INVESTIGATION"
        ),
    }.get(verdict, verdict.upper())


def _summary_lines(
    *,
    incident_id: str,
    verdict: str,
    composite: float,
    p_material_mc: float,
    mc_band: tuple[float, float],
    ale_mean: float,
    ale_p50: float,
    output_dir: Path,
) -> list[str]:
    """Flat list of summary lines for the structured INFO log.

    Logging gets the same fields as the Rich table but as plain text so
    log scrapers don't have to parse ANSI escapes."""
    return [
        f"incident_id={incident_id}",
        f"verdict={verdict}",
        f"composite={composite:.6f}",
        f"p_material_mc={p_material_mc:.6f}",
        f"composite_mc_p5={mc_band[0]:.6f}",
        f"composite_mc_p95={mc_band[1]:.6f}",
        f"ale_mean_usd={ale_mean:.2f}",
        f"ale_p50_usd={ale_p50:.2f}",
        f"output_dir={output_dir}",
    ]


@app.command()
def run(
    incident: Path = typer.Option(
        ...,
        "--incident",
        help="Path to an IncidentDossier JSON file.",
    ),
    output_dir: Path = typer.Option(
        Path("./outputs"),
        "--output-dir",
        help="Directory under which <incident-id>/ will be created.",
    ),
    seed: int = typer.Option(
        42,
        "--seed",
        help="FAIR Monte Carlo seed. Same seed + same inputs = bit-identical run.",
    ),
) -> None:
    """Run the full pipeline on a single incident dossier."""
    console = Console()

    try:
        dossier = _load_dossier(incident)
    except DossierLoadError as exc:
        # Plain one-line stderr — avoid Rich usage panels that wrap the
        # schema phrase mid-token and hide it from greppable logs.
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    fair_result = simulate(dossier.fair_inputs, seed=seed)
    determination = score_materiality(dossier.materiality_inputs, fair_result)
    paths = render_all(
        dossier.materiality_inputs, determination, output_dir=output_dir
    )

    incident_id = dossier.materiality_inputs.incident.incident_id
    incident_output_dir = Path(output_dir) / incident_id

    table = _build_summary_table(
        incident_id=incident_id,
        verdict=determination.verdict,
        composite=determination.score.composite,
        p_material_mc=determination.p_material_mc,
        mc_band=determination.composite_score_mc_p5_p95,
        ale_mean=determination.fair_ale,
        ale_p50=determination.fair_p50,
        output_dir=incident_output_dir,
        rubric_name=determination.score.rubric_name,
        seed=fair_result.seed,
        n_iterations=fair_result.n_iterations,
    )
    console.print(table)

    # Mirror the table fields into a structured INFO log so a CI run or
    # an audit-trail consumer can scrape the same values without parsing
    # Rich's rendered output.
    for line in _summary_lines(
        incident_id=incident_id,
        verdict=determination.verdict,
        composite=determination.score.composite,
        p_material_mc=determination.p_material_mc,
        mc_band=determination.composite_score_mc_p5_p95,
        ale_mean=determination.fair_ale,
        ale_p50=determination.fair_p50,
        output_dir=incident_output_dir,
    ):
        logger.info(line)

    for path in paths:
        console.print(f"  wrote {path}")


def main() -> None:
    """Entry point referenced by ``pyproject.toml [project.scripts] matos``.

    Configures a minimal logging handler if the host has not done so, so
    the INFO summary lines surface on stderr by default. A library
    consumer that configures its own handlers will not double-emit:
    ``basicConfig`` is a no-op if a handler is already attached to the
    root logger.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
        stream=sys.stderr,
    )
    app()


if __name__ == "__main__":
    main()
