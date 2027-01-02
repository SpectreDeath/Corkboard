from __future__ import annotations

from decimal import Decimal
import unittest

from corkboard.lexer import RESERVED_UNIMPLEMENTED_KEYWORDS, TokenKind, tokenize
from corkboard.limits import ParsePolicy


class LexerTests(unittest.TestCase):
    def test_tokenizes_punctuation_arrows_identifiers_and_literals(self) -> None:
        src = 'string e1: p1 --authored_by--> p2 { count: -42 score: 0.85 active: false }\n'
        tokens, diags = tokenize(src, "sample.cb")
        self.assertEqual(diags, ())
        kinds = [t.kind for t in tokens]
        self.assertEqual(
            kinds,
            [
                TokenKind.IDENT,      # string
                TokenKind.IDENT,      # e1
                TokenKind.COLON,      # :
                TokenKind.IDENT,      # p1
                TokenKind.DASH_DASH,  # --
                TokenKind.IDENT,      # authored_by
                TokenKind.ARROW,      # -->
                TokenKind.IDENT,      # p2
                TokenKind.LBRACE,     # {
                TokenKind.IDENT,      # count
                TokenKind.COLON,      # :
                TokenKind.INT,        # -42
                TokenKind.IDENT,      # score
                TokenKind.COLON,      # :
                TokenKind.DECIMAL,    # 0.85
                TokenKind.IDENT,      # active
                TokenKind.COLON,      # :
                TokenKind.BOOL,       # false
                TokenKind.RBRACE,     # }
                TokenKind.EOF,
            ],
        )
        self.assertEqual(tokens[11].value, -42)
        self.assertEqual(tokens[14].value, Decimal("0.85"))
        self.assertIs(tokens[17].value, False)

    def test_string_escapes_round_trip_and_prevent_boundary_smuggling(self) -> None:
        src = r'"quote \" here \\ newline \n tab \t unicode \u00e9"'
        tokens, diags = tokenize(src, "esc.cb")
        self.assertEqual(diags, ())
        self.assertEqual(tokens[0].kind, TokenKind.STRING)
        self.assertEqual(tokens[0].value, 'quote " here \\ newline \n tab \t unicode \u00e9')

    def test_string_invalid_escape_and_surrogates_and_control_chars_blocked(self) -> None:
        for bad, expected in (
            (r'"bad \x20 escape"', "E_INVALID_ESCAPE"),
            (r'"short \u12 escape"', "E_INVALID_ESCAPE"),
            (r'"surrogate \uD800"', "E_INVALID_ESCAPE"),
            ('"raw\nnewline"', "E_CONTROL_CHAR"),
            ('"unterminated', "E_UNTERMINATED_STRING"),
        ):
            with self.subTest(bad=bad):
                _, diags = tokenize(bad, "bad.cb")
                self.assertTrue(any(d.code == expected for d in diags), diags)

    def test_comments_stripped_and_not_parsed_as_declarations(self) -> None:
        src = "# pin fake of Book {}\nboard B version \"0.1\" { # term Fake {}\n}\n"
        tokens, diags = tokenize(src, "comments.cb")
        self.assertEqual(diags, ())
        texts = [t.text for t in tokens if t.kind is not TokenKind.EOF]
        self.assertEqual(texts, ["board", "B", "version", '"0.1"', "{", "}"])

    def test_crlf_line_endings_preserve_accurate_spans(self) -> None:
        src = 'board B version "0.1" {\r\n    term Work {}\r\n}\r\n'
        tokens, diags = tokenize(src, "crlf.cb")
        self.assertEqual(diags, ())
        term_tok = next(t for t in tokens if t.text == "term")
        self.assertEqual(term_tok.span.line, 2)
        self.assertEqual(term_tok.span.col, 5)

    def test_disallowed_unicode_bom_zwsp_nbsp_and_bare_cr(self) -> None:
        for label, src, expected in (
            ("bom", '\ufeffboard B version "0.1" {}', "E_DISALLOWED_UNICODE"),
            ("zwsp", 'board B\u200b version "0.1" {}', "E_DISALLOWED_UNICODE"),
            ("nbsp", 'board\u00a0B version "0.1" {}', "E_DISALLOWED_UNICODE"),
            ("bare_cr", 'board B version "0.1" {\r}', "E_DISALLOWED_CONTROL_CHAR"),
        ):
            with self.subTest(label=label):
                _, diags = tokenize(src, f"{label}.cb")
                self.assertTrue(any(d.code == expected for d in diags), diags)

    def test_enforces_input_size_identifier_string_and_number_bounds(self) -> None:
        policy = ParsePolicy(
            max_input_bytes=32,
            max_identifier_length=8,
            max_string_length=8,
            max_int_digits=4,
        )
        _, diags_size = tokenize("a" * 40, "big.cb", policy)
        self.assertTrue(any(d.code == "E_BOUND_INPUT_SIZE" for d in diags_size))

        _, diags_id = tokenize("abcdefghi", "id.cb", policy)
        self.assertTrue(any(d.code == "E_BOUND_IDENTIFIER_LENGTH" for d in diags_id))

        _, diags_str = tokenize('"123456789"', "str.cb", policy)
        self.assertTrue(any(d.code == "E_BOUND_STRING_LENGTH" for d in diags_str))

        # Huge 400-digit integer must diagnose without allocating 10**400
        _, diags_num = tokenize("1" + "0" * 400, "huge.cb")
        self.assertTrue(any(d.code == "E_BOUND_NUMBER_MAGNITUDE" for d in diags_num))

        # Scientific notation / malformed decimals rejected
        for bad_num in ("1e400", "1.", "1.2.3"):
            with self.subTest(bad_num=bad_num):
                _, diags = tokenize(bad_num, "num.cb")
                self.assertTrue(len(diags) > 0)

    def test_reserved_unimplemented_keywords_exported(self) -> None:
        for kw in ("rule", "derive", "import", "module", "map", "session", "candidate", "pick", "closed"):
            self.assertIn(kw, RESERVED_UNIMPLEMENTED_KEYWORDS)

    def test_rejects_control_chars_del_bidi_and_line_separators_everywhere(self) -> None:
        cases = (
            ("nul_in_comment", '# hi\x00world\nboard B version "0.1" {}', "E_DISALLOWED_CONTROL_CHAR"),
            ("esc_in_comment", '# hi\x1b[31m\nboard B version "0.1" {}', "E_DISALLOWED_CONTROL_CHAR"),
            ("del_in_string", 'board B version "0.1" { term T { differentia: "a\x7fb" } }', "E_DISALLOWED_CONTROL_CHAR"),
            ("lsep_in_comment", '# c\u2028term Fake { differentia: "x" }\nboard B version "0.1" {}', "E_DISALLOWED_UNICODE"),
            ("psep_in_comment", '# c\u2029board B version "0.1" {}', "E_DISALLOWED_UNICODE"),
            ("bidi_in_comment", '# \u202e fake\nboard B version "0.1" {}', "E_DISALLOWED_UNICODE"),
            ("bidi_in_string", 'board B version "0.1" { term T { differentia: "a\u202eb" } }', "E_DISALLOWED_UNICODE"),
            ("alm_bidi", 'board B version "0.1" { term T { differentia: "a\u061cb" } }', "E_DISALLOWED_UNICODE"),
            ("isolate_bidi", 'board B version "0.1" { term T { differentia: "a\u2066b" } }', "E_DISALLOWED_UNICODE"),
        )
        for label, src, expected in cases:
            with self.subTest(label=label):
                _, diags = tokenize(src, f"{label}.cb")
                self.assertTrue(any(d.code == expected for d in diags), diags)

    def test_prescan_caps_disallowed_unicode_diagnostics(self) -> None:
        _, diags = tokenize("\u200b" * 5000, "spam.cb")
        self.assertGreater(len(diags), 0)
        self.assertLessEqual(len(diags), 16)

    def test_decimal_total_digits_bounded_by_max_int_digits(self) -> None:
        # Default max_int_digits is 18: 10 int digits + 10 frac digits = 20 > 18 must fail
        _, diags = tokenize("1234567890.1234567890", "dec.cb")
        self.assertTrue(any(d.code == "E_BOUND_NUMBER_MAGNITUDE" for d in diags), diags)

        # 9 + 9 = 18 digits at default boundary passes
        tokens, diags_ok = tokenize("123456789.123456789", "dec_ok.cb")
        self.assertEqual(diags_ok, ())
        self.assertEqual(tokens[0].kind, TokenKind.DECIMAL)

    def test_tokenize_validates_policy_without_traceback(self) -> None:
        for bad_policy in ("bad", {"allow_unknown": True}, {"max_input_bytes": True}):
            with self.subTest(bad_policy=bad_policy):
                tokens, diags = tokenize('board B version "0.1" {}', "p.cb", policy=bad_policy)  # type: ignore[arg-type]
                self.assertEqual(tokens, ())
                self.assertTrue(len(diags) > 0)
                self.assertTrue(all(d.code.startswith("E_POLICY_") for d in diags))


if __name__ == "__main__":
    unittest.main()
