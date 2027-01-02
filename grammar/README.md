# Corkboard grammar

> ⚠️ **Pre-alpha.** The v0 grammar is an experimental design surface and will
> break without notice. See the repository README.

Grammar specification for Corkboard: one small declared surface syntax
compiling to an immutable span-bearing AST/IR — pins, string, cards,
parameters, taxonomy terms, and competency questions.

Planned contents, in order:

1. Grammar spec (the declared surface, versioned with breaking changes).
2. Canonical form / formatter rules (canonical serialization is what makes
   definition hashing and incremental checking possible).
3. Machine-readable diagnostics format (code / span / fix).

Status: v0 grammar spec landed ([`corkboard.ebnf`](corkboard.ebnf), `0.1-pre-alpha`). Canonical form/formatter rules (Milestone #2) and finalized diagnostics/CLI schema (Milestone #8) are not yet implemented. Design notes live in [`../docs/design/`](../docs/design/README.md).
