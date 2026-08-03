"""Test shim for the canonical response envelope (`p2-envelope-1`).

WHY THIS EXISTS. The response contract now pins ONE shape per family:

    {"schema_id": "<family>/<v>", "required": {...}, "optional": {...}, "abstentions": []}

Most of this suite predates that and hands `validate_output` / `validate_items` a FLAT
object, because that is what the pipeline used to accept. Those tests are asserting
VALIDATION behaviour — enum filtering, item-level salvage, grounding zones, disposition
mapping — none of which changed. Rewriting forty dict literals to prove the same
propositions would obscure what each test is actually for, and would make the next
contract change forty edits instead of one.

So the shim wraps flat input on the way in, and the WIRE SHAPE has its own dedicated
tests in `test_p2_canonical_contract.py`: that every family's own example round-trips,
that a flat object is rejected with a clear message, that a mismatched `schema_id` is
rejected, and that empty optional blocks are fine. The two concerns are tested
separately, on purpose.

Anything that is not a plain flat dict is passed through untouched, so the tests that
deliberately feed malformed input still exercise the real failure paths.
"""
from __future__ import annotations

from typing import Any


def as_envelope(contract: Any, obj: Any) -> Any:
    """Flat field map -> canonical envelope. Non-dict and already-enveloped pass through."""
    if not isinstance(obj, dict):
        return obj
    rkey = getattr(contract, "ENVELOPE_REQUIRED_KEY", "required")
    okey = getattr(contract, "ENVELOPE_OPTIONAL_KEY", "optional")
    if isinstance(obj.get(rkey), dict) or isinstance(obj.get(okey), dict):
        return obj                                  # already canonical

    af = getattr(contract, "abstention_field", "abstentions")
    required_names = set(getattr(contract, "required", {}) or {})

    required: dict[str, Any] = {}
    optional: dict[str, Any] = {}
    out: dict[str, Any] = {"schema_id": getattr(contract, "schema_id", None)}
    for key, value in obj.items():
        if key == af:
            out[af] = value
        elif key == "schema_id":
            out["schema_id"] = value
        elif key in required_names:
            required[key] = value
        else:
            # Unknown keys go in `optional`. After the unwrap they land at the top level
            # exactly as they used to, so "an unknown field is dropped, not fatal" still
            # tests the thing it says it tests.
            optional[key] = value
    out[rkey] = required
    out[okey] = optional
    out.setdefault(af, [])
    return out


def wrap_validate(validate_output_fn):
    """`validate_output` that accepts the flat shape. Same signature, same return."""
    def _validate(family, raw, packet):
        return validate_output_fn(family, as_envelope(family.output, raw), packet)
    return _validate
