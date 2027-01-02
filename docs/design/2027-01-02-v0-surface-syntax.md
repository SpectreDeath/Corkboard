# Corkboard v0 Surface Syntax Design Note

> **PRE-ALPHA — READ THIS FIRST**
>
> Corkboard is in **pre-alpha design exploration**. Syntax, semantics, and APIs
> will break without notice; no backward compatibility is promised, and nothing
> here is for production use. See [`../../README.md`](../../README.md).

- **Date:** 2027-01-02
- **Grammar Version:** `0.1-pre-alpha`
- **Status:** Active (v0 surface for Milestone #1 — grammar, parser, AST/IR)
- **Amendments:** Deliberate and dated only; silence is not amendment. If superseded, mark this note `SUPERSEDED` at the top rather than silently rewriting history.

---

## 1. Purpose

Establish one small, declarative surface syntax for Corkboard models that compiles to an immutable, span-bearing AST/IR with machine-readable diagnostics. Ontologies are declared data — never arbitrary executable code — and taxonomy (`genus` via `is-a`, `species`, `differentia`) is first-class from day one.

---

## 2. Decisions Made

### 2.1 Concrete Syntax Style: Block-Structured Declarative DSL

Corkboard v0 uses explicit keyword-led, brace-delimited blocks (`board`, `term`, `pin`, `relation`, `string`, `card`, `question`) with `key: value` fields and arrow syntax (`pin_a --relation--> pin_b`) for edges.

**Alternatives rejected:**

- **YAML / JSON subset:** JSON lacks comments and makes taxonomy prose and edge declarations noisy; YAML is not in Python's stdlib and carries implicit type-coercion traps (`no`/`off`/`1.0`/sexagesimal) that violate fail-closed typing.
- **S-expressions:** Easy to parse, but poor line-diff ergonomics and high friction for domain experts reviewing taxonomy definitions and competency questions.
- **Indentation-sensitive (off-side rule) blocks:** Brittle across copy/paste and mixed whitespace; explicit `{ ... }` delimiters make block boundaries unambiguous and simplify exact span reporting.

### 2.2 Lexical & Encoding Rules

- **UTF-8 only.**
- **Disallowed stealth Unicode:** Leading UTF-8 BOM (`\ufeff`), zero-width characters (`\u200b`, `\u200c`, `\u200d`, `\ufeff`, `\u2060`), and non-breaking space (`\u00a0`) produce named diagnostic `E_DISALLOWED_UNICODE` (`blocked`) rather than silently altering or merging tokens.
- **Line endings:** LF (`\n`) and CRLF (`\r\n`) are accepted without changing semantic meaning; spans track 1-based `line`, `col`, `end_line`, `end_col`, and 0-based character `offset` and `length`. Bare CR (`\r` not followed by `\n`) is diagnosed as `E_DISALLOWED_CONTROL_CHAR`.
- **Comments:** `#` starts a line comment outside string literals and runs to end of line. Comments are never parsed as declarations.
- **Identifiers:** Exact, case-sensitive `[A-Za-z_][A-Za-z0-9_-]*` (length bounded by `max_identifier_length`). `Work` and `work` are distinct identifiers — never silently merged or case-folded.
- **String literals:** Double-quoted `"..."` with strict escapes only: `\"`, `\\`, `\n`, `\r`, `\t`, `\uXXXX` (4 hex digits, surrogate code points `U+D800`–`U+DFFF` rejected). Unescaped control characters (`< 0x20`, including raw newlines) and unknown escape sequences emit named diagnostics (`E_CONTROL_CHAR`, `E_INVALID_ESCAPE`). Strings round-trip exact character content and can never smuggle declaration boundaries.
- **Numeric literals:**
  - Integers: optional `-` followed by ASCII digits, bounded by `max_int_digits` (default `18`, ceiling `36`) *before* integer conversion so `10**400` emits `E_BOUND_NUMBER_MAGNITUDE` without allocating a huge `int`.
  - Decimals: optional `-`, digits, `.`, digits (finite decimal notation only, bounded total digits). `NaN`, `Infinity`, `inf`, `-inf` are never accepted as numeric literals.
- **Booleans:** Exact lowercase `true` and `false` only. String `"false"` is always a string, never coerced to a boolean; booleans are never coerced to integers.
- **Lists & intervals:** `[elem1, elem2, ...]` for reference lists (`answers-with`) and `[lower, upper]` for confidence interval slots (syntax-level 2-element numeric literal pair; semantic interval validation deepens in Milestone #4).

### 2.3 Minimum v0 Constructs

A file must contain exactly one `board` block; empty files emit `E_EMPTY_INPUT` (`blocked`), and trailing tokens after the closing `}` emit `E_TRAILING_GARBAGE` (`blocked`).

1. **`board <id> version "<version>" { ... }`** — Board header and declaration list.
2. **`term <id> { ... }`** — Taxonomy term definition: optional `is-a: <term_id>`, optional `differentia: "<text>"`, optional `definition: "<text>"`, optional `params { <param_name>: <type_slot> ... }`.
3. **`pin <id> of <term_id> { <param_name>: <literal> ... }`** — Domain node instantiating a term with declared parameter values (body may be empty `{}` when a pin declares no parameters).
4. **`relation <id> { domain: <term_id>, range: <term_id>, cardinality: "<slot>", params { ... }? }`** — Typed relation declaration (`domain`, `range`, and `cardinality` required).
5. **`string <id>: <source_pin_id> --<relation_id>--> <target_pin_id> ({ ... })?`** — Directed typed edge with optional parameter block.
6. **`card <id> about <target_id> { source: "<text>", confidence: [<num>, <num>], valid: "<slot>", ... }`** — Evidence card carrying `source`, `confidence` interval slot, `valid` time slot, plus optional provenance/temporal slots (`activity`, `agent`, `learned`, `basis`, `status`) parsed as typed data fields.
7. **`question <id> { text: "<text>", answers-with: [<id>, ...] }`** — Competency question with text and reference list.

### 2.4 Reserved-but-Unimplemented Keywords

Keywords reserved for Milestones #3–#7: `rule`, `derive`, `import`, `module`, `map`, `session`, `candidate`, `pick`, `closed`.

If any reserved keyword appears as a construct keyword in v0, the parser emits `E_UNIMPLEMENTED_CONSTRUCT` (`blocked`) and never silently accepts or ignores it.

### 2.5 Fail-Closed Parsing, Uniqueness, and Verdicts

- **No silent recovery:** Any lexical, structural, unknown-key, duplicate-ID, or resource-bound failure yields `verdict = blocked`, `board = None`, and a non-empty list of machine-readable diagnostics (`code`, `span`, `message`, optional `fix_hint`). Parse errors never raise unhandled tracebacks and never emit a partial AST labelled `complete`.
- **Duplicate IDs:** Declaration IDs are unique within a board across all declarations (terms, pins, relations, strings, cards, questions), and field/parameter names are unique within any block. Duplicates emit `E_DUPLICATE_ID` or `E_DUPLICATE_KEY` (`blocked`) — never merged, never last-wins.
- **Empty board honesty:** A syntactically valid board containing zero declarations (`board Empty version "0.1" {}`) returns `verdict = unknown` (never `complete`), with `counts["declarations"] == 0` and `absence_claimable == False`.
- **Complete parse:** A syntactically valid board with at least one declaration and zero diagnostics returns `verdict = complete` (meaning *parsed cleanly* — static type checking and evidence validation are explicitly not yet wired in v0 and `absence_claimable` remains `False`).

### 2.6 Resource Bounds

All bounds are enforced prior to heavy allocation or deep recursion:

| Bound | Default | Allowed Range | Diagnostic |
|---|---|---|---|
| `max_input_bytes` | `1_048_576` | `1` .. `10_485_760` | `E_BOUND_INPUT_SIZE` |
| `max_nesting_depth` | `16` | `1` .. `64` | `E_BOUND_NESTING_DEPTH` |
| `max_identifier_length` | `128` | `1` .. `512` | `E_BOUND_IDENTIFIER_LENGTH` |
| `max_string_length` | `16_384` | `1` .. `262_144` | `E_BOUND_STRING_LENGTH` |
| `max_declarations` | `10_000` | `1` .. `100_000` | `E_BOUND_DECLARATION_COUNT` |
| `max_int_digits` | `18` | `1` .. `36` | `E_BOUND_NUMBER_MAGNITUDE` |

Caller policy dictionaries are strictly validated: `None` selects bounded defaults; unknown keys, `bool` values (`isinstance(x, bool)`), floats/`NaN`/`Infinity`, negative/zero values, or values exceeding ceilings return `blocked` with named diagnostics.

---

## 3. End-to-End Generic Example

```text
board LibraryCatalogue version "0.1" {
    term Work {
        differentia: "An intellectual or artistic creation."
    }

    term Book {
        is-a: Work
        differentia: "A Work published as bound or digital paginated volumes."
        params {
            title: string
            year: int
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
    }

    pin author_001 of Author {
        display_name: "A. Researcher"
    }

    string edge_001: book_001 --authored_by--> author_001

    card card_001 about edge_001 {
        source: "Catalogue record CAT-2024-001"
        confidence: [0.85, 0.95]
        valid: "2024-01-01/open"
    }

    question cq_001 {
        text: "Who authored book_001?"
        answers-with: [book_001, edge_001, author_001]
    }
}
```

---

## 4. Open Questions (Deferred to Later Milestones)

1. **Canonical comment handling (Milestone #2):** Whether comments are dropped during canonicalization (making comment edits hash-neutral) or deterministically attached to declarations.
2. **Error recovery mode:** Whether future editor/LSP tooling (Milestone #8) needs an opt-in recovery pass that emits `verdict = partial` with an explicit dropped-span denominator; v0 strictly fails closed to `blocked`.
3. **Structured temporal & unit syntax (Milestones #3–#4):** In v0, `valid` is a string slot and `confidence` is a two-number interval literal; richer date/duration/Allen-relation syntax will be refined in Milestone #4.
4. **Rule, import, mapping, and elicitation block grammars (Milestones #5–#7):** Currently reserved keywords that fail closed with `E_UNIMPLEMENTED_CONSTRUCT`; their concrete blocks will be specified in dated design notes when each milestone opens.
