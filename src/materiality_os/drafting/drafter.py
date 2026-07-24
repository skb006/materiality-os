"""Drafter — Jinja2 template rendering + four-file output writer.

render_memo / render_item_105 / render_item_801 take a RenderContext and
return the rendered markdown string. render_all is the orchestration
convenience: build context once, render all three templates, write four
files (three .md + render_context.json) to disk under
``<output_dir>/<incident_id>/``, and return the list of paths written.
"""
from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined

from materiality_os.materiality import Determination, MaterialityInputs

from .render_context import RenderContext, build_render_context

_TEMPLATE_PACKAGE: str = "materiality_os.drafting"
_TEMPLATE_DIR: str = "templates"


@lru_cache(maxsize=1)
def _env() -> Environment:
    """Construct (and cache) the Jinja2 environment.

    StrictUndefined turns any unknown-field access into an immediate
    UndefinedError — this is the mechanism that enforces the locked
    decision that templates must read only flat RenderContext fields,
    not nested objects. Reach into ``determination.score.fair_ale``
    instead of ``ale_exact`` and the render fails loudly rather than
    silently emitting an empty string.

    autoescape is False because the output is markdown (not HTML); HTML
    escaping would mangle the dollar figures and macro-rendered tables.
    trim_blocks + lstrip_blocks keep markdown whitespace clean.

    The environment is cached so batch / demo runs do not rebuild the
    loader and re-parse templates for every file.
    """
    return Environment(
        loader=PackageLoader(_TEMPLATE_PACKAGE, _TEMPLATE_DIR),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=StrictUndefined,
    )


def _render(template_name: str, context: RenderContext) -> str:
    env = _env()
    template = env.get_template(template_name)
    return template.render(**context.model_dump())


def render_memo(context: RenderContext) -> str:
    """Render the internal counsel-facing materiality determination memo."""
    return _render("memo.md.j2", context)


def render_item_105(context: RenderContext) -> str:
    """Render the 8-K Item 1.05 public-filing draft.

    Filing an Item 1.05 is itself the materiality assertion, so the full
    "Material Cybersecurity Incidents" body is rendered ONLY when the verdict
    is 'material'. For any other verdict the draft would be self-contradictory
    (a materiality caption over an analysis that did not find materiality), so
    we render a "NOT FOR FILING" guard instead — see v1.1 findings, Artifact A.
    The decision is taken from the frozen ``context.verdict`` so re-rendering
    from a stored context (round-trip / audit) is byte-identical."""
    if context.verdict == "material":
        return _render("item_105.md.j2", context)
    return _render("item_105_not_for_filing.md.j2", context)


def render_item_801(context: RenderContext) -> str:
    """Render the 8-K Item 8.01 voluntary-disclosure alternative."""
    return _render("item_801_alternative.md.j2", context)


def render_all(
    inputs: MaterialityInputs,
    determination: Determination,
    output_dir: Path | str = "outputs",
    *,
    render_date: date | None = None,
) -> list[Path]:
    """Build context, render all three templates, write four files to
    ``<output_dir>/<incident_id>/``, return paths written.

    Files (always all four, regardless of verdict — counsel chooses
    which to file):
      - materiality_memo.md
      - item_105_draft.md
      - item_801_alternative_draft.md
      - render_context.json  (frozen snapshot for reproducibility audit)

    Idempotent on second run: existing files in the incident directory
    are overwritten cleanly, not appended.
    """
    context = build_render_context(
        inputs, determination, render_date=render_date
    )

    incident_dir = Path(output_dir) / inputs.incident.incident_id
    incident_dir.mkdir(parents=True, exist_ok=True)

    memo_path = incident_dir / "materiality_memo.md"
    item_105_path = incident_dir / "item_105_draft.md"
    item_801_path = incident_dir / "item_801_alternative_draft.md"
    context_path = incident_dir / "render_context.json"

    memo_path.write_text(render_memo(context))
    item_105_path.write_text(render_item_105(context))
    item_801_path.write_text(render_item_801(context))
    context_path.write_text(
        json.dumps(context.model_dump(mode="json"), indent=2)
    )

    return [memo_path, item_105_path, item_801_path, context_path]


def render_from_context_json(
    context_json_path: Path | str,
) -> dict[str, str]:
    """Re-render the three .md drafts from a frozen RenderContext JSON
    snapshot. Used by the round-trip test (byte-identical re-render
    requirement) and as the reproducibility-audit path: counsel can
    confirm that a memo on file matches what the engine would emit
    today from the same inputs."""
    path = Path(context_json_path)
    payload = json.loads(path.read_text())
    context = RenderContext.model_validate(payload)
    return {
        "materiality_memo.md": render_memo(context),
        "item_105_draft.md": render_item_105(context),
        "item_801_alternative_draft.md": render_item_801(context),
    }
