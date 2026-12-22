"""Pure parse/serialize/mask helpers for browser monitor steps (V18).

Shared by the API schemas/routers and the worker so every surface agrees
on what ``monitors.browser_steps_json`` holds. No API, DB, or Playwright
imports — plain JSON dicts in and out.
"""
import json
from typing import Any

#: Mask sentinel for ``fill`` values on member-facing reads. A literal
#: ``"***"`` submitted on create/patch is rejected (422) so a round-tripped
#: mask can never clobber a real value, mirroring ``udp_payload``.
FILL_VALUE_MASK = "***"

MAX_BROWSER_STEPS = 10


def parse_browser_steps(raw: str | None) -> list[dict[str, Any]] | None:
    """Parse ``browser_steps_json`` defensively.

    Returns ``None`` for an unset value, ``[]`` for a corrupt/non-list
    value, and the dict steps otherwise (non-dict entries dropped).
    """
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(parsed, list):
        return []
    return [step for step in parsed if isinstance(step, dict)]


def serialize_browser_steps(
    steps: list[dict[str, Any]] | None,
) -> str | None:
    """Serialize validated step dicts (or ``None`` when cleared)."""
    return json.dumps(list(steps)) if steps is not None else None


def mask_fill_values(
    steps: list[dict[str, Any]] | None,
) -> list[dict[str, Any]] | None:
    """Copy ``steps`` with every ``fill`` value replaced by ``"***"``.

    Fill values may carry credentials; member reads must never see them.
    The stored row is untouched — masking happens only on the read
    payload, exactly like ``udp_payload`` masking in monitors.py.
    """
    if steps is None:
        return None
    masked: list[dict[str, Any]] = []
    for step in steps:
        copied = dict(step)
        if copied.get("action") == "fill":
            copied["value"] = FILL_VALUE_MASK
        masked.append(copied)
    return masked
