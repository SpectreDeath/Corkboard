"""Corkboard declarative ontology and taxonomy language (pre-alpha).

PRE-ALPHA WARNING: Syntax, semantics, and APIs will break without notice.
No backward compatibility is promised. Not for production use.
"""

from __future__ import annotations

GRAMMAR_VERSION = "0.1-pre-alpha"
PACKAGE_VERSION = "0.1.0a0"

from corkboard.ast import Board, ParseResult
from corkboard.diagnostics import Diagnostic, ExitCode, Span, Verdict, exit_code_for_verdict
from corkboard.limits import DEFAULT_POLICY, ParsePolicy, validate_policy
from corkboard.parser import parse_file, parse_source

__all__ = [
    "Board",
    "DEFAULT_POLICY",
    "Diagnostic",
    "ExitCode",
    "GRAMMAR_VERSION",
    "PACKAGE_VERSION",
    "ParsePolicy",
    "ParseResult",
    "Span",
    "Verdict",
    "exit_code_for_verdict",
    "parse_file",
    "parse_source",
    "validate_policy",
]
