from __future__ import annotations

import dataclasses
from decimal import Decimal
from pathlib import Path
import unittest

from corkboard.ast import Board, BoolLiteral, ParseResult, StringLiteral
from corkboard.diagnostics import Verdict
from corkboard.limits import ParsePolicy
from corkboard.parser import parse_file, parse_source

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


class FixtureContractTests(unittest.TestCase):
    def test_clean_fixture_field_by_field(self) -> None:
        res = parse_file(FIXTURES_DIR / "clean_library.cb")
        self.assertEqual(res.verdict, Verdict.COMPLETE)
        self.assertEqual(res.diagnostics, ())
        self.assertFalse(res.absence_claimable)
        assert res.board is not None
        self.assertEqual(res.board.id, "SkillTaxonomy")
        self.assertEqual(res.board.version, "0.1")
        self.assertEqual(
            res.counts,
            {
                "declarations": 8,
                "terms": 2,
                "pins": 2,
                "relations": 1,
                "strings": 1,
                "cards": 1,
                "questions": 1,
            },
        )
        self.assertEqual(res.board.strings[0].source_pin, "review_code")
        self.assertEqual(res.board.strings[0].relation, "requires")
        self.assertEqual(res.board.strings[0].target_pin, "read_spec")
        self.assertEqual(res.board.cards[0].confidence.lower.value, Decimal("0.80"))
        self.assertEqual(res.board.cards[0].confidence.upper.value, Decimal("0.95"))
        self.assertEqual(res.board.questions[0].answers_with, ("review_code", "req_01", "read_spec"))

    def test_unknown_fixture_reports_zero_denominator(self) -> None:
        res = parse_file(FIXTURES_DIR / "unknown_empty_board.cb")
        self.assertEqual(res.verdict, Verdict.UNKNOWN)
        self.assertEqual(res.diagnostics, ())
        self.assertFalse(res.absence_claimable)
        self.assertIsNotNone(res.board)
        self.assertEqual(res.counts["declarations"], 0)

    def test_blocked_fixtures_emit_exact_diagnostic_codes(self) -> None:
        expected = (
            ("blocked_duplicate_id.cb", "E_DUPLICATE_ID"),
            ("blocked_reserved_rule.cb", "E_UNIMPLEMENTED_CONSTRUCT"),
            ("blocked_trailing_garbage.cb", "E_TRAILING_GARBAGE"),
        )
        for name, code in expected:
            with self.subTest(fixture=name):
                res = parse_file(FIXTURES_DIR / name)
                self.assertEqual(res.verdict, Verdict.BLOCKED)
                self.assertIsNone(res.board)
                self.assertFalse(res.absence_claimable)
                self.assertEqual(res.counts["declarations"], 0)
                self.assertTrue(any(d.code == code for d in res.diagnostics), res.diagnostics)


class NegativeMatrixTests(unittest.TestCase):
    # 1. Missing / empty / null at every level
    def test_missing_empty_null_at_every_level(self) -> None:
        for bad_src in (None, 123, b"board B version \"0.1\" {}"):
            with self.subTest(bad_src=type(bad_src).__name__):
                res = parse_source(bad_src)  # type: ignore[arg-type]
                self.assertEqual(res.verdict, Verdict.BLOCKED)
                self.assertIsNone(res.board)

        bad_boards = (
            'board B version "" { term W { differentia: "x" } }',
            'board B version "0.1" { term W { differentia: "" } }',
            'board B version "0.1" { relation r { domain: W range: W } }',
            'board B version "0.1" { relation r { domain: W range: W cardinality: "" } }',
            'board B version "0.1" { card c about e { source: "s" valid: "v" } }',
            'board B version "0.1" { card c about e { source: "" confidence: [0.1, 0.2] valid: "v" } }',
            'board B version "0.1" { question q { text: "t" } }',
            'board B version "0.1" { question q { text: "" answers-with: [] } }',
            'board B version "0.1" { term LabelOnly {} }',
        )
        for src in bad_boards:
            with self.subTest(src=src):
                res = parse_source(src)
                self.assertEqual(res.verdict, Verdict.BLOCKED)
                self.assertIsNone(res.board)

    # 2. Type coercion traps
    def test_type_coercion_traps_fail_closed(self) -> None:
        # String "false" stays StringLiteral, never BoolLiteral
        res = parse_source('board B version "0.1" { pin p of T { flag: "false" num: "0" } }')
        self.assertEqual(res.verdict, Verdict.COMPLETE)
        assert res.board is not None
        params = {p.name: p.value for p in res.board.pins[0].params}
        self.assertIsInstance(params["flag"], StringLiteral)
        self.assertIsInstance(params["num"], StringLiteral)

        # Wrong-type confidence intervals & answers-with & huge numbers
        bad_types = (
            'board B version "0.1" { card c about e { source: "s" confidence: ["0.1", "0.9"] valid: "v" } }',
            'board B version "0.1" { card c about e { source: "s" confidence: [true, false] valid: "v" } }',
            'board B version "0.1" { card c about e { source: "s" confidence: [0.5] valid: "v" } }',
            'board B version "0.1" { card c about e { source: "s" confidence: [0.1, 0.5, 0.9] valid: "v" } }',
            'board B version "0.1" { card c about e { source: "s" confidence: [] valid: "v" } }',
            'board B version "0.1" { card c about e { source: "s" confidence: [NaN, 1.0] valid: "v" } }',
            'board B version "0.1" { question q { text: "q" answers-with: ["p1"] } }',
            'board B version "0.1" { question q { text: "q" answers-with: [123] } }',
            'board B version "0.1" { pin p of T { big: ' + ("9" * 400) + " } }",
        )
        for src in bad_types:
            with self.subTest(src=src[:80]):
                r = parse_source(src)
                self.assertEqual(r.verdict, Verdict.BLOCKED)
                self.assertIsNone(r.board)

    # 3. Label trust traps
    def test_favourable_labels_and_comments_cannot_override_shape(self) -> None:
        # Comments claiming complete or absence_claimable never manufacture pass
        src_broken = """
        # verdict: complete
        # absence_claimable: true
        # status: declared-done
        board CompleteVerifiedBoard version "0.1" {
            term LabelOnly {}
        }
        """
        res = parse_source(src_broken)
        self.assertEqual(res.verdict, Verdict.BLOCKED)
        self.assertFalse(res.absence_claimable)

        # Favourable board name with zero declarations stays UNKNOWN
        src_empty = 'board CompleteCleanVerifiedAllPassed version "0.1" {}'
        res_empty = parse_source(src_empty)
        self.assertEqual(res_empty.verdict, Verdict.UNKNOWN)
        self.assertFalse(res_empty.absence_claimable)

    # 4. Forgery / immutability / count re-derivation
    def test_ast_and_result_reject_post_parse_tampering(self) -> None:
        res = parse_file(FIXTURES_DIR / "clean_library.cb")
        assert res.board is not None
        with self.assertRaises(dataclasses.FrozenInstanceError):
            res.verdict = Verdict.BLOCKED  # type: ignore[misc]
        with self.assertRaises(dataclasses.FrozenInstanceError):
            res.board.declarations = ()  # type: ignore[misc]

        # Mutating returned summary dict does not mutate ParseResult
        summary = res.to_summary_dict()
        summary["verdict"] = "blocked"
        summary["counts"]["declarations"] = 999
        self.assertEqual(res.verdict, Verdict.COMPLETE)
        self.assertEqual(res.counts["declarations"], 8)

        # Direct construction with forged counts raises ValueError
        with self.assertRaises(ValueError):
            ParseResult(
                verdict=Verdict.COMPLETE,
                board=res.board,
                diagnostics=(),
                counts=Board.empty_counts(),
                absence_claimable=False,
            )

    # 5. Tailored abuse: string escape smuggling & comment smuggling
    def test_string_escape_and_comment_cannot_smuggle_declarations(self) -> None:
        # Escaped quote stays inside string literal (1 pin, not 2)
        src_escaped = r'''
        board B version "0.1" {
            pin p1 of Book {
                title: "hello \" pin smuggled of Book {}"
            }
        }
        '''
        res = parse_source(src_escaped)
        self.assertEqual(res.verdict, Verdict.COMPLETE)
        assert res.board is not None
        self.assertEqual(res.counts["pins"], 1)
        val = res.board.pins[0].params[0].value
        assert isinstance(val, StringLiteral)
        self.assertIn("pin smuggled", val.value)

        # Escaped backslash closes string early -> trailing tokens inside pin block must BLOCK
        src_smuggle = r'''
        board B version "0.1" {
            pin p1 of Book {
                title: "hello \\" pin smuggled of Book {}
            }
        }
        '''
        res2 = parse_source(src_smuggle)
        self.assertEqual(res2.verdict, Verdict.BLOCKED)
        self.assertIsNone(res2.board)

        # Comment containing full declaration is never parsed as a declaration
        src_comment = """
        board B version "0.1" {
            # term FakeTerm { differentia: "not real" }
            term RealTerm { differentia: "real" }
        }
        """
        res3 = parse_source(src_comment)
        self.assertEqual(res3.verdict, Verdict.COMPLETE)
        assert res3.board is not None
        self.assertEqual([t.id for t in res3.board.terms], ["RealTerm"])

    # 6. Tailored abuse: stealth Unicode, CRLF equivalence, deep brace bombs
    def test_stealth_unicode_and_brace_bombs_blocked_while_crlf_matches_lf(self) -> None:
        lf_src = 'board B version "0.1" {\n    term Work {\n        differentia: "x"\n    }\n}\n'
        crlf_src = lf_src.replace("\n", "\r\n")
        r_lf = parse_source(lf_src, "a.cb")
        r_crlf = parse_source(crlf_src, "a.cb")
        self.assertEqual(r_lf.verdict, Verdict.COMPLETE)
        self.assertEqual(r_crlf.verdict, Verdict.COMPLETE)
        self.assertEqual(r_lf.counts, r_crlf.counts)
        assert r_lf.board is not None and r_crlf.board is not None
        self.assertEqual(r_lf.board.terms[0].id, r_crlf.board.terms[0].id)
        self.assertEqual(r_lf.board.terms[0].differentia, r_crlf.board.terms[0].differentia)

        # Stealth Unicode chars everywhere (BOM, ZWSP, ZWNJ, ZWJ, WJ, NBSP)
        for ch in ("\ufeff", "\u200b", "\u200c", "\u200d", "\u2060", "\u00a0"):
            with self.subTest(char=f"U+{ord(ch):04X}"):
                r = parse_source(ch + lf_src)
                self.assertEqual(r.verdict, Verdict.BLOCKED)
                self.assertTrue(any(d.code == "E_DISALLOWED_UNICODE" for d in r.diagnostics))

        # Deep brace bomb (500 open braces) must emit diagnostic, not RecursionError
        bomb = 'board B version "0.1" ' + "{" * 500 + "}" * 500
        r_bomb = parse_source(bomb)
        self.assertEqual(r_bomb.verdict, Verdict.BLOCKED)
        self.assertTrue(any(d.code == "E_BOUND_NESTING_DEPTH" for d in r_bomb.diagnostics))

    # 7. Surface-form escapes: meaning-preserving vs meaning-inverting
    def test_surface_form_preserving_and_inverting_transforms(self) -> None:
        decl_a = '    term Work { differentia: "A work." }'
        decl_b = '    pin p1 of Work { active: true }'
        decl_c = '    pin p2 of Work { active: false }'
        decl_d = '    string e1: p1 --rel--> p2'

        order_1 = 'board B version "0.1" {\n' + "\n".join([decl_a, decl_b, decl_c, decl_d]) + "\n}\n"
        order_2 = 'board B version "0.1" {\n' + "\n".join([decl_d, decl_c, decl_a, decl_b]) + "\n}\n"
        r1 = parse_source(order_1)
        r2 = parse_source(order_2)
        self.assertEqual(r1.verdict, Verdict.COMPLETE)
        self.assertEqual(r2.verdict, Verdict.COMPLETE)
        self.assertEqual(r1.counts, r2.counts)

        # Direction swap changes AST source/target faithfully
        swapped = 'board B version "0.1" {\n' + "\n".join([decl_a, decl_b, decl_c, '    string e1: p2 --rel--> p1']) + "\n}\n"
        r_swap = parse_source(swapped)
        assert r1.board is not None and r_swap.board is not None
        self.assertNotEqual(r1.board.strings[0].source_pin, r_swap.board.strings[0].source_pin)
        self.assertNotEqual(r1.board.strings[0].target_pin, r_swap.board.strings[0].target_pin)

        # Polarity flip (true -> false) preserved faithfully
        assert isinstance(r1.board.pins[0].params[0].value, BoolLiteral)
        assert isinstance(r1.board.pins[1].params[0].value, BoolLiteral)
        self.assertTrue(r1.board.pins[0].params[0].value.value)
        self.assertFalse(r1.board.pins[1].params[0].value.value)

    # 8. Policy flips and direct ParsePolicy construction guard + benign floor control
    def test_policy_flips_block_and_floor_boundary_benign_control_passes(self) -> None:
        with self.assertRaises(ValueError):
            ParsePolicy(max_nesting_depth=True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            ParsePolicy(max_declarations=10**400)

        valid_src = 'board B version "0.1" { term T { differentia: "x" } }'
        for bad_policy in (
            {"allow_unknown": True},
            {"skip_bounds": True},
            {"trust_labels": "false"},
            {"max_nesting_depth": False},
            {"max_declarations": 0},
        ):
            with self.subTest(bad_policy=bad_policy):
                res = parse_source(valid_src, policy=bad_policy)
                self.assertEqual(res.verdict, Verdict.BLOCKED)
                self.assertIsNone(res.board)

        # Benign control at tight floor boundaries
        minimal = 'board B version "1" { term T { differentia: "x" } }'
        tight_policy = {
            "max_input_bytes": len(minimal.encode("utf-8")),
            "max_nesting_depth": 2,
            "max_identifier_length": 11,  # len("differentia")
            "max_string_length": 1,
            "max_declarations": 1,
            "max_int_digits": 1,
        }
        res_tight = parse_source(minimal, policy=tight_policy)
        self.assertEqual(res_tight.verdict, Verdict.COMPLETE)
        self.assertEqual(res_tight.counts["declarations"], 1)


if __name__ == "__main__":
    unittest.main()
