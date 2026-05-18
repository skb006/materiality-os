"""Three locked placeholder tags + a small rendering helper.

The three tags are semantically distinct (top-of-document banner vs.
inline-fact-verification vs. inline-unknown-fact) and must NOT be used
interchangeably. The render_placeholder() helper exists to (a) validate
that a string argument is one of the three locked tags rather than ad-hoc
text, and (b) apply the bold formatting consistently in one place so a
future change (e.g., to HTML output) is a one-line edit.

Templates do not call render_placeholder() directly — build_render_context
pre-formats the bold versions onto the RenderContext as
`placeholder_review`, `placeholder_tbc`, `placeholder_unknown`. Templates
just emit those fields.
"""
from __future__ import annotations


ATTORNEY_REVIEW: str = "[ATTORNEY REVIEW REQUIRED]"
"""Top-of-document banner placeholder. Surfaces in the banner macro on
every rendered artifact (memo, 8-K draft, 8.01 alternative). Never
appears inline."""

TO_BE_CONFIRMED: str = "[TO BE CONFIRMED]"
"""Inline placeholder for facts the engine rendered from input that
need human verification (dates, dollar figures, customer counts, vendor
names). Marks a value that exists but whose source should be
double-checked by the engagement team."""

FACT_NOT_YET_ESTABLISHED: str = "[FACT NOT YET ESTABLISHED]"
"""Inline placeholder for slots where the input was None / Unknown
(exfil scope, customer record count pending forensics, regulator list
pending engagement). Marks a value that does NOT exist in the record
and that counsel must supply before the document is filed."""


_LOCKED_TAGS: frozenset[str] = frozenset(
    {ATTORNEY_REVIEW, TO_BE_CONFIRMED, FACT_NOT_YET_ESTABLISHED}
)


def render_placeholder(tag: str) -> str:
    """Validate that `tag` is one of the three locked tags and return
    the bold-formatted version. Raises ValueError on any other input —
    callers must use the module constants, not arbitrary strings."""
    if tag not in _LOCKED_TAGS:
        raise ValueError(
            f"Not a locked placeholder tag: {tag!r}. Use one of "
            "ATTORNEY_REVIEW / TO_BE_CONFIRMED / FACT_NOT_YET_ESTABLISHED."
        )
    return f"**{tag}**"
