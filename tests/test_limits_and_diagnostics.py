from __future__ import annotations

import dataclasses
import math
import unittest

from corkboard.diagnostics import Diagnostic, ExitCode, Span, Verdict, exit_code_for_verdict
from corkboard.limits import DEFAULT_POLICY, ParsePolicy, validate_policy


class DiagnosticsTests(unittest.TestCase):
    def test_span_is_frozen_and_serializes(self) -> None:
        span = Span(
            file="example.cb",
            line=1,
            col=1,
            end_line=1,
            end_col=6,
            offset=0,
            length=5,
        )
        with self.assertRaises(dataclasses.FrozenInstanceError):
            span.line = 2  # type: ignore[misc]
        self.assertEqual(
            span.to_dict(),
            {
                "file": "example.cb",
                "line": 1,
                "col": 1,
                "end_line": 1,
                "end_col": 6,
                "offset": 0,
                "length": 5,
            },
        )

    def test_diagnostic_serializes_with_optional_fix_hint(self) -> None:
        span = Span("example.cb", 2, 5, 2, 9, 12, 4)
        diag = Diagnostic(
            code="E_UNIMPLEMENTED_CONSTRUCT",
            span=span,
            message="Construct 'rule' is reserved and not implemented in v0.",
            fix_hint="Remove 'rule' declaration until Milestone #5.",
        )
        with self.assertRaises(dataclasses.FrozenInstanceError):
            diag.code = "OTHER"  # type: ignore[misc]
        data = diag.to_dict()
        self.assertEqual(data["code"], "E_UNIMPLEMENTED_CONSTRUCT")
        self.assertEqual(data["message"], diag.message)
        self.assertEqual(data["fix_hint"], diag.fix_hint)
        self.assertEqual(data["span"]["line"], 2)

    def test_exit_codes_match_verdicts(self) -> None:
        self.assertEqual(exit_code_for_verdict(Verdict.COMPLETE), ExitCode.CLEAN)
        self.assertEqual(exit_code_for_verdict(Verdict.PARTIAL), ExitCode.PARTIAL_OR_UNKNOWN)
        self.assertEqual(exit_code_for_verdict(Verdict.UNKNOWN), ExitCode.PARTIAL_OR_UNKNOWN)
        self.assertEqual(exit_code_for_verdict(Verdict.BLOCKED), ExitCode.BLOCKED)
        self.assertEqual(int(ExitCode.CLEAN), 0)
        self.assertEqual(int(ExitCode.PARTIAL_OR_UNKNOWN), 2)
        self.assertEqual(int(ExitCode.BLOCKED), 3)
        self.assertEqual(int(ExitCode.USAGE_ERROR), 4)


class LimitsPolicyTests(unittest.TestCase):
    def test_none_policy_returns_bounded_defaults(self) -> None:
        policy, diags = validate_policy(None)
        self.assertEqual(diags, ())
        self.assertEqual(policy, DEFAULT_POLICY)
        assert policy is not None
        self.assertEqual(policy.max_input_bytes, 1_048_576)
        self.assertEqual(policy.max_nesting_depth, 16)
        self.assertEqual(policy.max_identifier_length, 128)
        self.assertEqual(policy.max_string_length, 16_384)
        self.assertEqual(policy.max_declarations, 10_000)
        self.assertEqual(policy.max_int_digits, 18)

    def test_floor_and_ceiling_boundaries_are_accepted(self) -> None:
        floor_policy, diags = validate_policy(
            {
                "max_input_bytes": 1,
                "max_nesting_depth": 1,
                "max_identifier_length": 1,
                "max_string_length": 1,
                "max_declarations": 1,
                "max_int_digits": 1,
            }
        )
        self.assertEqual(diags, ())
        self.assertIsInstance(floor_policy, ParsePolicy)

        ceiling_policy, diags = validate_policy(
            {
                "max_input_bytes": 10_485_760,
                "max_nesting_depth": 64,
                "max_identifier_length": 512,
                "max_string_length": 262_144,
                "max_declarations": 100_000,
                "max_int_digits": 36,
            }
        )
        self.assertEqual(diags, ())
        self.assertIsInstance(ceiling_policy, ParsePolicy)

    def test_rejects_bool_coercion_and_string_bools(self) -> None:
        for bad_val in (True, False, "false", "true", "16", 16.0, math.nan, math.inf, -math.inf, None):
            with self.subTest(bad_val=bad_val):
                policy, diags = validate_policy({"max_nesting_depth": bad_val})
                self.assertIsNone(policy)
                self.assertTrue(any(d.code == "E_POLICY_INVALID_TYPE" for d in diags))

    def test_rejects_zero_negative_and_huge_bounds(self) -> None:
        for bad_val, expected_code in (
            (0, "E_POLICY_INVALID_VALUE"),
            (-5, "E_POLICY_INVALID_VALUE"),
            (65, "E_POLICY_BOUND_EXCEEDED"),
            (10**400, "E_POLICY_BOUND_EXCEEDED"),
        ):
            with self.subTest(bad_val=bad_val):
                policy, diags = validate_policy({"max_nesting_depth": bad_val})
                self.assertIsNone(policy)
                self.assertTrue(any(d.code == expected_code for d in diags))

    def test_rejects_unknown_and_weakening_keys(self) -> None:
        for bad_key in ("allow_unknown", "skip_bounds", "trust_labels", "ignore_errors", "extra"):
            with self.subTest(bad_key=bad_key):
                policy, diags = validate_policy({bad_key: True})
                self.assertIsNone(policy)
                self.assertTrue(any(d.code == "E_POLICY_UNKNOWN_KEY" for d in diags))

    def test_rejects_non_mapping_policy(self) -> None:
        for raw in ("default", 123, ["max_nesting_depth"]):
            with self.subTest(raw=raw):
                policy, diags = validate_policy(raw)  # type: ignore[arg-type]
                self.assertIsNone(policy)
                self.assertTrue(any(d.code == "E_POLICY_INVALID_TYPE" for d in diags))


if __name__ == "__main__":
    unittest.main()
