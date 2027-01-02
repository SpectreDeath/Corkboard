"""Stdlib lexer for Corkboard v0 surface syntax."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any

from corkboard.diagnostics import Diagnostic, Span, synthetic_span
from corkboard.limits import ParsePolicy, validate_policy

MAX_PRESCAN_DIAGNOSTICS = 16

RESERVED_UNIMPLEMENTED_KEYWORDS: frozenset[str] = frozenset(
    {
        "rule",
        "derive",
        "import",
        "module",
        "map",
        "session",
        "candidate",
        "pick",
        "closed",
    }
)

DISALLOWED_UNICODE_CHARS: dict[str, str] = {
    "\ufeff": "BOM / ZERO WIDTH NO-BREAK SPACE (U+FEFF)",
    "\u200b": "ZERO WIDTH SPACE (U+200B)",
    "\u200c": "ZERO WIDTH NON-JOINER (U+200C)",
    "\u200d": "ZERO WIDTH JOINER (U+200D)",
    "\u2060": "WORD JOINER (U+2060)",
    "\u00a0": "NO-BREAK SPACE (U+00A0)",
    "\u2028": "LINE SEPARATOR (U+2028)",
    "\u2029": "PARAGRAPH SEPARATOR (U+2029)",
    "\u061c": "ARABIC LETTER MARK (U+061C)",
    "\u202a": "LEFT-TO-RIGHT EMBEDDING (U+202A)",
    "\u202b": "RIGHT-TO-LEFT EMBEDDING (U+202B)",
    "\u202c": "POP DIRECTIONAL FORMATTING (U+202C)",
    "\u202d": "LEFT-TO-RIGHT OVERRIDE (U+202D)",
    "\u202e": "RIGHT-TO-LEFT OVERRIDE (U+202E)",
    "\u2066": "LEFT-TO-RIGHT ISOLATE (U+2066)",
    "\u2067": "RIGHT-TO-LEFT ISOLATE (U+2067)",
    "\u2068": "FIRST STRONG ISOLATE (U+2068)",
    "\u2069": "POP DIRECTIONAL ISOLATE (U+2069)",
}

_SIMPLE_ESCAPES: dict[str, str] = {
    '"': '"',
    "\\": "\\",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}

_HEX_CHARS = frozenset("0123456789abcdefABCDEF")


class TokenKind(str, Enum):
    IDENT = "IDENT"
    STRING = "STRING"
    INT = "INT"
    DECIMAL = "DECIMAL"
    BOOL = "BOOL"
    LBRACE = "LBRACE"
    RBRACE = "RBRACE"
    LBRACKET = "LBRACKET"
    RBRACKET = "RBRACKET"
    COLON = "COLON"
    COMMA = "COMMA"
    DASH_DASH = "DASH_DASH"
    ARROW = "ARROW"
    EOF = "EOF"


@dataclass(frozen=True)
class Token:
    kind: TokenKind
    text: str
    value: object
    span: Span


def _is_ident_start(ch: str) -> bool:
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z") or ch == "_"


def _is_ident_continue(ch: str) -> bool:
    return _is_ident_start(ch) or ("0" <= ch <= "9") or ch == "-"


def _is_ascii_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def tokenize(
    source: str,
    filename: str = "<input>",
    policy: Mapping[str, Any] | ParsePolicy | None = None,
) -> tuple[tuple[Token, ...], tuple[Diagnostic, ...]]:
    """Tokenize Corkboard source text with strict escaping, Unicode guards, and bounds."""
    effective_policy, policy_diags = validate_policy(policy, filename=filename)
    if effective_policy is None:
        return (), policy_diags

    if not isinstance(source, str):
        return (), (
            Diagnostic(
                code="E_INVALID_INPUT_TYPE",
                span=synthetic_span(filename),
                message=f"Source input must be str, got {type(source).__name__}.",
                fix_hint="Decode UTF-8 bytes to str before parsing.",
            ),
        )

    try:
        encoded = source.encode("utf-8")
    except UnicodeEncodeError:
        return (), (
            Diagnostic(
                code="E_INVALID_UTF8",
                span=synthetic_span(filename),
                message="Source contains unpaired UTF-16 surrogate code points.",
                fix_hint="Provide valid UTF-8 text without surrogate code points.",
            ),
        )

    if len(encoded) > effective_policy.max_input_bytes:
        return (), (
            Diagnostic(
                code="E_BOUND_INPUT_SIZE",
                span=synthetic_span(filename),
                message=(
                    f"Input size {len(encoded)} bytes exceeds max_input_bytes "
                    f"({effective_policy.max_input_bytes})."
                ),
                fix_hint="Split the model or stay within declared resource bounds.",
            ),
        )

    tokens: list[Token] = []
    diagnostics: list[Diagnostic] = []

    n = len(source)
    i = 0
    line = 1
    col = 1

    def make_span(
        start_line: int,
        start_col: int,
        start_offset: int,
        end_line: int,
        end_col: int,
        end_offset: int,
    ) -> Span:
        return Span(
            file=filename,
            line=start_line,
            col=start_col,
            end_line=end_line,
            end_col=end_col,
            offset=start_offset,
            length=end_offset - start_offset,
        )

    # Pre-scan for disallowed stealth Unicode, bidi controls, line/paragraph separators,
    # bare CR, and raw ASCII control chars (except TAB/LF/CRLF) across entire input.
    # Capped at MAX_PRESCAN_DIAGNOSTICS to prevent diagnostic-allocation DoS.
    scan_line = 1
    scan_col = 1
    idx = 0
    while idx < n and len(diagnostics) < MAX_PRESCAN_DIAGNOSTICS:
        ch = source[idx]
        codepoint = ord(ch)
        if ch in DISALLOWED_UNICODE_CHARS:
            diagnostics.append(
                Diagnostic(
                    code="E_DISALLOWED_UNICODE",
                    span=make_span(scan_line, scan_col, idx, scan_line, scan_col + 1, idx + 1),
                    message=f"Disallowed Unicode character: {DISALLOWED_UNICODE_CHARS[ch]}.",
                    fix_hint="Remove BOM, zero-width, bidi control, separator, and NBSP characters.",
                )
            )
            scan_col += 1
            idx += 1
        elif ch == "\r":
            if idx + 1 < n and source[idx + 1] == "\n":
                scan_line += 1
                scan_col = 1
                idx += 2
            else:
                diagnostics.append(
                    Diagnostic(
                        code="E_DISALLOWED_CONTROL_CHAR",
                        span=make_span(scan_line, scan_col, idx, scan_line, scan_col + 1, idx + 1),
                        message="Bare carriage return (CR without LF) is not allowed.",
                        fix_hint="Use LF or CRLF line endings.",
                    )
                )
                scan_line += 1
                scan_col = 1
                idx += 1
        elif ch == "\n":
            scan_line += 1
            scan_col = 1
            idx += 1
        elif (codepoint < 0x20 and ch != "\t") or codepoint == 0x7F:
            diagnostics.append(
                Diagnostic(
                    code="E_DISALLOWED_CONTROL_CHAR",
                    span=make_span(scan_line, scan_col, idx, scan_line, scan_col + 1, idx + 1),
                    message=f"Disallowed control character U+{codepoint:04X}.",
                    fix_hint="Remove raw control characters; inside strings use \\n, \\r, \\t, or \\uXXXX.",
                )
            )
            scan_col += 1
            idx += 1
        else:
            scan_col += 1
            idx += 1

    if diagnostics:
        return (), tuple(diagnostics)

    while i < n:
        ch = source[i]

        # Whitespace
        if ch == " " or ch == "\t":
            i += 1
            col += 1
            continue
        if ch == "\r" and i + 1 < n and source[i + 1] == "\n":
            i += 2
            line += 1
            col = 1
            continue
        if ch == "\n":
            i += 1
            line += 1
            col = 1
            continue

        # Line comment
        if ch == "#":
            while i < n and source[i] not in ("\n", "\r"):
                i += 1
                col += 1
            continue

        start_i = i
        start_line = line
        start_col = col

        # Single-char punctuation
        if ch == "{":
            i += 1
            col += 1
            tokens.append(Token(TokenKind.LBRACE, "{", "{", make_span(start_line, start_col, start_i, line, col, i)))
            continue
        if ch == "}":
            i += 1
            col += 1
            tokens.append(Token(TokenKind.RBRACE, "}", "}", make_span(start_line, start_col, start_i, line, col, i)))
            continue
        if ch == "[":
            i += 1
            col += 1
            tokens.append(Token(TokenKind.LBRACKET, "[", "[", make_span(start_line, start_col, start_i, line, col, i)))
            continue
        if ch == "]":
            i += 1
            col += 1
            tokens.append(Token(TokenKind.RBRACKET, "]", "]", make_span(start_line, start_col, start_i, line, col, i)))
            continue
        if ch == ":":
            i += 1
            col += 1
            tokens.append(Token(TokenKind.COLON, ":", ":", make_span(start_line, start_col, start_i, line, col, i)))
            continue
        if ch == ",":
            i += 1
            col += 1
            tokens.append(Token(TokenKind.COMMA, ",", ",", make_span(start_line, start_col, start_i, line, col, i)))
            continue

        # Arrows: --> and --
        if source.startswith("-->", i):
            i += 3
            col += 3
            tokens.append(Token(TokenKind.ARROW, "-->", "-->", make_span(start_line, start_col, start_i, line, col, i)))
            continue
        if source.startswith("--", i):
            i += 2
            col += 2
            tokens.append(Token(TokenKind.DASH_DASH, "--", "--", make_span(start_line, start_col, start_i, line, col, i)))
            continue

        # String literal
        if ch == '"':
            i += 1
            col += 1
            chars: list[str] = []
            closed = False
            raw_content_len = 0
            string_failed = False

            while i < n:
                sc = source[i]
                if sc == '"':
                    i += 1
                    col += 1
                    closed = True
                    break
                if ord(sc) < 0x20:
                    diagnostics.append(
                        Diagnostic(
                            code="E_CONTROL_CHAR",
                            span=make_span(line, col, i, line, col + 1, i + 1),
                            message=f"Unescaped control character U+{ord(sc):04X} inside string literal.",
                            fix_hint="Escape control characters with \\n, \\r, \\t, or \\uXXXX.",
                        )
                    )
                    string_failed = True
                    # Advance past control char so scanning terminates cleanly
                    if sc == "\n":
                        i += 1
                        line += 1
                        col = 1
                    elif sc == "\r" and i + 1 < n and source[i + 1] == "\n":
                        i += 2
                        line += 1
                        col = 1
                    else:
                        i += 1
                        col += 1
                    break
                if sc == "\\":
                    esc_start_i = i
                    esc_start_col = col
                    i += 1
                    col += 1
                    if i >= n:
                        diagnostics.append(
                            Diagnostic(
                                code="E_UNTERMINATED_STRING",
                                span=make_span(start_line, start_col, start_i, line, col, i),
                                message="Unterminated escape sequence in string literal.",
                                fix_hint='Close the string literal with `"`.',
                            )
                        )
                        string_failed = True
                        break
                    esc = source[i]
                    if esc in _SIMPLE_ESCAPES:
                        chars.append(_SIMPLE_ESCAPES[esc])
                        i += 1
                        col += 1
                        raw_content_len += 2
                    elif esc == "u":
                        hex_part = source[i + 1 : i + 5]
                        if len(hex_part) < 4 or any(hc not in _HEX_CHARS for hc in hex_part):
                            end_col_err = col + 1 + len(hex_part)
                            diagnostics.append(
                                Diagnostic(
                                    code="E_INVALID_ESCAPE",
                                    span=make_span(
                                        line,
                                        esc_start_col,
                                        esc_start_i,
                                        line,
                                        end_col_err,
                                        min(n, i + 1 + len(hex_part)),
                                    ),
                                    message="Invalid \\uXXXX Unicode escape sequence.",
                                    fix_hint="Provide exactly 4 hexadecimal digits after \\u.",
                                )
                            )
                            i = min(n, i + 1 + len(hex_part))
                            col = end_col_err
                            string_failed = True
                            break
                        cp = int(hex_part, 16)
                        if 0xD800 <= cp <= 0xDFFF:
                            diagnostics.append(
                                Diagnostic(
                                    code="E_INVALID_ESCAPE",
                                    span=make_span(line, esc_start_col, esc_start_i, line, col + 5, i + 5),
                                    message=f"UTF-16 surrogate code point \\u{hex_part} is not allowed.",
                                    fix_hint="Use valid Unicode scalar values outside U+D800..U+DFFF.",
                                )
                            )
                            i += 5
                            col += 5
                            string_failed = True
                            break
                        chars.append(chr(cp))
                        i += 5
                        col += 5
                        raw_content_len += 6
                    else:
                        diagnostics.append(
                            Diagnostic(
                                code="E_INVALID_ESCAPE",
                                span=make_span(line, esc_start_col, esc_start_i, line, col + 1, i + 1),
                                message=f"Unknown string escape sequence '\\{esc}'.",
                                fix_hint='Supported escapes: \\", \\\\, \\n, \\r, \\t, \\uXXXX.',
                            )
                        )
                        i += 1
                        col += 1
                        string_failed = True
                        break
                else:
                    chars.append(sc)
                    i += 1
                    col += 1
                    raw_content_len += 1

                if len(chars) > effective_policy.max_string_length or raw_content_len > effective_policy.max_string_length:
                    diagnostics.append(
                        Diagnostic(
                            code="E_BOUND_STRING_LENGTH",
                            span=make_span(start_line, start_col, start_i, line, col, i),
                            message=(
                                f"String literal exceeds max_string_length "
                                f"({effective_policy.max_string_length})."
                            ),
                            fix_hint="Shorten the string literal within declared bounds.",
                        )
                    )
                    string_failed = True
                    break

            if not closed and not string_failed:
                diagnostics.append(
                    Diagnostic(
                        code="E_UNTERMINATED_STRING",
                        span=make_span(start_line, start_col, start_i, line, col, i),
                        message="Unterminated string literal.",
                        fix_hint='Add a closing `"` on the same line.',
                    )
                )
                break
            if string_failed:
                # Fail closed on first malformed string to avoid boundary smuggling
                break

            decoded = "".join(chars)
            tokens.append(
                Token(
                    TokenKind.STRING,
                    source[start_i:i],
                    decoded,
                    make_span(start_line, start_col, start_i, line, col, i),
                )
            )
            continue

        # Number literal: optional leading '-' followed by ASCII digit
        if _is_ascii_digit(ch) or (ch == "-" and i + 1 < n and _is_ascii_digit(source[i + 1])):
            if ch == "-":
                i += 1
                col += 1
            int_start = i
            while i < n and _is_ascii_digit(source[i]):
                i += 1
                col += 1
            int_digits = i - int_start

            is_decimal = False
            frac_digits = 0
            if i < n and source[i] == ".":
                is_decimal = True
                i += 1
                col += 1
                frac_start = i
                while i < n and _is_ascii_digit(source[i]):
                    i += 1
                    col += 1
                frac_digits = i - frac_start
                if frac_digits == 0:
                    diagnostics.append(
                        Diagnostic(
                            code="E_INVALID_NUMBER",
                            span=make_span(start_line, start_col, start_i, line, col, i),
                            message="Decimal literal requires digits after decimal point.",
                            fix_hint="Write e.g. 1.0 instead of 1.",
                        )
                    )
                    break

            # Reject trailing letters/dots (e.g., 1e400, 1.2.3, 123abc)
            if i < n and (_is_ident_start(source[i]) or source[i] == "."):
                while i < n and (_is_ident_continue(source[i]) or source[i] == "."):
                    if source.startswith("--", i):
                        break
                    i += 1
                    col += 1
                diagnostics.append(
                    Diagnostic(
                        code="E_INVALID_NUMBER",
                        span=make_span(start_line, start_col, start_i, line, col, i),
                        message=f"Malformed numeric literal {source[start_i:i]!r}.",
                        fix_hint="Use plain bounded integer or decimal literals (no scientific notation).",
                    )
                )
                break

            if (int_digits + frac_digits) > effective_policy.max_int_digits:
                diagnostics.append(
                    Diagnostic(
                        code="E_BOUND_NUMBER_MAGNITUDE",
                        span=make_span(start_line, start_col, start_i, line, col, i),
                        message=(
                            f"Numeric literal total digit count ({int_digits + frac_digits}) "
                            f"exceeds max_int_digits ({effective_policy.max_int_digits})."
                        ),
                        fix_hint="Keep numeric literals within declared digit bounds.",
                    )
                )
                break

            raw_num = source[start_i:i]
            span = make_span(start_line, start_col, start_i, line, col, i)
            if is_decimal:
                try:
                    dec_val = Decimal(raw_num)
                except InvalidOperation:
                    diagnostics.append(
                        Diagnostic(
                            code="E_INVALID_NUMBER",
                            span=span,
                            message=f"Invalid decimal literal {raw_num!r}.",
                        )
                    )
                    break
                if not dec_val.is_finite():
                    diagnostics.append(
                        Diagnostic(
                            code="E_INVALID_NUMBER",
                            span=span,
                            message=f"Non-finite decimal literal {raw_num!r} is not allowed.",
                        )
                    )
                    break
                tokens.append(Token(TokenKind.DECIMAL, raw_num, dec_val, span))
            else:
                tokens.append(Token(TokenKind.INT, raw_num, int(raw_num), span))
            continue

        # Identifier or boolean keyword
        if _is_ident_start(ch):
            i += 1
            col += 1
            while i < n and _is_ident_continue(source[i]):
                if source[i] == "-" and source.startswith("--", i):
                    break
                i += 1
                col += 1
            ident = source[start_i:i]
            span = make_span(start_line, start_col, start_i, line, col, i)
            if len(ident) > effective_policy.max_identifier_length:
                diagnostics.append(
                    Diagnostic(
                        code="E_BOUND_IDENTIFIER_LENGTH",
                        span=span,
                        message=(
                            f"Identifier length {len(ident)} exceeds max_identifier_length "
                            f"({effective_policy.max_identifier_length})."
                        ),
                        fix_hint="Shorten the identifier within declared bounds.",
                    )
                )
                break
            if ident == "true":
                tokens.append(Token(TokenKind.BOOL, ident, True, span))
            elif ident == "false":
                tokens.append(Token(TokenKind.BOOL, ident, False, span))
            else:
                tokens.append(Token(TokenKind.IDENT, ident, ident, span))
            continue

        # Unexpected character
        i += 1
        col += 1
        diagnostics.append(
            Diagnostic(
                code="E_UNEXPECTED_CHAR",
                span=make_span(start_line, start_col, start_i, line, col, i),
                message=f"Unexpected character {ch!r} (U+{ord(ch):04X}).",
                fix_hint="Check syntax against grammar/corkboard.ebnf.",
            )
        )
        break

    if diagnostics:
        return (), tuple(diagnostics)

    tokens.append(Token(TokenKind.EOF, "", None, make_span(line, col, i, line, col, i)))
    return tuple(tokens), ()
