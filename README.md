# Corkboard

> ## ⚠️ PRE-ALPHA — READ THIS FIRST
>
> Corkboard is in **pre-alpha design exploration**. There is no stable release, and there may never be one in this form.
>
> - **Syntax, semantics, and APIs will break without notice.** Anything written in Corkboard today should be expected to stop working tomorrow.
> - **No backward compatibility is promised at any point during pre-alpha** — not between versions, not between commits.
> - **Not for production use.** Do not build anything you rely on with Corkboard. Do not store data you cannot afford to lose or rewrite by hand.
> - This is an **experimental design exploration**, published in the open so the thinking can be followed and criticized — not a product, not a library, not a standard.
>
> If you need a stable ontology or knowledge-graph tool today, use an established one. Corkboard is where ideas get pinned up and rearranged until they make sense.

## What Corkboard is

Corkboard is a declarative ontological and taxonomical language: one small surface for declaring parameters, identifying nodes, and calculating edges — instead of stitching together a dozen ontology vocabularies, a logic programming language, and a dialogue system, each with its own syntax and assumptions.

The metaphor is an investigation board:

- **Pins** are nodes — things that exist in the domain, each with declared parameters.
- **String** is edges — typed relations between pins, declared or calculated.
- **Cards** carry evidence and provenance — where a claim came from, how confident it is, and when it was true.

Ontologies are data. Rules are just the edges. Corkboard treats the model as declared data that is parsed and checked, never executed as arbitrary code.

Planned surface, in design:

- **Taxonomy first** — genus, species, differentia: definitions built by questioning and redefining terms until both sides mean the same thing by them.
- **Declared parameters** on nodes and relations, type-checked before anything runs.
- **Calculated relations** — edges derived by rules, with the derivation kept as a receipt, not just the result.
- **Elicitation and competency questions** — the model is built conversationally: candidate terms, overlap checks against existing vocabularies, and questions the model must be able to answer, recorded as part of the model.
- **Confidence and provenance on every card** — intervals, not point scores; absent evidence reads as unknown, never as clean.

## Where it comes from

Corkboard is a separate project, extracted from two existing bodies of work:

- **Em-Cubed** — elicitation pipeline shapes, ontology triples and hyperedges, constraint validation, Prolog/Datalog reasoning, temporal validity.
- **Brain-Harness** — the onto queue's honesty machinery: vocabulary-first elicitation, ladder-rung honesty (glossary → taxonomy → ontology → knowledge graph → guardrails), competency-question ledgers, relation-as-entity provenance, and fail-closed record binding.

Brain-Harness and Ontology-Spider consume Corkboard through a clean model-import seam — Corkboard declares and checks the model; the harness wraps it as a tool; the spider elicits and traverses it. Neither forks the language.

## Status

**Design phase. No implementation yet.** This repository currently holds the design exploration only. The first milestone is a grammar, parser, and validator over a declared model — days of work for the first surface, weeks for a checker with modules, imports, and incremental definition-hash checking. A native compiler is explicitly not the goal.

Expect breaking changes, renamed concepts, and discarded directions. That is the point of pre-alpha.
