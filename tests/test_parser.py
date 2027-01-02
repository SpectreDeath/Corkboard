from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from corkboard import GRAMMAR_VERSION
from corkboard.ast import (
    BoolLiteral,
    DecimalLiteral,
    IntLiteral,
    ListLiteral,
    StringLiteral,
)
from corkboard.diagnostics import Verdict
from corkboard.parser import parse_file, parse_source

FULL_BOARD = """
# Library catalogue board
board LibraryCatalogue version "0.1" {
    term Work {
        differentia: "An intellectual or artistic creation."
    }

    term Book {
        is-a: Work
        differentia: "A Work published as paginated volumes."
        definition: "A written or printed work."
        params {
            title: string
            year: int
            in_print: bool
        }
    }

    term Author {
        differentia: "An agent credited with creating a Work."
        params {
            display_name: string
        }
    }

    relation authored_by {
        domain: Book
        range: Author
        cardinality: "many-to-many"
    }

    pin book_001 of Book {
        title: "Introduction to Taxonomy"
        year: 2024
        in_print: true
        tags: ["reference", "taxonomy"]
    }

    pin author_001 of Author {
        display_name: "A. Researcher"
    }

    string edge_001: book_001 --authored_by--> author_001 {
        role: "primary"
    }

    card card_001 about edge_001 {
        source: "Catalogue record CAT-2024-001"
        confidence: [0.85, 0.95]
        valid: "2024-01-01/open"
        activity: "catalogue_ingest"
        agent: "librarian_01"
    }

    question cq_001 {
        text: "Who authored book_001?"
        answers-with: [book_001, edge_001, author_001]
    }
}
"""


class ParserTests(unittest.TestCase):
    def test_parses_full_valid_board_with_spans_and_derived_counts(self) -> None:
        res = parse_source(FULL_BOARD, "library.cb")
        self.assertEqual(res.verdict, Verdict.COMPLETE)
        self.assertEqual(res.diagnostics, ())
        self.assertFalse(res.absence_claimable)
        assert res.board is not None
        self.assertEqual(res.board.id, "LibraryCatalogue")
        self.assertEqual(res.board.version, "0.1")
        self.assertEqual(res.board.grammar_version, GRAMMAR_VERSION)
        self.assertEqual(
            res.counts,
            {
                "declarations": 9,
                "terms": 3,
                "pins": 2,
                "relations": 1,
                "strings": 1,
                "cards": 1,
                "questions": 1,
            },
        )
        # Verify spans exist on board and all children
        self.assertEqual(res.board.span.file, "library.cb")
        self.assertGreaterEqual(res.board.span.line, 1)
        for decl in res.board.declarations:
            self.assertEqual(decl.span.file, "library.cb")
            self.assertGreater(decl.span.length, 0)

        # Verify parsed literal types (no coercion)
        book_pin = res.board.pins[0]
        by_name = {p.name: p.value for p in book_pin.params}
        self.assertIsInstance(by_name["title"], StringLiteral)
        self.assertIsInstance(by_name["year"], IntLiteral)
        self.assertIsInstance(by_name["in_print"], BoolLiteral)
        self.assertIsInstance(by_name["tags"], ListLiteral)

        card = res.board.cards[0]
        self.assertIsInstance(card.confidence.lower, DecimalLiteral)
        self.assertEqual(card.confidence.lower.value, Decimal("0.85"))
        self.assertEqual(card.confidence.upper.value, Decimal("0.95"))
        self.assertEqual(card.activity, "catalogue_ingest")
        self.assertEqual(card.agent, "librarian_01")

    def test_empty_input_and_comments_only_are_blocked(self) -> None:
        for src in ("", "   \n\t\n", "# only a comment\n"):
            with self.subTest(src=src):
                res = parse_source(src, "empty.cb")
                self.assertEqual(res.verdict, Verdict.BLOCKED)
                self.assertIsNone(res.board)
                self.assertTrue(any(d.code == "E_EMPTY_INPUT" for d in res.diagnostics))

    def test_empty_board_is_unknown_not_complete(self) -> None:
        res = parse_source('board EmptyBoard version "0.1" {}', "empty_board.cb")
        self.assertEqual(res.verdict, Verdict.UNKNOWN)
        self.assertEqual(res.diagnostics, ())
        self.assertIsNotNone(res.board)
        self.assertEqual(res.counts["declarations"], 0)
        self.assertFalse(res.absence_claimable)

    def test_reserved_unimplemented_constructs_fail_closed(self) -> None:
        for kw in ("rule", "derive", "import", "module", "map", "session", "candidate", "pick", "closed"):
            src = f'board B version "0.1" {{ {kw} x {{}} }}'
            with self.subTest(keyword=kw):
                res = parse_source(src, "res.cb")
                self.assertEqual(res.verdict, Verdict.BLOCKED)
                self.assertIsNone(res.board)
                self.assertTrue(
                    any(d.code == "E_UNIMPLEMENTED_CONSTRUCT" for d in res.diagnostics),
                    res.diagnostics,
                )

    def test_duplicate_ids_and_duplicate_keys_are_blocked(self) -> None:
        dup_pin = """
        board B version "0.1" {
            pin p1 of Book { title: "A" }
            pin p1 of Book { title: "B" }
        }
        """
        res = parse_source(dup_pin, "dup_pin.cb")
        self.assertEqual(res.verdict, Verdict.BLOCKED)
        self.assertTrue(any(d.code == "E_DUPLICATE_ID" for d in res.diagnostics))

        dup_cross = """
        board B version "0.1" {
            term Item { differentia: "A thing." }
            pin Item of Item {}
        }
        """
        res2 = parse_source(dup_cross, "dup_cross.cb")
        self.assertEqual(res2.verdict, Verdict.BLOCKED)
        self.assertTrue(any(d.code == "E_DUPLICATE_ID" for d in res2.diagnostics))

        dup_key = """
        board B version "0.1" {
            pin p1 of Book {
                title: "A"
                title: "B"
            }
        }
        """
        res3 = parse_source(dup_key, "dup_key.cb")
        self.assertEqual(res3.verdict, Verdict.BLOCKED)
        self.assertTrue(any(d.code == "E_DUPLICATE_KEY" for d in res3.diagnostics))

    def test_case_variant_ids_remain_distinct(self) -> None:
        src = """
        board B version "0.1" {
            term Work { differentia: "Upper." }
            term work { differentia: "Lower." }
        }
        """
        res = parse_source(src, "case.cb")
        self.assertEqual(res.verdict, Verdict.COMPLETE)
        assert res.board is not None
        self.assertEqual([t.id for t in res.board.terms], ["Work", "work"])

    def test_unknown_construct_unknown_key_trailing_garbage_and_unterminated(self) -> None:
        cases = (
            ('board B version "0.1" { widget x {} }', "E_UNKNOWN_CONSTRUCT"),
            ('board B version "0.1" { term W { differentia: "x" bogus: "y" } }', "E_UNKNOWN_KEY"),
            ('board B version "0.1" { term W { differentia: "x" } } trailing', "E_TRAILING_GARBAGE"),
            ('board B version "0.1" { term W { differentia: "x" }', "E_UNEXPECTED_EOF"),
            ('board B version "0.1" { term LabelOnly {} }', "E_EMPTY_TERM"),
        )
        for src, expected in cases:
            with self.subTest(expected=expected):
                res = parse_source(src, "err.cb")
                self.assertEqual(res.verdict, Verdict.BLOCKED)
                self.assertIsNone(res.board)
                self.assertTrue(any(d.code == expected for d in res.diagnostics), res.diagnostics)

    def test_nesting_depth_and_declaration_count_bounds_prevent_crashes(self) -> None:
        nested_lists = 'board B version "0.1" { pin p of T { v: ' + "[" * 200 + "]" * 200 + " } }"
        res = parse_source(nested_lists, "deep.cb")
        self.assertEqual(res.verdict, Verdict.BLOCKED)
        self.assertTrue(any(d.code == "E_BOUND_NESTING_DEPTH" for d in res.diagnostics), res.diagnostics)

        many_decls = 'board B version "0.1" {\n' + "\n".join(
            f'    term T{i} {{ differentia: "d{i}" }}' for i in range(6)
        ) + "\n}"
        res2 = parse_source(many_decls, "many.cb", policy={"max_declarations": 5})
        self.assertEqual(res2.verdict, Verdict.BLOCKED)
        self.assertTrue(any(d.code == "E_BOUND_DECLARATION_COUNT" for d in res2.diagnostics), res2.diagnostics)

    def test_string_false_is_not_coerced_to_bool_and_nan_is_rejected(self) -> None:
        src = 'board B version "0.1" { pin p of T { flag: "false" } }'
        res = parse_source(src, "strbool.cb")
        self.assertEqual(res.verdict, Verdict.COMPLETE)
        assert res.board is not None
        val = res.board.pins[0].params[0].value
        self.assertIsInstance(val, StringLiteral)
        self.assertEqual(val.value, "false")

        for bad_lit in ("NaN", "Infinity", "-Infinity", "nan", "inf"):
            bad = f'board B version "0.1" {{ pin p of T {{ score: {bad_lit} }} }}'
            with self.subTest(bad_lit=bad_lit):
                r = parse_source(bad, "nan.cb")
                self.assertEqual(r.verdict, Verdict.BLOCKED)
                self.assertIsNone(r.board)

    def test_parse_file_handles_valid_missing_and_invalid_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p_ok = Path(tmp) / "ok.cb"
            p_ok.write_text('board B version "0.1" { term W { differentia: "x" } }\n', encoding="utf-8")
            res_ok = parse_file(p_ok)
            self.assertEqual(res_ok.verdict, Verdict.COMPLETE)

            p_missing = Path(tmp) / "missing.cb"
            res_missing = parse_file(p_missing)
            self.assertEqual(res_missing.verdict, Verdict.BLOCKED)
            self.assertTrue(any(d.code == "E_IO_ERROR" for d in res_missing.diagnostics))

            p_bad_utf8 = Path(tmp) / "bad.cb"
            p_bad_utf8.write_bytes(b"\xff\xfe\x00\x01")
            res_bad = parse_file(p_bad_utf8)
            self.assertEqual(res_bad.verdict, Verdict.BLOCKED)
            self.assertTrue(any(d.code == "E_INVALID_UTF8" for d in res_bad.diagnostics))

    def test_whitespace_only_required_strings_are_blocked(self) -> None:
        cases = (
            'board B version "   " { term W { differentia: "ok" } }',
            'board B version "0.1" { term W { differentia: "   " } }',
            r'board B version "0.1" { term W { differentia: "\t\n  " } }',
            'board B version "0.1" { relation r { domain: W range: W cardinality: "  " } }',
            'board B version "0.1" { card c about e { source: "  " confidence: [0.1, 0.2] valid: "2024" } }',
            'board B version "0.1" { card c about e { source: "s" confidence: [0.1, 0.2] valid: "  " } }',
            'board B version "0.1" { question q { text: "  " answers-with: [] } }',
        )
        for src in cases:
            with self.subTest(src=src):
                res = parse_source(src)
                self.assertEqual(res.verdict, Verdict.BLOCKED)
                self.assertIsNone(res.board)
                self.assertTrue(any(d.code == "E_EMPTY_VALUE" for d in res.diagnostics), res.diagnostics)

    def test_duplicate_references_in_answers_with_are_blocked(self) -> None:
        src = 'board B version "0.1" { question q { text: "Who?" answers-with: [a, a, a] } }'
        res = parse_source(src)
        self.assertEqual(res.verdict, Verdict.BLOCKED)
        self.assertIsNone(res.board)
        self.assertTrue(any(d.code == "E_DUPLICATE_REFERENCE" for d in res.diagnostics), res.diagnostics)


if __name__ == "__main__":
    unittest.main()
