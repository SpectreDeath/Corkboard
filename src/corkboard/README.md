# Corkboard package

> ⚠️ **Pre-alpha. Parse-only v0 implementation.** Syntax, semantics, and
> APIs will break without notice; nothing here is for production use.
> See the repository README.

Implemented in v0 (stdlib only, Python >= 3.11):

- **Lexer & Parser (`lexer.py`, `parser.py`, `ast.py`):** declared v0 surface → immutable span-bearing AST/IR (`grammar/corkboard.ebnf`).
- **Diagnostics & Bounds (`diagnostics.py`, `limits.py`):** machine-readable diagnostics (`code`, `span`, `message`, `fix_hint`), fail-closed verdict invariants (`absence_claimable: false`), and strict resource bounds.
- **Parse-only CLI (`cli.py`, `__main__.py`):** `parse` / `check-syntax` subcommands; read-only by default.

Not yet implemented / de-scoped in v0:

- Canonical formatter and SHA-256 definition hashing (Milestone #2).
- Static validator / type checker / ladder-rung checker (Milestone #3).
- Card provenance, confidence-interval arithmetic, and temporal validity (Milestone #4).
- Calculated relations with derivation receipts (Milestone #5).
- Modules, imports, and vocabulary mappings (Milestone #6).
- Elicitation and competency-question session checker (Milestone #7).
- Model-import seam for Brain-Harness and Ontology-Spider (Milestone #8).

Extraction source shapes (Em-Cubed, Brain-Harness onto work) are inventoried
in [`../../docs/research/`](../../docs/research/README.md). Shapes are
re-derived under test, not ported wholesale.
