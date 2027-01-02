"""Parse-only CLI surface for Corkboard v0 (pre-alpha).

PRE-ALPHA WARNING: Syntax, semantics, and APIs will break without notice.
No execution, no network access, and no file writes unless --output is given.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import TextIO

from corkboard.ast import ParseResult
from corkboard.diagnostics import ExitCode, exit_code_for_verdict
from corkboard.parser import parse_file

DE_SCOPED_SUBCOMMANDS: tuple[str, ...] = (
    "format",
    "hash",
    "diff-definitions",
    "validate",
    "derive",
    "export",
)

_PARSE_COMMANDS: frozenset[str] = frozenset({"parse", "check-syntax"})


def _format_text_report(result: ParseResult) -> str:
    lines: list[str] = [f"verdict: {result.verdict.value}"]
    if result.board is not None:
        lines.append(
            f"board: {result.board.id} (version {result.board.version}, grammar {result.board.grammar_version})"
        )
    counts_str = ", ".join(f"{k}={v}" for k, v in result.counts.items())
    lines.append(f"counts: {counts_str}")
    lines.append(f"absence_claimable: {str(result.absence_claimable).lower()}")
    for diag in result.diagnostics:
        loc = f"{diag.span.file}:{diag.span.line}:{diag.span.col}"
        line = f"{loc} [{diag.code}] {diag.message}"
        if diag.fix_hint:
            line += f" (hint: {diag.fix_hint})"
        lines.append(line)
    return "\n".join(lines) + "\n"


def _usage_message() -> str:
    return (
        "Usage: python -m corkboard <parse|check-syntax> <file> [--json] [--output <path>]\n"
        f"Not yet implemented in v0: {', '.join(DE_SCOPED_SUBCOMMANDS)}\n"
    )


def main(
    argv: list[str] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run the parse-only Corkboard CLI and return an ExitCode int."""
    args = list(sys.argv[1:] if argv is None else argv)
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr

    if not args:
        out.write(_usage_message())
        return int(ExitCode.USAGE_ERROR)

    if args[0] in ("-h", "--help"):
        if len(args) != 1:
            err.write(f"error: unexpected arguments after '{args[0]}'.\n{_usage_message()}")
            return int(ExitCode.USAGE_ERROR)
        out.write(_usage_message())
        return int(ExitCode.CLEAN)

    command = args[0]
    if command in DE_SCOPED_SUBCOMMANDS:
        err.write(
            f"error: subcommand '{command}' is not yet implemented in v0 (parse-only surface).\n"
        )
        return int(ExitCode.USAGE_ERROR)

    if command not in _PARSE_COMMANDS:
        err.write(f"error: unknown subcommand '{command}'.\n{_usage_message()}")
        return int(ExitCode.USAGE_ERROR)

    as_json = False
    output_path: Path | None = None
    positional: list[str] = []

    i = 1
    while i < len(args):
        arg = args[i]
        if arg == "--json":
            as_json = True
            i += 1
        elif arg == "--output":
            if output_path is not None:
                err.write("error: duplicate '--output' option is not allowed.\n")
                return int(ExitCode.USAGE_ERROR)
            if i + 1 >= len(args):
                err.write("error: --output requires a file path.\n")
                return int(ExitCode.USAGE_ERROR)
            candidate = args[i + 1]
            if not candidate or candidate.startswith("-"):
                err.write(f"error: invalid --output file path '{candidate}'.\n")
                return int(ExitCode.USAGE_ERROR)
            output_path = Path(candidate)
            i += 2
        elif arg.startswith("-"):
            err.write(f"error: unknown or disallowed option '{arg}'.\n")
            return int(ExitCode.USAGE_ERROR)
        else:
            positional.append(arg)
            i += 1

    if len(positional) != 1:
        err.write(f"error: expected exactly one board file path.\n{_usage_message()}")
        return int(ExitCode.USAGE_ERROR)

    result = parse_file(Path(positional[0]))
    rendered = (
        json.dumps(result.to_summary_dict(), indent=2, sort_keys=True) + "\n"
        if as_json
        else _format_text_report(result)
    )

    if output_path is not None:
        try:
            output_path.write_text(rendered, encoding="utf-8")
        except OSError as exc:
            err.write(f"error: failed to write output '{output_path}': {exc}\n")
            return int(ExitCode.USAGE_ERROR)
    else:
        out.write(rendered)

    if result.diagnostics and all(
        d.code == "E_IO_ERROR" or d.code.startswith("E_POLICY_")
        for d in result.diagnostics
    ):
        return int(ExitCode.USAGE_ERROR)
    return int(exit_code_for_verdict(result.verdict))
