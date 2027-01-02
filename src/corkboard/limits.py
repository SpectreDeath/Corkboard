"""Declared resource bounds and fail-closed policy validation."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from corkboard.diagnostics import Diagnostic, synthetic_span

# Hard bounds: (default, min_floor, max_ceiling)
POLICY_BOUNDS: dict[str, tuple[int, int, int]] = {
    "max_input_bytes": (1_048_576, 1, 10_485_760),
    "max_nesting_depth": (16, 1, 64),
    "max_identifier_length": (128, 1, 512),
    "max_string_length": (16_384, 1, 262_144),
    "max_declarations": (10_000, 1, 100_000),
    "max_int_digits": (18, 1, 36),
}


def _check_int_bound(
    key: str,
    value: Any,
    filename: str,
) -> Diagnostic | None:
    _, floor, ceiling = POLICY_BOUNDS[key]
    if isinstance(value, bool) or not isinstance(value, int):
        return Diagnostic(
            code="E_POLICY_INVALID_TYPE",
            span=synthetic_span(filename),
            message=f"Policy key '{key}' must be an int (not bool/float/str/None).",
            fix_hint=f"Provide an integer between {floor} and {ceiling}.",
        )
    if value < floor:
        return Diagnostic(
            code="E_POLICY_INVALID_VALUE",
            span=synthetic_span(filename),
            message=f"Policy key '{key}' must be >= {floor}, got {value}.",
            fix_hint=f"Set '{key}' to an integer between {floor} and {ceiling}.",
        )
    if value > ceiling:
        return Diagnostic(
            code="E_POLICY_BOUND_EXCEEDED",
            span=synthetic_span(filename),
            message=f"Policy key '{key}' exceeds maximum ceiling {ceiling}.",
            fix_hint=f"Set '{key}' to an integer <= {ceiling}.",
        )
    return None


@dataclass(frozen=True)
class ParsePolicy:
    """Bounded resource limits for lexing and parsing."""

    max_input_bytes: int = POLICY_BOUNDS["max_input_bytes"][0]
    max_nesting_depth: int = POLICY_BOUNDS["max_nesting_depth"][0]
    max_identifier_length: int = POLICY_BOUNDS["max_identifier_length"][0]
    max_string_length: int = POLICY_BOUNDS["max_string_length"][0]
    max_declarations: int = POLICY_BOUNDS["max_declarations"][0]
    max_int_digits: int = POLICY_BOUNDS["max_int_digits"][0]

    def __post_init__(self) -> None:
        for key in POLICY_BOUNDS:
            diag = _check_int_bound(key, getattr(self, key), "<policy>")
            if diag is not None:
                raise ValueError(f"{diag.code}: {diag.message}")


DEFAULT_POLICY = ParsePolicy()


def validate_policy(
    raw: Mapping[str, Any] | ParsePolicy | None,
    filename: str = "<policy>",
) -> tuple[ParsePolicy | None, tuple[Diagnostic, ...]]:
    """Validate caller policy strictly; fail closed on unknown keys or bad types."""
    if raw is None:
        return DEFAULT_POLICY, ()
    if isinstance(raw, ParsePolicy):
        return raw, ()
    if not isinstance(raw, Mapping):
        return None, (
            Diagnostic(
                code="E_POLICY_INVALID_TYPE",
                span=synthetic_span(filename),
                message=f"Policy must be a mapping or ParsePolicy, got {type(raw).__name__}.",
                fix_hint="Pass None for defaults or a dict of declared policy bounds.",
            ),
        )

    diagnostics: list[Diagnostic] = []
    values: dict[str, int] = {k: default for k, (default, _, _) in POLICY_BOUNDS.items()}

    for key, val in raw.items():
        if not isinstance(key, str) or key not in POLICY_BOUNDS:
            diagnostics.append(
                Diagnostic(
                    code="E_POLICY_UNKNOWN_KEY",
                    span=synthetic_span(filename),
                    message=f"Unknown or disallowed policy key: {key!r}.",
                    fix_hint=f"Allowed policy keys: {', '.join(sorted(POLICY_BOUNDS))}.",
                )
            )
            continue
        diag = _check_int_bound(key, val, filename)
        if diag is not None:
            diagnostics.append(diag)
        else:
            values[key] = val

    if diagnostics:
        return None, tuple(diagnostics)
    return ParsePolicy(**values), ()
