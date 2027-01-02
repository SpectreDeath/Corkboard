# Corkboard tests

> ⚠️ **Pre-alpha.** Test suite covers v0 grammar, parser, AST/IR, bounds,
> diagnostics, parse-only CLI, example board, and full negative-test matrix.
> Validator, formatter, hashing, and later milestones are not yet implemented.
> See the repository README.

Run with stdlib `unittest` (zero external dependencies):

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

Bar carried over from Brain-Harness:

- Certification must be able to fail: every favourable verdict has a
  negative test that would catch it being manufactured.
- Full negative-test matrix up front — missing vs empty, type coercion,
  label trust, forgery/replay, denominator abuse, surface-form escapes,
  policy/option flips, and benign controls.
- Prior exploits become permanent negative tests; residuals are never
  relabelled "closed" — an invariant holds across all surfaces or is
  de-scoped in writing with an asserting test.

Status: v0 parser test suite active; validator/formatter/hashing/seam tests are not yet implemented.
