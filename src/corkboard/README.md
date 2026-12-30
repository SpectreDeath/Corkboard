# Corkboard package

> ⚠️ **Pre-alpha. No implementation yet.** This directory is a placeholder
> marking where the package will live; it contains no code and claims none.
> See the repository README.

Planned shape, when implementation starts:

- Parser: declared surface → canonical AST/IR (grammar in
  [`../../grammar/`](../../grammar/README.md)).
- Validator/checker: static checks over declarations — unknown terms,
  relation direction, cardinality, record binding — fail-closed, unknown
  never reads as clean.
- Model-import seam: Brain-Harness and Ontology-Spider consume the checked
  model through a clean interface; neither forks the language.

Extraction source shapes (Em-Cubed, Brain-Harness onto work) are inventoried
in [`../../docs/research/`](../../docs/research/README.md). Shapes are
re-derived under test, not ported wholesale.
