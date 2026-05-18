"""Placeholder coverage — every bracket-tagged placeholder in rendered
output must be one of the three locked tags (criterion #2)."""
from __future__ import annotations

import re

import pytest

from materiality_os.drafting import (
    ATTORNEY_REVIEW,
    FACT_NOT_YET_ESTABLISHED,
    TO_BE_CONFIRMED,
    build_render_context,
    render_item_105,
    render_item_801,
    render_memo,
)
from materiality_os.materiality import score_materiality


LOCKED_BARE_TAGS: frozenset[str] = frozenset(
    {ATTORNEY_REVIEW, TO_BE_CONFIRMED, FACT_NOT_YET_ESTABLISHED}
)
"""The three bare bracket strings (no bold formatting); the rendered
output wraps them in ``**...**`` via render_placeholder()."""

# Regex matches **[ANY-UPPERCASE-CONTENT-WITH-SPACES]** — the bold-bracketed
# tag pattern that our render_placeholder produces. Markdown footnotes
# (^name) and links ([text](url)) use lowercase or different syntax and
# won't match.
BRACKET_PATTERN: re.Pattern[str] = re.compile(r"\*\*\[([A-Z][A-Z\s]*?)\]\*\*")


@pytest.fixture(params=["a", "b", "c"])
def rendered_documents(request, scenario_a_inputs, scenario_a_fair_result,
                       scenario_b_inputs, scenario_b_fair_result,
                       scenario_c_inputs, scenario_c_fair_result):
    bundles = {
        "a": (scenario_a_inputs, scenario_a_fair_result),
        "b": (scenario_b_inputs, scenario_b_fair_result),
        "c": (scenario_c_inputs, scenario_c_fair_result),
    }
    inputs, fair = bundles[request.param]
    det = score_materiality(inputs, fair)
    ctx = build_render_context(inputs, det)
    return {
        "scenario": request.param,
        "memo": render_memo(ctx),
        "item_105": render_item_105(ctx),
        "item_801": render_item_801(ctx),
    }


def _check_document(label: str, document: str) -> None:
    """Every bold-bracket-uppercase tag must be one of the locked three."""
    for match in BRACKET_PATTERN.finditer(document):
        bare = f"[{match.group(1)}]"
        assert bare in LOCKED_BARE_TAGS, (
            f"{label}: unknown placeholder tag {bare!r}. "
            f"Use one of {sorted(LOCKED_BARE_TAGS)}."
        )


def test_memo_placeholders_are_locked(rendered_documents) -> None:
    _check_document(
        f"scenario {rendered_documents['scenario']} memo",
        rendered_documents["memo"],
    )


def test_item_105_placeholders_are_locked(rendered_documents) -> None:
    _check_document(
        f"scenario {rendered_documents['scenario']} item_105",
        rendered_documents["item_105"],
    )


def test_item_801_placeholders_are_locked(rendered_documents) -> None:
    _check_document(
        f"scenario {rendered_documents['scenario']} item_801",
        rendered_documents["item_801"],
    )


def test_attorney_review_banner_appears_in_every_document(
    rendered_documents,
) -> None:
    """Every draft must carry the banner — criterion 13 of the drafter-
    specific list (all artifacts marked DRAFT FOR DISCUSSION ONLY)."""
    expected = f"**{ATTORNEY_REVIEW}** — DRAFT FOR DISCUSSION ONLY"
    for kind in ("memo", "item_105", "item_801"):
        assert expected in rendered_documents[kind], (
            f"scenario {rendered_documents['scenario']} {kind}: "
            "missing attorney-review banner"
        )
