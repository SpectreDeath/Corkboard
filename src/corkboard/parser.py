"""Stdlib recursive-descent parser for Corkboard v0 surface syntax."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

from corkboard import GRAMMAR_VERSION
from corkboard.ast import (
    Board,
    BoolLiteral,
    CardDecl,
    DecimalLiteral,
    Declaration,
    IntLiteral,
    IntervalLiteral,
    ListLiteral,
    LiteralNode,
    NumericLiteral,
    ParamAssign,
    ParamSpec,
    ParseResult,
    PinDecl,
    QuestionDecl,
    RelationDecl,
    StringDecl,
    StringLiteral,
    TermDecl,
)
from corkboard.diagnostics import Diagnostic, Span, Verdict, synthetic_span
from corkboard.lexer import RESERVED_UNIMPLEMENTED_KEYWORDS, Token, TokenKind, tokenize
from corkboard.limits import ParsePolicy, validate_policy

_CONSTRUCT_KEYWORDS: frozenset[str] = frozenset(
    {"board", "term", "pin", "relation", "string", "card", "question"}
)
_DISALLOWED_ID_KEYWORDS: frozenset[str] = (
    RESERVED_UNIMPLEMENTED_KEYWORDS | _CONSTRUCT_KEYWORDS
)


class _ParseAbort(Exception):
    """Internal control-flow exception for fail-closed parse aborts."""


def _span_union(start: Span, end: Span) -> Span:
    return Span(
        file=start.file,
        line=start.line,
        col=start.col,
        end_line=end.end_line,
        end_col=end.end_col,
        offset=start.offset,
        length=(end.offset + end.length) - start.offset,
    )


class _Parser:
    def __init__(
        self,
        tokens: tuple[Token, ...],
        policy: ParsePolicy,
        filename: str,
    ) -> None:
        self._tokens = tokens
        self._policy = policy
        self._filename = filename
        self._pos = 0
        self._depth = 0
        self.diagnostics: list[Diagnostic] = []

    @property
    def current(self) -> Token:
        return self._tokens[self._pos]

    def _advance(self) -> Token:
        tok = self._tokens[self._pos]
        if self._pos < len(self._tokens) - 1:
            self._pos += 1
        return tok

    def _fail(
        self,
        code: str,
        span: Span,
        message: str,
        fix_hint: str | None = None,
    ) -> None:
        self.diagnostics.append(
            Diagnostic(code=code, span=span, message=message, fix_hint=fix_hint)
        )
        raise _ParseAbort()

    def _expect_kind(self, kind: TokenKind, label: str) -> Token:
        tok = self.current
        if tok.kind is not kind:
            if tok.kind is TokenKind.EOF:
                self._fail(
                    "E_UNEXPECTED_EOF",
                    tok.span,
                    f"Unexpected end of file; expected {label}.",
                )
            self._fail(
                "E_UNEXPECTED_TOKEN",
                tok.span,
                f"Expected {label}, found {tok.text!r}.",
            )
        return self._advance()

    def _expect_keyword(self, keyword: str) -> Token:
        tok = self.current
        if tok.kind is TokenKind.IDENT and tok.text == keyword:
            return self._advance()
        if tok.kind is TokenKind.EOF:
            self._fail(
                "E_UNEXPECTED_EOF",
                tok.span,
                f"Unexpected end of file; expected keyword '{keyword}'.",
            )
        self._fail(
            "E_UNEXPECTED_TOKEN",
            tok.span,
            f"Expected keyword '{keyword}', found {tok.text!r}.",
        )
        raise AssertionError("unreachable")

    def _expect_ident(
        self,
        role: str,
        *,
        allow_keywords: bool = False,
        allow_construct_keywords: bool = False,
    ) -> Token:
        tok = self.current
        if tok.kind is not TokenKind.IDENT:
            if tok.kind is TokenKind.EOF:
                self._fail(
                    "E_UNEXPECTED_EOF",
                    tok.span,
                    f"Unexpected end of file; expected {role}.",
                )
            self._fail(
                "E_UNEXPECTED_TOKEN",
                tok.span,
                f"Expected {role} identifier, found {tok.text!r}.",
            )
        if not allow_keywords:
            if tok.text in RESERVED_UNIMPLEMENTED_KEYWORDS:
                self._fail(
                    "E_UNIMPLEMENTED_CONSTRUCT",
                    tok.span,
                    f"Keyword '{tok.text}' is reserved for a later milestone and cannot be used as {role}.",
                )
            if not allow_construct_keywords and tok.text in _DISALLOWED_ID_KEYWORDS:
                self._fail(
                    "E_RESERVED_KEYWORD",
                    tok.span,
                    f"Construct keyword '{tok.text}' cannot be used as {role}.",
                )
        return self._advance()

    def _expect_non_empty_string(self, field_name: str) -> Token:
        tok = self._expect_kind(TokenKind.STRING, f"string value for '{field_name}'")
        assert isinstance(tok.value, str)
        if tok.value.strip() == "":
            self._fail(
                "E_EMPTY_VALUE",
                tok.span,
                f"Field '{field_name}' cannot be empty or whitespace-only.",
                fix_hint=f"Provide a non-blank string for '{field_name}'.",
            )
        return tok

    def _enter_delimiter(self, kind: TokenKind, label: str) -> Token:
        tok = self._expect_kind(kind, label)
        self._depth += 1
        if self._depth > self._policy.max_nesting_depth:
            self._fail(
                "E_BOUND_NESTING_DEPTH",
                tok.span,
                f"Nesting depth {self._depth} exceeds max_nesting_depth ({self._policy.max_nesting_depth}).",
                fix_hint="Reduce block or list nesting depth.",
            )
        return tok

    def _exit_delimiter(self, kind: TokenKind, label: str) -> Token:
        tok = self._expect_kind(kind, label)
        self._depth -= 1
        return tok

    def parse_file_board(self) -> Board:
        # Linear pre-check on delimiter nesting to prevent stack exhaustion on brace bombs.
        depth = 0
        for tok in self._tokens:
            if tok.kind in (TokenKind.LBRACE, TokenKind.LBRACKET):
                depth += 1
                if depth > self._policy.max_nesting_depth:
                    self._fail(
                        "E_BOUND_NESTING_DEPTH",
                        tok.span,
                        f"Nesting depth {depth} exceeds max_nesting_depth ({self._policy.max_nesting_depth}).",
                        fix_hint="Reduce block or list nesting depth.",
                    )
            elif tok.kind in (TokenKind.RBRACE, TokenKind.RBRACKET):
                depth = max(0, depth - 1)

        tok = self.current
        if tok.kind is TokenKind.EOF:
            self._fail(
                "E_EMPTY_INPUT",
                tok.span,
                "Input is empty; expected a board declaration.",
                fix_hint='Start the file with: board <Name> version "0.1" { ... }',
            )
        if tok.kind is TokenKind.IDENT and tok.text in RESERVED_UNIMPLEMENTED_KEYWORDS:
            self._fail(
                "E_UNIMPLEMENTED_CONSTRUCT",
                tok.span,
                f"Construct '{tok.text}' is reserved and not yet implemented in v0.",
                fix_hint="Use v0 constructs only (board, term, pin, relation, string, card, question).",
            )
        if tok.kind is not TokenKind.IDENT or tok.text != "board":
            self._fail(
                "E_EXPECTED_BOARD",
                tok.span,
                f"Expected top-level 'board' declaration, found {tok.text!r}.",
                fix_hint='Start the file with: board <Name> version "0.1" { ... }',
            )

        board = self._parse_board()
        if self.current.kind is not TokenKind.EOF:
            self._fail(
                "E_TRAILING_GARBAGE",
                self.current.span,
                f"Unexpected trailing token {self.current.text!r} after board declaration.",
                fix_hint="Each file must contain exactly one board declaration.",
            )
        return board

    def _parse_board(self) -> Board:
        start_tok = self._expect_keyword("board")
        board_id_tok = self._expect_ident("board identifier")
        self._expect_keyword("version")
        version_tok = self._expect_non_empty_string("version")
        assert isinstance(version_tok.value, str)

        self._enter_delimiter(TokenKind.LBRACE, "'{'")
        declarations: list[Declaration] = []
        seen_ids: dict[str, Span] = {}

        while self.current.kind not in (TokenKind.RBRACE, TokenKind.EOF):
            if len(declarations) >= self._policy.max_declarations:
                self._fail(
                    "E_BOUND_DECLARATION_COUNT",
                    self.current.span,
                    f"Declaration count exceeds max_declarations ({self._policy.max_declarations}).",
                    fix_hint="Split the board or stay within declared resource bounds.",
                )
            decl = self._parse_declaration()
            if decl.id in seen_ids:
                first = seen_ids[decl.id]
                self._fail(
                    "E_DUPLICATE_ID",
                    decl.span,
                    f"Duplicate declaration id '{decl.id}' (first declared at line {first.line}, col {first.col}).",
                    fix_hint="Give every declaration in a board a unique exact identifier.",
                )
            seen_ids[decl.id] = decl.span
            declarations.append(decl)

        end_tok = self._exit_delimiter(TokenKind.RBRACE, "'}'")
        return Board(
            id=board_id_tok.text,
            version=version_tok.value,
            grammar_version=GRAMMAR_VERSION,
            declarations=tuple(declarations),
            span=_span_union(start_tok.span, end_tok.span),
        )

    def _parse_declaration(self) -> Declaration:
        tok = self.current
        if tok.kind is not TokenKind.IDENT:
            self._fail(
                "E_UNKNOWN_CONSTRUCT",
                tok.span,
                f"Expected declaration keyword, found {tok.text!r}.",
            )
        if tok.text in RESERVED_UNIMPLEMENTED_KEYWORDS:
            self._fail(
                "E_UNIMPLEMENTED_CONSTRUCT",
                tok.span,
                f"Construct '{tok.text}' is reserved and not yet implemented in v0.",
                fix_hint="Remove unimplemented constructs from v0 boards.",
            )
        if tok.text == "term":
            return self._parse_term()
        if tok.text == "pin":
            return self._parse_pin()
        if tok.text == "relation":
            return self._parse_relation()
        if tok.text == "string":
            return self._parse_string()
        if tok.text == "card":
            return self._parse_card()
        if tok.text == "question":
            return self._parse_question()

        self._fail(
            "E_UNKNOWN_CONSTRUCT",
            tok.span,
            f"Unknown construct '{tok.text}'.",
            fix_hint="Allowed v0 declarations: term, pin, relation, string, card, question.",
        )
        raise AssertionError("unreachable")

    def _parse_params_spec_block(self) -> tuple[ParamSpec, ...]:
        self._expect_keyword("params")
        self._enter_delimiter(TokenKind.LBRACE, "'{'")
        specs: list[ParamSpec] = []
        seen: set[str] = set()
        while self.current.kind not in (TokenKind.RBRACE, TokenKind.EOF):
            name_tok = self._expect_ident("parameter name")
            if name_tok.text in seen:
                self._fail(
                    "E_DUPLICATE_KEY",
                    name_tok.span,
                    f"Duplicate parameter declaration '{name_tok.text}'.",
                )
            seen.add(name_tok.text)
            self._expect_kind(TokenKind.COLON, "':'")
            type_tok = self._expect_ident("parameter type slot", allow_construct_keywords=True)
            specs.append(
                ParamSpec(
                    name=name_tok.text,
                    type_slot=type_tok.text,
                    span=_span_union(name_tok.span, type_tok.span),
                )
            )
        self._exit_delimiter(TokenKind.RBRACE, "'}'")
        return tuple(specs)

    def _parse_param_assign_block(self) -> tuple[tuple[ParamAssign, ...], Token]:
        self._enter_delimiter(TokenKind.LBRACE, "'{'")
        assigns: list[ParamAssign] = []
        seen: set[str] = set()
        while self.current.kind not in (TokenKind.RBRACE, TokenKind.EOF):
            name_tok = self._expect_ident("parameter name")
            if name_tok.text in seen:
                self._fail(
                    "E_DUPLICATE_KEY",
                    name_tok.span,
                    f"Duplicate parameter key '{name_tok.text}'.",
                )
            seen.add(name_tok.text)
            self._expect_kind(TokenKind.COLON, "':'")
            value = self._parse_literal()
            assigns.append(
                ParamAssign(
                    name=name_tok.text,
                    value=value,
                    span=_span_union(name_tok.span, value.span),
                )
            )
        end_tok = self._exit_delimiter(TokenKind.RBRACE, "'}'")
        return tuple(assigns), end_tok

    def _parse_term(self) -> TermDecl:
        start_tok = self._expect_keyword("term")
        id_tok = self._expect_ident("term identifier")
        self._enter_delimiter(TokenKind.LBRACE, "'{'")

        genus: str | None = None
        differentia: str | None = None
        definition: str | None = None
        params: tuple[ParamSpec, ...] = ()
        seen_keys: set[str] = set()

        while self.current.kind not in (TokenKind.RBRACE, TokenKind.EOF):
            key_tok = self._expect_ident("term field", allow_keywords=True)
            key = key_tok.text
            if key in RESERVED_UNIMPLEMENTED_KEYWORDS:
                self._fail(
                    "E_UNIMPLEMENTED_CONSTRUCT",
                    key_tok.span,
                    f"Reserved keyword '{key}' is not implemented in v0.",
                )
            if key in seen_keys:
                self._fail(
                    "E_DUPLICATE_KEY",
                    key_tok.span,
                    f"Duplicate field '{key}' in term '{id_tok.text}'.",
                )
            if key == "is-a":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                genus = self._expect_ident("genus term identifier").text
            elif key == "differentia":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                val_tok = self._expect_non_empty_string("differentia")
                assert isinstance(val_tok.value, str)
                differentia = val_tok.value
            elif key == "definition":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                val_tok = self._expect_non_empty_string("definition")
                assert isinstance(val_tok.value, str)
                definition = val_tok.value
            elif key == "params":
                seen_keys.add(key)
                # Rewind 1 so _parse_params_spec_block consumes 'params'
                self._pos -= 1
                params = self._parse_params_spec_block()
            else:
                self._fail(
                    "E_UNKNOWN_KEY",
                    key_tok.span,
                    f"Unknown field '{key}' in term '{id_tok.text}'.",
                    fix_hint="Allowed term fields: is-a, differentia, definition, params.",
                )

        end_tok = self._exit_delimiter(TokenKind.RBRACE, "'}'")
        full_span = _span_union(start_tok.span, end_tok.span)
        if genus is None and differentia is None and definition is None:
            self._fail(
                "E_EMPTY_TERM",
                full_span,
                f"Term '{id_tok.text}' has no genus (is-a), differentia, or definition; label-only terms are malformed.",
                fix_hint="Provide at least 'differentia', 'definition', or 'is-a'.",
            )
        return TermDecl(
            id=id_tok.text,
            genus=genus,
            differentia=differentia,
            definition=definition,
            params=params,
            span=full_span,
        )

    def _parse_pin(self) -> PinDecl:
        start_tok = self._expect_keyword("pin")
        id_tok = self._expect_ident("pin identifier")
        self._expect_keyword("of")
        term_tok = self._expect_ident("pin term identifier")
        params, end_tok = self._parse_param_assign_block()
        return PinDecl(
            id=id_tok.text,
            term=term_tok.text,
            params=params,
            span=_span_union(start_tok.span, end_tok.span),
        )

    def _parse_relation(self) -> RelationDecl:
        start_tok = self._expect_keyword("relation")
        id_tok = self._expect_ident("relation identifier")
        self._enter_delimiter(TokenKind.LBRACE, "'{'")

        domain: str | None = None
        range_: str | None = None
        cardinality: str | None = None
        params: tuple[ParamSpec, ...] = ()
        seen_keys: set[str] = set()

        while self.current.kind not in (TokenKind.RBRACE, TokenKind.EOF):
            key_tok = self._expect_ident("relation field", allow_keywords=True)
            key = key_tok.text
            if key in RESERVED_UNIMPLEMENTED_KEYWORDS:
                self._fail(
                    "E_UNIMPLEMENTED_CONSTRUCT",
                    key_tok.span,
                    f"Reserved keyword '{key}' is not implemented in v0.",
                )
            if key in seen_keys:
                self._fail(
                    "E_DUPLICATE_KEY",
                    key_tok.span,
                    f"Duplicate field '{key}' in relation '{id_tok.text}'.",
                )
            if key == "domain":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                domain = self._expect_ident("domain term identifier").text
            elif key == "range":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                range_ = self._expect_ident("range term identifier").text
            elif key == "cardinality":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                card_tok = self._expect_non_empty_string("cardinality")
                assert isinstance(card_tok.value, str)
                cardinality = card_tok.value
            elif key == "params":
                seen_keys.add(key)
                self._pos -= 1
                params = self._parse_params_spec_block()
            else:
                self._fail(
                    "E_UNKNOWN_KEY",
                    key_tok.span,
                    f"Unknown field '{key}' in relation '{id_tok.text}'.",
                    fix_hint="Allowed relation fields: domain, range, cardinality, params.",
                )

        end_tok = self._exit_delimiter(TokenKind.RBRACE, "'}'")
        full_span = _span_union(start_tok.span, end_tok.span)
        missing = [
            f
            for f, val in (("domain", domain), ("range", range_), ("cardinality", cardinality))
            if val is None
        ]
        if missing:
            self._fail(
                "E_MISSING_REQUIRED_FIELD",
                full_span,
                f"Relation '{id_tok.text}' is missing required field(s): {', '.join(missing)}.",
            )
        assert domain is not None and range_ is not None and cardinality is not None
        return RelationDecl(
            id=id_tok.text,
            domain=domain,
            range=range_,
            cardinality=cardinality,
            params=params,
            span=full_span,
        )

    def _parse_string(self) -> StringDecl:
        start_tok = self._expect_keyword("string")
        id_tok = self._expect_ident("string edge identifier")
        self._expect_kind(TokenKind.COLON, "':'")
        src_tok = self._expect_ident("source pin identifier")
        self._expect_kind(TokenKind.DASH_DASH, "'--'")
        rel_tok = self._expect_ident("relation identifier")
        self._expect_kind(TokenKind.ARROW, "'-->'")
        dst_tok = self._expect_ident("target pin identifier")

        params: tuple[ParamAssign, ...] = ()
        end_span = dst_tok.span
        if self.current.kind is TokenKind.LBRACE:
            params, end_tok = self._parse_param_assign_block()
            end_span = end_tok.span

        return StringDecl(
            id=id_tok.text,
            source_pin=src_tok.text,
            relation=rel_tok.text,
            target_pin=dst_tok.text,
            params=params,
            span=_span_union(start_tok.span, end_span),
        )

    def _parse_card(self) -> CardDecl:
        start_tok = self._expect_keyword("card")
        id_tok = self._expect_ident("card identifier")
        self._expect_keyword("about")
        about_tok = self._expect_ident("card target identifier")
        self._enter_delimiter(TokenKind.LBRACE, "'{'")

        source_val: str | None = None
        confidence: IntervalLiteral | None = None
        valid: str | None = None
        optional_fields: dict[str, str | None] = {
            "activity": None,
            "agent": None,
            "learned": None,
            "basis": None,
            "status": None,
        }
        seen_keys: set[str] = set()

        while self.current.kind not in (TokenKind.RBRACE, TokenKind.EOF):
            key_tok = self._expect_ident("card field", allow_keywords=True)
            key = key_tok.text
            if key in RESERVED_UNIMPLEMENTED_KEYWORDS:
                self._fail(
                    "E_UNIMPLEMENTED_CONSTRUCT",
                    key_tok.span,
                    f"Reserved keyword '{key}' is not implemented in v0.",
                )
            if key in seen_keys:
                self._fail(
                    "E_DUPLICATE_KEY",
                    key_tok.span,
                    f"Duplicate field '{key}' in card '{id_tok.text}'.",
                )
            if key == "source":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                tok = self._expect_non_empty_string("source")
                assert isinstance(tok.value, str)
                source_val = tok.value
            elif key == "confidence":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                confidence = self._parse_interval_literal()
            elif key == "valid":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                tok = self._expect_non_empty_string("valid")
                assert isinstance(tok.value, str)
                valid = tok.value
            elif key in optional_fields:
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                tok = self._expect_non_empty_string(key)
                assert isinstance(tok.value, str)
                optional_fields[key] = tok.value
            else:
                self._fail(
                    "E_UNKNOWN_KEY",
                    key_tok.span,
                    f"Unknown field '{key}' in card '{id_tok.text}'.",
                    fix_hint="Allowed card fields: source, confidence, valid, activity, agent, learned, basis, status.",
                )

        end_tok = self._exit_delimiter(TokenKind.RBRACE, "'}'")
        full_span = _span_union(start_tok.span, end_tok.span)
        missing = [
            f
            for f, val in (("source", source_val), ("confidence", confidence), ("valid", valid))
            if val is None
        ]
        if missing:
            self._fail(
                "E_MISSING_REQUIRED_FIELD",
                full_span,
                f"Card '{id_tok.text}' is missing required field(s): {', '.join(missing)}.",
            )
        assert source_val is not None and confidence is not None and valid is not None
        return CardDecl(
            id=id_tok.text,
            about=about_tok.text,
            source=source_val,
            confidence=confidence,
            valid=valid,
            activity=optional_fields["activity"],
            agent=optional_fields["agent"],
            learned=optional_fields["learned"],
            basis=optional_fields["basis"],
            status=optional_fields["status"],
            span=full_span,
        )

    def _parse_question(self) -> QuestionDecl:
        start_tok = self._expect_keyword("question")
        id_tok = self._expect_ident("question identifier")
        self._enter_delimiter(TokenKind.LBRACE, "'{'")

        text_val: str | None = None
        answers_with: tuple[str, ...] | None = None
        seen_keys: set[str] = set()

        while self.current.kind not in (TokenKind.RBRACE, TokenKind.EOF):
            key_tok = self._expect_ident("question field", allow_keywords=True)
            key = key_tok.text
            if key in RESERVED_UNIMPLEMENTED_KEYWORDS:
                self._fail(
                    "E_UNIMPLEMENTED_CONSTRUCT",
                    key_tok.span,
                    f"Reserved keyword '{key}' is not implemented in v0.",
                )
            if key in seen_keys:
                self._fail(
                    "E_DUPLICATE_KEY",
                    key_tok.span,
                    f"Duplicate field '{key}' in question '{id_tok.text}'.",
                )
            if key == "text":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                tok = self._expect_non_empty_string("text")
                assert isinstance(tok.value, str)
                text_val = tok.value
            elif key == "answers-with":
                seen_keys.add(key)
                self._expect_kind(TokenKind.COLON, "':'")
                answers_with = self._parse_id_list()
            else:
                self._fail(
                    "E_UNKNOWN_KEY",
                    key_tok.span,
                    f"Unknown field '{key}' in question '{id_tok.text}'.",
                    fix_hint="Allowed question fields: text, answers-with.",
                )

        end_tok = self._exit_delimiter(TokenKind.RBRACE, "'}'")
        full_span = _span_union(start_tok.span, end_tok.span)
        missing = [
            f
            for f, val in (("text", text_val), ("answers-with", answers_with))
            if val is None
        ]
        if missing:
            self._fail(
                "E_MISSING_REQUIRED_FIELD",
                full_span,
                f"Question '{id_tok.text}' is missing required field(s): {', '.join(missing)}.",
            )
        assert text_val is not None and answers_with is not None
        return QuestionDecl(
            id=id_tok.text,
            text=text_val,
            answers_with=answers_with,
            span=full_span,
        )

    def _parse_id_list(self) -> tuple[str, ...]:
        self._enter_delimiter(TokenKind.LBRACKET, "'['")
        items: list[str] = []
        seen: set[str] = set()
        if self.current.kind is not TokenKind.RBRACKET:
            first_tok = self._expect_ident("reference identifier")
            seen.add(first_tok.text)
            items.append(first_tok.text)
            while self.current.kind is TokenKind.COMMA:
                self._advance()
                next_tok = self._expect_ident("reference identifier")
                if next_tok.text in seen:
                    self._fail(
                        "E_DUPLICATE_REFERENCE",
                        next_tok.span,
                        f"Duplicate reference '{next_tok.text}' in reference list.",
                        fix_hint="List each referenced identifier at most once.",
                    )
                seen.add(next_tok.text)
                items.append(next_tok.text)
        self._exit_delimiter(TokenKind.RBRACKET, "']'")
        return tuple(items)

    def _parse_numeric_literal(self) -> NumericLiteral:
        tok = self.current
        if tok.kind is TokenKind.INT:
            self._advance()
            assert isinstance(tok.value, int) and not isinstance(tok.value, bool)
            return IntLiteral(value=tok.value, span=tok.span)
        if tok.kind is TokenKind.DECIMAL:
            self._advance()
            assert isinstance(tok.value, Decimal)
            return DecimalLiteral(raw=tok.text, value=tok.value, span=tok.span)
        self._fail(
            "E_INVALID_INTERVAL",
            tok.span,
            f"Expected numeric literal in interval, found {tok.text!r}.",
            fix_hint="Use finite numbers such as [0.8, 0.95].",
        )
        raise AssertionError("unreachable")

    def _parse_interval_literal(self) -> IntervalLiteral:
        start_tok = self._enter_delimiter(TokenKind.LBRACKET, "'['")
        lower = self._parse_numeric_literal()
        if self.current.kind is not TokenKind.COMMA:
            self._fail(
                "E_INVALID_INTERVAL",
                self.current.span,
                f"Interval literal requires two comma-separated numbers, found {self.current.text!r}.",
                fix_hint="Write intervals as [lower, upper].",
            )
        self._advance()
        upper = self._parse_numeric_literal()
        if self.current.kind is not TokenKind.RBRACKET:
            self._fail(
                "E_INVALID_INTERVAL",
                self.current.span,
                f"Interval literal must contain exactly two numbers, found {self.current.text!r}.",
                fix_hint="Write intervals as [lower, upper].",
            )
        end_tok = self._exit_delimiter(TokenKind.RBRACKET, "']'")
        return IntervalLiteral(
            lower=lower,
            upper=upper,
            span=_span_union(start_tok.span, end_tok.span),
        )

    def _parse_literal(self) -> LiteralNode:
        tok = self.current
        if tok.kind is TokenKind.STRING:
            self._advance()
            assert isinstance(tok.value, str)
            return StringLiteral(value=tok.value, span=tok.span)
        if tok.kind is TokenKind.INT:
            self._advance()
            assert isinstance(tok.value, int) and not isinstance(tok.value, bool)
            return IntLiteral(value=tok.value, span=tok.span)
        if tok.kind is TokenKind.DECIMAL:
            self._advance()
            assert isinstance(tok.value, Decimal)
            return DecimalLiteral(raw=tok.text, value=tok.value, span=tok.span)
        if tok.kind is TokenKind.BOOL:
            self._advance()
            assert isinstance(tok.value, bool)
            return BoolLiteral(value=tok.value, span=tok.span)
        if tok.kind is TokenKind.LBRACKET:
            start_tok = self._enter_delimiter(TokenKind.LBRACKET, "'['")
            items: list[LiteralNode] = []
            if self.current.kind is not TokenKind.RBRACKET:
                items.append(self._parse_literal())
                while self.current.kind is TokenKind.COMMA:
                    self._advance()
                    items.append(self._parse_literal())
            end_tok = self._exit_delimiter(TokenKind.RBRACKET, "']'")
            return ListLiteral(
                items=tuple(items),
                span=_span_union(start_tok.span, end_tok.span),
            )
        self._fail(
            "E_INVALID_LITERAL",
            tok.span,
            f"Invalid literal value {tok.text!r}.",
            fix_hint="Allowed literals: string, bounded int/decimal, true/false, or list [...].",
        )
        raise AssertionError("unreachable")


def parse_source(
    source: str,
    filename: str = "<input>",
    policy: Mapping[str, Any] | ParsePolicy | None = None,
) -> ParseResult:
    """Parse Corkboard v0 source text into an immutable AST or fail-closed diagnostics."""
    effective_policy, policy_diags = validate_policy(policy, filename=filename)
    if effective_policy is None:
        return ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=policy_diags,
            counts=Board.empty_counts(),
            absence_claimable=False,
        )

    tokens, lex_diags = tokenize(source, filename=filename, policy=effective_policy)
    if lex_diags:
        return ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=lex_diags,
            counts=Board.empty_counts(),
            absence_claimable=False,
        )

    parser = _Parser(tokens=tokens, policy=effective_policy, filename=filename)
    try:
        board = parser.parse_file_board()
    except _ParseAbort:
        return ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=tuple(parser.diagnostics),
            counts=Board.empty_counts(),
            absence_claimable=False,
        )

    counts = board.derived_counts()
    verdict = Verdict.UNKNOWN if counts["declarations"] == 0 else Verdict.COMPLETE
    return ParseResult(
        verdict=verdict,
        board=board,
        diagnostics=(),
        counts=counts,
        absence_claimable=False,
    )


def parse_file(
    path: Path | str,
    policy: Mapping[str, Any] | ParsePolicy | None = None,
) -> ParseResult:
    """Read and parse a UTF-8 Corkboard file with pre-read size bound enforcement."""
    if not isinstance(path, (Path, str)):
        return ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=(
                Diagnostic(
                    code="E_IO_ERROR",
                    span=synthetic_span("<file>"),
                    message=f"File path must be str or Path, got {type(path).__name__}.",
                ),
            ),
            counts=Board.empty_counts(),
            absence_claimable=False,
        )

    file_path = Path(path)
    filename = str(file_path)

    effective_policy, policy_diags = validate_policy(policy, filename=filename)
    if effective_policy is None:
        return ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=policy_diags,
            counts=Board.empty_counts(),
            absence_claimable=False,
        )

    try:
        stat = file_path.stat()
    except OSError as exc:
        return ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=(
                Diagnostic(
                    code="E_IO_ERROR",
                    span=synthetic_span(filename),
                    message=f"Unable to read file '{filename}': {exc}.",
                ),
            ),
            counts=Board.empty_counts(),
            absence_claimable=False,
        )

    if not file_path.is_file():
        return ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=(
                Diagnostic(
                    code="E_IO_ERROR",
                    span=synthetic_span(filename),
                    message=f"Path '{filename}' is not a regular file.",
                ),
            ),
            counts=Board.empty_counts(),
            absence_claimable=False,
        )

    if stat.st_size > effective_policy.max_input_bytes:
        return ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=(
                Diagnostic(
                    code="E_BOUND_INPUT_SIZE",
                    span=synthetic_span(filename),
                    message=(
                        f"File size {stat.st_size} bytes exceeds max_input_bytes "
                        f"({effective_policy.max_input_bytes})."
                    ),
                    fix_hint="Split the model or stay within declared resource bounds.",
                ),
            ),
            counts=Board.empty_counts(),
            absence_claimable=False,
        )

    try:
        raw_bytes = file_path.read_bytes()
    except OSError as exc:
        return ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=(
                Diagnostic(
                    code="E_IO_ERROR",
                    span=synthetic_span(filename),
                    message=f"Unable to read file '{filename}': {exc}.",
                ),
            ),
            counts=Board.empty_counts(),
            absence_claimable=False,
        )

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        return ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=(
                Diagnostic(
                    code="E_INVALID_UTF8",
                    span=synthetic_span(filename),
                    message=f"File '{filename}' is not valid UTF-8: {exc}.",
                    fix_hint="Save the file as UTF-8 without BOM.",
                ),
            ),
            counts=Board.empty_counts(),
            absence_claimable=False,
        )

    return parse_source(text, filename=filename, policy=effective_policy)
