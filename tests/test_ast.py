from __future__ import annotations

import dataclasses
from decimal import Decimal
import unittest

from corkboard import GRAMMAR_VERSION
from corkboard.ast import (
    Board,
    BoolLiteral,
    CardDecl,
    DecimalLiteral,
    IntLiteral,
    IntervalLiteral,
    ListLiteral,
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
from corkboard.diagnostics import Diagnostic, Span, Verdict


def _span() -> Span:
    return Span("test.cb", 1, 1, 1, 2, 0, 1)


class AstTests(unittest.TestCase):
    def test_ast_nodes_are_frozen_and_carry_spans(self) -> None:
        s = _span()
        term = TermDecl(
            id="Book",
            genus="Work",
            differentia="A bound work.",
            definition=None,
            params=(ParamSpec("title", "string", s),),
            span=s,
        )
        pin = PinDecl(
            id="book_1",
            term="Book",
            params=(ParamAssign("title", StringLiteral("Taxonomy", s), s),),
            span=s,
        )
        rel = RelationDecl(
            id="authored_by",
            domain="Book",
            range="Author",
            cardinality="many-to-many",
            params=(),
            span=s,
        )
        edge = StringDecl(
            id="edge_1",
            source_pin="book_1",
            relation="authored_by",
            target_pin="author_1",
            params=(),
            span=s,
        )
        card = CardDecl(
            id="card_1",
            about="edge_1",
            source="Catalogue",
            confidence=IntervalLiteral(
                DecimalLiteral("0.8", Decimal("0.8"), s),
                DecimalLiteral("0.9", Decimal("0.9"), s),
                s,
            ),
            valid="2024-01-01/open",
            activity=None,
            agent=None,
            learned=None,
            basis=None,
            status=None,
            span=s,
        )
        question = QuestionDecl(
            id="cq_1",
            text="Who wrote book_1?",
            answers_with=("book_1", "edge_1"),
            span=s,
        )
        board = Board(
            id="Catalogue",
            version="0.1",
            grammar_version=GRAMMAR_VERSION,
            declarations=(term, pin, rel, edge, card, question),
            span=s,
        )

        with self.assertRaises(dataclasses.FrozenInstanceError):
            term.id = "Other"  # type: ignore[misc]
        with self.assertRaises(dataclasses.FrozenInstanceError):
            board.id = "Other"  # type: ignore[misc]

        self.assertEqual(
            board.derived_counts(),
            {
                "declarations": 6,
                "terms": 1,
                "pins": 1,
                "relations": 1,
                "strings": 1,
                "cards": 1,
                "questions": 1,
            },
        )
        self.assertIsInstance(IntLiteral(42, s), IntLiteral)
        self.assertIsInstance(BoolLiteral(False, s), BoolLiteral)
        self.assertIsInstance(ListLiteral((), s), ListLiteral)

    def test_parse_result_enforces_honesty_invariants(self) -> None:
        s = _span()
        diag = Diagnostic("E_SYNTAX", s, "bad syntax")
        empty_board = Board("Empty", "0.1", GRAMMAR_VERSION, (), s)
        one_term = Board(
            "One",
            "0.1",
            GRAMMAR_VERSION,
            (TermDecl("Work", None, "A creation.", None, (), s),),
            s,
        )

        # Cannot claim COMPLETE with diagnostics
        with self.assertRaises(ValueError):
            ParseResult(
                verdict=Verdict.COMPLETE,
                board=one_term,
                diagnostics=(diag,),
                counts=one_term.derived_counts(),
                absence_claimable=False,
            )

        # Cannot claim COMPLETE with zero declarations
        with self.assertRaises(ValueError):
            ParseResult(
                verdict=Verdict.COMPLETE,
                board=empty_board,
                diagnostics=(),
                counts=empty_board.derived_counts(),
                absence_claimable=False,
            )

        # Cannot claim COMPLETE with forged/mismatched counts
        with self.assertRaises(ValueError):
            ParseResult(
                verdict=Verdict.COMPLETE,
                board=one_term,
                diagnostics=(),
                counts={"declarations": 99, "terms": 99, "pins": 0, "relations": 0, "strings": 0, "cards": 0, "questions": 0},
                absence_claimable=False,
            )

        # Cannot claim BLOCKED without diagnostics
        with self.assertRaises(ValueError):
            ParseResult(
                verdict=Verdict.BLOCKED,
                board=None,
                diagnostics=(),
                counts=Board.empty_counts(),
                absence_claimable=False,
            )

        # Cannot claim absence_claimable=True from parser alone
        with self.assertRaises(ValueError):
            ParseResult(
                verdict=Verdict.COMPLETE,
                board=one_term,
                diagnostics=(),
                counts=one_term.derived_counts(),
                absence_claimable=True,
            )

    def test_parse_result_counts_and_diagnostics_are_immutable(self) -> None:
        s = _span()
        one_term = Board(
            "One",
            "0.1",
            GRAMMAR_VERSION,
            (TermDecl("Work", None, "A creation.", None, (), s),),
            s,
        )
        res = ParseResult(
            verdict=Verdict.COMPLETE,
            board=one_term,
            diagnostics=(),
            counts=one_term.derived_counts(),
            absence_claimable=False,
        )
        with self.assertRaises(TypeError):
            res.counts["declarations"] = 999  # type: ignore[index]

        diag = Diagnostic("E_SYNTAX", s, "bad")
        diag_list = [diag]
        res_blocked = ParseResult(
            verdict=Verdict.BLOCKED,
            board=None,
            diagnostics=diag_list,  # type: ignore[arg-type]
            counts=Board.empty_counts(),
            absence_claimable=False,
        )
        diag_list.clear()
        self.assertIsInstance(res_blocked.diagnostics, tuple)
        self.assertEqual(len(res_blocked.diagnostics), 1)

    def test_parse_result_guards_unknown_and_partial_verdicts(self) -> None:
        s = _span()
        one_term = Board(
            "One",
            "0.1",
            GRAMMAR_VERSION,
            (TermDecl("Work", None, "A creation.", None, (), s),),
            s,
        )
        # UNKNOWN without board is invalid
        with self.assertRaises(ValueError):
            ParseResult(
                verdict=Verdict.UNKNOWN,
                board=None,
                diagnostics=(),
                counts=Board.empty_counts(),
                absence_claimable=False,
            )
        # UNKNOWN with non-empty declarations is invalid for v0 parser
        with self.assertRaises(ValueError):
            ParseResult(
                verdict=Verdict.UNKNOWN,
                board=one_term,
                diagnostics=(),
                counts=one_term.derived_counts(),
                absence_claimable=False,
            )
        # PARTIAL without board or diagnostics is invalid
        with self.assertRaises(ValueError):
            ParseResult(
                verdict=Verdict.PARTIAL,
                board=None,
                diagnostics=(),
                counts=Board.empty_counts(),
                absence_claimable=False,
            )


if __name__ == "__main__":
    unittest.main()
