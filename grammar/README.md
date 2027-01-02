# Corkboard grammar

> ⚠️ **Pre-alpha.** There is no grammar yet, and when one lands it will break
> without notice. See the repository README.

Placeholder for the Corkboard grammar specification: one small declared
surface syntax compiling to a canonical AST/IR — pins, string, cards,
parameters, calculated relations.

Planned contents, in order:

1. Grammar spec (the declared surface, versioned with breaking changes).
2. Canonical form / formatter rules (canonical serialization is what makes
   definition hashing and incremental checking possible).
3. Machine-readable diagnostics format (code / span / fix).

Status: v0 grammar spec landed ([`corkboard.ebnf`](corkboard.ebnf), `0.1-pre-alpha`). Canonical form/formatter rules (Milestone #2) and finalized diagnostics/CLI schema (Milestone #8) are not yet implemented. Design notes live in [`../docs/design/`](../docs/design/README.md).
