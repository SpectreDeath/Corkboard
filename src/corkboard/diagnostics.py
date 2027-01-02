"""Machine-readable spans, diagnostics, verdicts, and CLI exit codes."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Any


class Verdict(str, Enum):
    """Derived outcome for a Corkboard operation.

    Verdicts are always re-derived from declared records and diagnostics,
    never trusted from labels or caller inputs.
    """

    COMPLETE = "complete"
    PARTIAL = "partial"
    UNKNOWN = "unknown"
    BLOCKED = "blocked"


class ExitCode(IntEnum):
    """Deterministic CLI exit codes mapped from verdicts."""

    CLEAN = 0
    PARTIAL_OR_UNKNOWN = 2
    BLOCKED = 3
    USAGE_ERROR = 4


def exit_code_for_verdict(verdict: Verdict) -> ExitCode:
    """Return the deterministic CLI exit code for a verdict."""
    if verdict is Verdict.COMPLETE:
        return ExitCode.CLEAN
    if verdict in (Verdict.PARTIAL, Verdict.UNKNOWN):
        return ExitCode.PARTIAL_OR_UNKNOWN
    return ExitCode.BLOCKED


@dataclass(frozen=True)
class Span:
    """Source location span (1-based line/column, 0-based char offset/length)."""

    file: str
    line: int
    col: int
    end_line: int
    end_col: int
    offset: int
    length: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "line": self.line,
            "col": self.col,
            "end_line": self.end_line,
            "end_col": self.end_col,
            "offset": self.offset,
            "length": self.length,
        }


def synthetic_span(file: str = "<input>") -> Span:
    """Span anchored at the start of a source or policy input."""
    return Span(file=file, line=1, col=1, end_line=1, end_col=1, offset=0, length=0)


@dataclass(frozen=True)
class Diagnostic:
    """Machine-readable diagnostic record."""

    code: str
    span: Span
    message: str
    fix_hint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "span": self.span.to_dict(),
            "message": self.message,
            "fix_hint": self.fix_hint,
        }
