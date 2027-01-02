"""Immutable span-bearing AST/IR dataclasses for Corkboard v0."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Any, Union

from corkboard.diagnostics import Diagnostic, Span, Verdict


@dataclass(frozen=True)
class StringLiteral:
    value: str
    span: Span


@dataclass(frozen=True)
class IntLiteral:
    value: int
    span: Span


@dataclass(frozen=True)
class DecimalLiteral:
    raw: str
    value: Decimal
    span: Span


@dataclass(frozen=True)
class BoolLiteral:
    value: bool
    span: Span


NumericLiteral = Union[IntLiteral, DecimalLiteral]


@dataclass(frozen=True)
class IntervalLiteral:
    lower: NumericLiteral
    upper: NumericLiteral
    span: Span


@dataclass(frozen=True)
class ListLiteral:
    items: tuple[LiteralNode, ...]
    span: Span


LiteralNode = Union[
    StringLiteral,
    IntLiteral,
    DecimalLiteral,
    BoolLiteral,
    IntervalLiteral,
    ListLiteral,
]


@dataclass(frozen=True)
class ParamSpec:
    name: str
    type_slot: str
    span: Span


@dataclass(frozen=True)
class ParamAssign:
    name: str
    value: LiteralNode
    span: Span


@dataclass(frozen=True)
class TermDecl:
    id: str
    genus: str | None
    differentia: str | None
    definition: str | None
    params: tuple[ParamSpec, ...]
    span: Span


@dataclass(frozen=True)
class PinDecl:
    id: str
    term: str
    params: tuple[ParamAssign, ...]
    span: Span


@dataclass(frozen=True)
class RelationDecl:
    id: str
    domain: str
    range: str
    cardinality: str
    params: tuple[ParamSpec, ...]
    span: Span


@dataclass(frozen=True)
class StringDecl:
    id: str
    source_pin: str
    relation: str
    target_pin: str
    params: tuple[ParamAssign, ...]
    span: Span


@dataclass(frozen=True)
class CardDecl:
    id: str
    about: str
    source: str
    confidence: IntervalLiteral
    valid: str
    activity: str | None
    agent: str | None
    learned: str | None
    basis: str | None
    status: str | None
    span: Span


@dataclass(frozen=True)
class QuestionDecl:
    id: str
    text: str
    answers_with: tuple[str, ...]
    span: Span


Declaration = Union[
    TermDecl,
    PinDecl,
    RelationDecl,
    StringDecl,
    CardDecl,
    QuestionDecl,
]


@dataclass(frozen=True)
class Board:
    id: str
    version: str
    grammar_version: str
    declarations: tuple[Declaration, ...]
    span: Span

    @staticmethod
    def empty_counts() -> dict[str, int]:
        return {
            "declarations": 0,
            "terms": 0,
            "pins": 0,
            "relations": 0,
            "strings": 0,
            "cards": 0,
            "questions": 0,
        }

    @property
    def terms(self) -> tuple[TermDecl, ...]:
        return tuple(d for d in self.declarations if isinstance(d, TermDecl))

    @property
    def pins(self) -> tuple[PinDecl, ...]:
        return tuple(d for d in self.declarations if isinstance(d, PinDecl))

    @property
    def relations(self) -> tuple[RelationDecl, ...]:
        return tuple(d for d in self.declarations if isinstance(d, RelationDecl))

    @property
    def strings(self) -> tuple[StringDecl, ...]:
        return tuple(d for d in self.declarations if isinstance(d, StringDecl))

    @property
    def cards(self) -> tuple[CardDecl, ...]:
        return tuple(d for d in self.declarations if isinstance(d, CardDecl))

    @property
    def questions(self) -> tuple[QuestionDecl, ...]:
        return tuple(d for d in self.declarations if isinstance(d, QuestionDecl))

    def derived_counts(self) -> dict[str, int]:
        return {
            "declarations": len(self.declarations),
            "terms": len(self.terms),
            "pins": len(self.pins),
            "relations": len(self.relations),
            "strings": len(self.strings),
            "cards": len(self.cards),
            "questions": len(self.questions),
        }


@dataclass(frozen=True)
class ParseResult:
    verdict: Verdict
    board: Board | None
    diagnostics: tuple[Diagnostic, ...]
    counts: Mapping[str, int]
    absence_claimable: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.absence_claimable, bool):
            raise ValueError("absence_claimable must be a bool.")
        if self.absence_claimable:
            raise ValueError(
                "Parser-only results cannot assert absence_claimable=True."
            )
        if not isinstance(self.verdict, Verdict):
            raise ValueError("verdict must be a Verdict enum member.")

        if isinstance(self.diagnostics, (str, bytes)) or not hasattr(self.diagnostics, "__iter__"):
            raise ValueError("diagnostics must be a sequence of Diagnostic records.")
        frozen_diags = tuple(self.diagnostics)
        if not all(isinstance(d, Diagnostic) for d in frozen_diags):
            raise ValueError("diagnostics must contain only Diagnostic instances.")
        object.__setattr__(self, "diagnostics", frozen_diags)

        expected_counts = (
            self.board.derived_counts()
            if self.board is not None
            else Board.empty_counts()
        )
        if dict(self.counts) != expected_counts:
            raise ValueError(
                f"ParseResult counts {dict(self.counts)!r} do not match derived counts {expected_counts!r}."
            )
        # Freeze counts mapping so callers cannot mutate after construction
        object.__setattr__(self, "counts", MappingProxyType(dict(expected_counts)))

        if self.verdict is Verdict.COMPLETE:
            if self.board is None:
                raise ValueError("COMPLETE verdict requires a parsed Board.")
            if self.diagnostics:
                raise ValueError("COMPLETE verdict cannot carry diagnostics.")
            if len(self.board.declarations) == 0:
                raise ValueError(
                    "Zero-declaration board cannot carry verdict COMPLETE."
                )
        elif self.verdict is Verdict.BLOCKED:
            if self.board is not None:
                raise ValueError("BLOCKED verdict must not expose a Board.")
            if not self.diagnostics:
                raise ValueError("BLOCKED verdict requires at least one Diagnostic.")
        elif self.verdict is Verdict.UNKNOWN:
            if self.board is None:
                raise ValueError("UNKNOWN verdict requires a parsed Board.")
            if self.diagnostics:
                raise ValueError("UNKNOWN verdict cannot hide syntax diagnostics.")
            if len(self.board.declarations) != 0:
                raise ValueError("UNKNOWN parser verdict requires zero declarations.")
        elif self.verdict is Verdict.PARTIAL:
            if self.board is None or not self.diagnostics:
                raise ValueError("PARTIAL verdict requires both a Board and diagnostics.")

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "board_id": self.board.id if self.board is not None else None,
            "board_version": self.board.version if self.board is not None else None,
            "grammar_version": (
                self.board.grammar_version if self.board is not None else None
            ),
            "counts": dict(self.counts),
            "absence_claimable": self.absence_claimable,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
        }
