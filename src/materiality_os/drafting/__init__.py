"""Public drafting API.

The CLI (next session) imports from here; templates ship as package
resources under ``templates/`` so a built wheel carries them.

VERDICT_PHRASES is exported as a public symbol so counsel-facing tooling
(audit log, partner-review CLI) can cite the exact phrasing alongside the
rendered draft without re-deriving from the templates.
"""
from __future__ import annotations

from .drafter import (
    render_all,
    render_from_context_json,
    render_item_105,
    render_item_801,
    render_memo,
)
from .placeholders import (
    ATTORNEY_REVIEW,
    FACT_NOT_YET_ESTABLISHED,
    TO_BE_CONFIRMED,
    render_placeholder,
)
from .render_context import (
    VERDICT_PHRASES,
    FactorRow,
    RenderContext,
    build_render_context,
)

__all__ = [
    # Placeholders
    "ATTORNEY_REVIEW",
    "TO_BE_CONFIRMED",
    "FACT_NOT_YET_ESTABLISHED",
    "render_placeholder",
    # Render context
    "FactorRow",
    "RenderContext",
    "VERDICT_PHRASES",
    "build_render_context",
    # Drafter
    "render_memo",
    "render_item_105",
    "render_item_801",
    "render_all",
    "render_from_context_json",
]
