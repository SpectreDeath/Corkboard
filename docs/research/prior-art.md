# Prior art to mine concept-first

> ⚠️ **Pre-alpha design exploration** — see the repository README. This is a
> mining shortlist, not an adoption list: take the concept, leave the
> implementation and the dependency.

Each entry: why it is relevant to Corkboard in one line, and its mining
status. "Mined" means read and mapped concept-first against Corkboard's
shape; it does not mean adopted.

## Shortlist

- **LOOM / PowerLoom classifier** — the 1990s frame-based ontology language
  whose classifier checks definitions at declaration level; closest prior art
  to a declared taxonomy with a checker, and the reason this project is not
  called Loom. *Status: not yet mined (name-collision search only,
  2026-12-30).*
- **DARPA Dialog / SADL** — the controlled-English ontology dialogue surface
  behind Ontology-Spider's design; elicitation and confirmation dialogue as
  language surface, not chat bolted on. *Status: not yet mined (Em-Cubed has
  only an echo-string shape; see the inventory).*
- **SHACL / SPARQL / OWL / SKOS / PROV-O vocabularies** — the existing
  vocabulary stack Corkboard must interoperate with or deliberately replace:
  shapes/constraints, query, class logic, taxonomy/thesauri, provenance.
  *Status: partially mined — vocabulary-first elicitation and pick-and-roll
  reuse audit landed in Brain-Harness onto #1–#2 (2026-12-29); SHACL engine
  depth in Em-Cubed is a stub (see inventory).*
- **Prolog / Datalog** — the inference substrate: rules as edges, taxonomy as
  data + rules, derived relations with derivation receipts. *Status:
  partially mined — working surfaces exist in Em-Cubed (PySWIP lock/consult
  cache, pyDatalog caps/cache; see inventory); not yet mined as language
  design (what Corkboard declares vs what the engine infers).*
- **Blood migration rules + agent skill file** — a breaking-changes language
  shipping machine-applicable migration rules with releases, and an in-repo
  skill file teaching agents the language; both are process prior art for a
  pre-alpha language that expects to break. *Status: Blood mined
  concept-first 2026-12-25 (effects/certification); migration-rules and
  skill-file mechanics noted 2026-12-30, not yet mined in depth.*
- **Onto-Explorer vocabulary elicitation** — vocabulary-first front end:
  describe domain → candidate terms across vocabularies → overlap/specialist
  check → competency questions; the elicitation hole Corkboard's front end
  fills. *Status: mined 2026-12-29 concept-first, not adopted; shaped
  Brain-Harness onto #1–#8.*

## Mining rules

- Concept-first: what problem shape does it solve, and does Corkboard have
  that shape? Implementation, stack, and licensing stay behind.
- Record the date mined and what was taken; "not yet mined" stays until the
  mining actually happens.
- Absent bridges are reported as absent. A vocabulary having no construct
  for something Corkboard needs is a finding, not a gap to paper over.
