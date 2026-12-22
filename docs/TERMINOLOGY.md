# Terminology of the evaluations

Status: draft, in iteration.

This file gives one name to each thing of the audit evaluation (Quant2), and it shows how the
things combine. The pipeline is `(Prep, Qual, Quant1, Quant2, Quant3, Post)`. Quant2 is the most
complex part, so this file starts with it. The other parts follow later. The section "The
thematic areas" says how the other parts use the things of Quant2.

## Notation

The notation is the one of set theory.

| Sign | Meaning |
| :--- | :--- |
| `{a, b}` | A set: a list of values without order |
| `{1, ..., R}` | The set of the numbers from 1 to R |
| `X × Y` | The product: the set of all pairs of one value of X and one value of Y |
| `S ⊆ X × Y` | S holds only some of these pairs: the combinations that exist |
| `X ∪ Y` | The union: one set with the elements of X and the elements of Y |
| `𝒫(X)` | The set of all subsets of X |
| `\|X\|` | The number of elements of X |
| `(X, Y)` | A tuple: one fixed thing with the parts X and Y, in this order |
| `(x_1, ..., x_M)` | A sequence: values in an order |
| `f : X → Y` | A function: f takes one element of X and gives one element of Y |

Each line of the model defines a set with a plural name. The singular means one element of the
set. Use `=` when each combination exists, and `⊆` when only some exist. Three kinds of things are
no sets:

| Thing | Form | Reason |
| :--- | :--- | :--- |
| `Audit`, `Audit_Process`, `Domain_Ontology` | Tuple | Each is one fixed thing |
| `Sequence(Play)` | Sequence | The turns of a play run in an order |
| `Scope`, `Design`, `Instantiate`, `Find` | Function | Each makes a result from inputs |

## The model

The model has no value of the experiment in it.

```
# Quant2
Configurations      = Rule_Engines × Audit_Cycles
Repeats             = {1, ..., R}
Plays               ⊆ Configurations × Repeats
Quant2              = Plays

# The audit: structure, without data
Audit               = (AC_Template, Audit_Process)
GSN_Element_Types   = {Goal, Strategy, Solution, Context, Assumption, Justification}
AC_Template         ⊆ Identifiers × GSN_Element_Types × Statements × 𝒫(Instantiable_Parameters)
Parent_Links        ⊆ AC_Template × AC_Template
Audit_Process       = (Activities, Inputs)
Activities          ⊆ Activity_Names × Designated_Persons × Outputs
Outputs             = 𝒫(Write_Queries) × 𝒫(Rules)
Inputs              ⊆ Activities × Activities × Paths × 𝒫(Read_Queries)

# The data
Domain_Ontology     = (Organization, Requirements, Software, Controls, Evidence_Files, Persons, Issues, Responses, Questions, Answers, Scripts, Findings, Resolutions, Refusals, Losses, ...)
Combinations        ⊆ Software × Controls
Evidence            ⊆ Combinations × Evidence_Types × Evidence_Files
World               = {Organization} ∪ Software ∪ Combinations ∪ Evidence ∪ Issues ∪ Questions ∪ Findings ∪ Losses
Criteria            ⊆ 𝒫(Software) × 𝒫(Controls) × 𝒫(Combinations) × 𝒫(Evidence) × 𝒫(Issues) × 𝒫(Questions) × 𝒫(Findings) × 𝒫(Losses)

# The audit cycle and the play
Audit_Cycles        ⊆ Years × Audits × Domain_Ontologies × Criteria
Person_Answers      = values that the designated persons supply
Turns               ⊆ Activities × World
Sequence(Play)      = (Turn_1, ..., Turn_M)
```

## The functions

```
Scope               : AC_Templates × Criteria × Domain_Ontologies → Worlds
Design              : AC_Templates × Turn_Structures × Unknown_Terms → Audit_Processes
Instantiate         : Audits × Worlds → ACs
Find                : Turns × 𝒫(Person_Answers) × Worlds → Turn_Data
```

## The experiment

Quant2 varies two things: the rule engine and the world. Everything else is fixed.

```
# Fixed
Computer            = reference laptop
Database            = Oxigraph
Year                = 2025
Audit               = (RSC template, RSC process)
Domain_Ontology     = full domain ontology

# Varied
Rule_Engines        = {sparql, swrl}
Criteria            = {n1, n5, n10, n20, worst}
R                   = 3, and 1 for worst
|Plays|             = 2 · 4 · 3 + 2 · 1 · 1 = 26

# The RSC audit
|AC_Template|       = 22
|Activities|        = 39
|Inputs|            = 58
|Rules|             = 18
Paths               = {happy, automation, revision, resolution, failure, clarification}
Evidence_Types      = {design and implementation, test of effectiveness}
```

Each world has the name of its criteria. So Quant2 has 5 audit cycles, 5 worlds and 10
configurations.

| World | Software | Controls | Combinations | Issues | Questions | Findings | Refusals | Losses | Turns of a play (`M`) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| n1 | 1 | 1 | 1 | 3 | 4 | 1 | 0 | 0 | 198 |
| n5 | 5 | 5 | 5 | 5 | 6 | 4 | 2 | 1 | 452 |
| n10 | 10 | 10 | 10 | 15 | 12 | 7 | 3 | 1 | 1,073 |
| n20 | 20 | 20 | 20 | 30 | 24 | 14 | 6 | 2 | 2,146 |
| worst | 20 | 20 | 400 | 50 | 36 | 21 | 9 | 2 | not played yet |

A finding has a resolution, or it has a refusal: a role refuses to resolve it, and the control
fails. A loss is an evidence file that no person can produce, and its control fails too.

In `n1` to `n20`, each combination has one evidence file for each evidence type. In `worst`, it
has 3 evidence files. A claim issue adds one evidence file. A script makes one evidence file of
each software product.

## The thematic areas

The evaluations cover three thematic areas (`docs/EVALS.md`, "Overview"). Each area has a
qualitative part and a quantitative part. `Qual` holds the three qualitative parts. All parts take
their data from the same worlds.

| Area | Qualitative | Quantitative | What the area takes from the model |
| :--- | :--- | :--- | :--- |
| GSN operations | Qual1 | Quant1 | The rules, the read queries and the write queries of OntoGSN, over the AC of a world |
| Software audits | Qual2 | Quant2 | The audit over a world: the model of this file |
| Change impact analysis | Qual3 | Quant3 | The AC of a world at the end of its audit cycle, and the domain ontology around it |

The pre-checks filter the rule engines and the database of the quantitative parts. So they come
before Quant1. Quant1 and Quant3 take all five worlds, as Quant2 does. The proofs of the
qualitative parts run over the world `n10`.

## Words of the repository

The repository and the paper use other words for some terms of this file.

| Term here | Word in the repository | Where |
| :--- | :--- | :--- |
| Activity | box, `step` | `process/rsc-audit.json`, the record `steps.json` of an audit run |
| Input | arrow, with the fields `from`, `to`, `path` and `query` | `process/rsc-audit.json` |
| Turn | task, with the id `t1`, `t2`, ... | `steps.json` |
| Element of `World` in a turn | `item`, a binding of keys such as `control = CHG01` | `steps.json` |
| Combination | control claim. The paper says software-control combination | the queries, the paper |
| Evidence type | procedure | the queries |
| Person answers of one cycle | the play spec | `process/play.json` of a world |
| Criteria of one cycle | `criteria.json`, and the sizes `WORLDS` that give it | the root of a world, `tools/gen_world.py` |
| Domain ontology | the folder `domain/`, with `kg/` | `evaluation/databases/worlds/`, not tracked |
| Rule engine | version of the audit process, `sparql` or `swrl` | `tools/eval_audit.py`, the field `rules.engine` of `process/rsc-audit.json` |
| Configuration | cell: one world under one version | `tools/eval_audit.py`, `cells.jsonl` of a result folder |
| Repeat | the option `--repeat` | `tools/eval_audit.py` |

## Notes

### The data

- `Domain_Ontology` holds the classes (TBox) and the instances (ABox) of the organization. It
  has no audit in it.
- A world is the audit-relevant part of the domain ontology. `Scope` selects it: the template
  says which kinds of things count, and the criteria say which instances count. Each world is
  the RSC audit at one scope, and the worlds are nested: `n1 ⊆ n5 ⊆ n10 ⊆ n20 ⊆ worst`.
- Every world has the same structure and the same kinds of things, issues included. The worlds
  differ only in size. `n1` is the one exception: it has one control, so it holds no refusal
  and no loss.
- One rule gives each count of a world: one regulation for each control, one mechanism for each
  evidence type and one for each software product, and one owner and one developer for each
  software product. Each world has the three kinds of issue: evidence, relation and claim.
- The full domain ontology holds everything that any world holds, because `Scope` only
  removes. `worst` keeps nearly all of it.
- A criteria is a list of instances for each kind that the template counts: the software
  products, the controls, the combinations, the evidence files and the issues. `Scope` adds what
  the template reads around them, for example the owner of a software product and the regulation
  of a control.
- The domain ontology also holds the part that a change enters after an audit cycle, for example
  a pull request or a licence. No read of the audit takes this part. `Scope` keeps the part of
  the instances of a criteria, and Quant3 reads it.
- "World" always means a world, and never the full domain ontology. "System" always means the
  whole audit-relevant IT system of an organization, and never one software product.
- The public example `rsc` of the OntoGSN Workbench is for show, and it is no world of an evaluation.
- The rule data of Quant1 is the only data outside the worlds: N matches of each rule, which no
  scoped AC holds.

### The audit

- An element of `AC_Template` is a GSN element. The RSC template uses five of the six types,
  and no assumption.
- An instantiable parameter is a token in the identifier or the statement of an element, which
  an instantiation replaces with a value, for example `<audit>` in `<a>.G1`. The GSN standard
  uses the term (pages 27 and 97).
- An element with no instantiable parameter is a constant element, and it appears once in the
  AC. An instantiable element appears once for each combination of values that exists in the
  world.
- `AC_Template` has two roles. In `Scope`, it selects the world. In `Instantiate`, it gives the
  structure of the AC.
- The inputs of an activity are the elements of `Inputs` with this activity as their second
  part. The start activity has none. The read queries belong to the input, not to the activity.
- People do `Design` once. Quant2 takes the process as a fixed input.
- The rules run until a round adds no new fact.

### The play

- A play is one execution of one configuration. A repeat is a separate play.
- An activity is a unit of the design. A turn is a unit of run time: one activity over one
  element of the world.
- `Turns` holds the pairs that can occur. `Sequence(Play)` gives the turns of one play in their
  order.

## Open points

| Point | What is missing |
| :--- | :--- |
| `Turn_Structure`, `Unknown_Terms` | A definition, or the decision that `Design` does not need them |
| `ACs`, `Turn_Data` | A definition of the results of `Instantiate` and `Find` |
| `World` | The process has the keys requirement, clarification and response, and `World` has no part for them. Clarifications and responses probably come from the persons. If so, a turn takes an element of `World ∪ Person_Answers` |
| Turns at the level of the audit | The tasks `t1` to `t3` have only the audit and the cycle as keys. Decide if their element is `Organization` |
| `Turns` | Which elements fit which activity. The keys of the activity decide that, probably through the field `instantiates` of `process/rsc-audit.json` |
| Combination | One term for the paper, the repository and the pipeline |
| Words of the design of experiments | Whether the paper says factor, level, replicate and run |
| The paper | One sentence at the first use of "domain ontology": it includes the instances |
| "System" for one software product | Where "system" means one software product, it becomes "software product": the values `system` and `system_label` of the key `software` in `process/rsc-audit.json` |
| "Product" in the generator | The options `--products` and `--every-product` of `tools/gen_world.py` and the size `products` say "product", and their help texts say "software product". Use one term |
| `Prep`, `Post` | A definition. `docs/EVALS.md` puts the data and the pre-checks first |
| `Qual` | The pipeline has one `Qual`, and `docs/EVALS.md` has three parts: Qual1, Qual2 and Qual3. Decide whether the pipeline names them |
| Quant1 | The model has no sets for it: the operations (rules, read queries, write queries), the reasoners, and the cells of an operation, an engine and a world. The rule data is no world |
| Quant3 | The model has no sets for it: the changes, the scenarios and the rule settings. A change enters a part of `Domain_Ontology` that is outside `World`, for example a pull request or a license |
