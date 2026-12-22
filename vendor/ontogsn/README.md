# vendor/ontogsn: OntoGSN-Main and OntoGSN-Augmentation, copied in

Each path here is the path of the file in `OntoGSN_fortiss`. So
`vendor/ontogsn/ontology/ontogsn-main.ttl` is `ontology/ontogsn-main.ttl`
there.

| Field | Value |
|---|---|
| Upstream | `OntoGSN_fortiss` |
| Revision | `4ef8ade`, on the branch `release/2026.12.0` of OntoGSN 2026.12.0, which has no tag yet: OntoGSN-Main 1.5.0, shapes 1.4.0, OntoGSN-Augmentation 0.8.0 |
| Vendored | All files of the table below, at `4ef8ade`. Each one is the upstream file, byte for byte. Only this README is a file of the hub |
| Read by | `tools/ac/rules.py` runs the rules that the process selects, as SPARQL or as SWRL, after each box of a run. `tools/eval_reasoners.py` and `tools/eval_cia.py` run all 82 rules through it. `tools/ac/checks.py` loads the shapes for `tools/selftest_runner.py` and for the builder of the OntoGSN Workbench. No evaluation tool reads the shapes. `tools/gen_cq_audit.py` and `tools/tables_paper.py` read the registries and the two ontologies. `tools/reasoners/smoke.py --ontogsn` reads the two ontologies. Each runner applies the rules in the order of the registries |

## Files

The folder holds 184 files: 170 queries and rules, 2 registries, 2 ontologies, 2 shape files and 8 texts, with this README.

| Path | What it is |
|---|---|
| `ontology/ontogsn-main.ttl` | OntoGSN-Main 1.5.0, with its 63 SWRL rules. A check parses it into the data graph beside the case |
| `ontology/shapes/ontogsn-main-shapes.ttl` | The SHACL shapes 1.4.0 of OntoGSN-Main: 87 shapes, 15 of them with a SPARQL constraint (17 constraints in all) |
| `ontology/queries/RQ-GSN-*.rq`, `ontology/queries/WQ-GSN-*.rq`, `ontology/queries/README.md` | The 34 reads and the 16 writes of OntoGSN-Main, and their catalogue. The steps of `process/rsc-audit.json` name two of the reads |
| `ontology/queries/rules/RL-GSN-*.rq`, `ontology/queries/rules/README.md` | The rules of OntoGSN-Main as SPARQL updates, one file each, 63 in all, and their catalogue. Each is the twin of a SWRL rule of the same name in `ontology/ontogsn-main.ttl`. `tools/ac/rules.py` runs the ones that `process/rsc-audit.json` selects, after a box of a run |
| `ontology/queries/registry.csv` | One row per query or rule of OntoGSN-Main, 113 in all: its ID, its file, its text, its group, the order in which a runner applies a rule, and the old IDs that the ID replaces (`replaces`) |
| `augmentation/ontogsn-augmentation.ttl` | OntoGSN-Augmentation 0.8.0 (`gsnaug:`), with its 19 SWRL rules: owners, issues and responses, the class `gsnaug:Mechanism` with its can and did properties, artefact parts, systems and requirements |
| `augmentation/shapes/ontogsn-augmentation-shapes.ttl` | Its SHACL shapes: 26 shapes, 4 of them with a SPARQL constraint. A check validates with them and with the shapes of OntoGSN-Main |
| `augmentation/queries/RQ-AUG-*.rq`, `augmentation/queries/README.md` | Its 34 reads, and their catalogue. The arrows of `process/rsc-audit.json` name the ones that the drawing of the process names |
| `augmentation/queries/rules/RL-AUG-*.rq`, `augmentation/queries/rules/README.md` | Its rules as SPARQL updates, 19 in all, and their catalogue. A revise issue becomes a challenge (group `revise_issue_challenges`). A resolve issue becomes a defeat (`resolve_issue_defeats`). A part inherits what checks its artefact (`RL-AUG-part_inherits_checkable_with`). The newest report of a mechanism that decides truth sets the truth value of the solution (`truth_from_report`), and the newest report of one that decides validity sets its validity (`validity_from_report`). The goal that an issue becomes takes the description of the issue as its statement and the contexts of what it challenges, when it has none (`issue_goal`). An element that is not valid makes the elements that depend on it not valid (`validity_propagation`) |
| `augmentation/queries/derivations/RL-AUG-*.rq`, `augmentation/queries/derivations/README.md` | The 4 derivations, and their catalogue. Three are of the group `mechanism_terms`: what a mechanism reads and writes, derived from the SHACL shape or the SWRL rule that implements it (`gsnaug:implements`). `RL-AUG-current_report` sets the pointer `gsnaug:currentReport` from the reports. Nothing in the hub runs them |
| `augmentation/queries/registry.csv` | One row per query, rule or derivation of the Augmentation, 57 in all, with the same columns |
| `augmentation/README.md`, `augmentation/HOW-TO.md` | The upstream description and manual of the Augmentation. Nothing reads them |

The vendored queries (`*.rq`) are the upstream files, byte for byte. The
file name of each is its ID. They hold no comments, apart from the
`# name:` line of a rule, which `tools/ac/rules.py` reads, and the
`# expect:` line of a query. Upstream keeps no file of query comments:
the design records give the reasons of each query, and the catalogue of
each query folder explains it. `docs/QUERY-COMMENTS.md` of this repository
holds the notes on the hub's own queries, and what each copy under
`process/ontogsn/` adds.

## Where the two forms of a rule differ

Each rule has a SWRL form in an ontology and a SPARQL form in a file of
its own. `process/README.md`, "What SWRL can state of each rule", compares
the two forms of each rule. Two differences matter for a tool that runs
the SWRL forms:

| Rules | Difference | What it means here |
|---|---|---|
| The groups `truth_from_report` and `validity_from_report` | The SWRL forms read the pointer `gsnaug:currentReport`. The pointer names the newest report that is not struck, of one mechanism over one artefact or part. The SPARQL forms do not read it | `process/augmentation/WQ-RSC-check_evidence_report.rq` sets the pointer. Without the pointer, the SWRL forms derive nothing, and they report no error |
| The group `confidence_relations` | The SWRL forms have a guard against a loop, `schema:identifier(?R1, ?ID)`. On a strategy with two parents or two children, the SPARQL forms of `RL-GSN-strategy_confidence_relation` and `RL-GSN-goal_strategy_confidence` give more nodes than the SWRL forms | Upstream knows the difference. One match per rule does not show it |

## Why these are here and not resolved from a sibling

The hub reads OntoGSN from this copy (`ONTOGSN` in `tools/ac/config.py`),
and not from a checkout of `OntoGSN_fortiss` beside it. So the runs, the
evaluations and the SHACL check need no such checkout and no network.

The case names the ontology by its IRI
(`owl:imports <https://w3id.org/OntoGSN/ontology>`), and not by a path of
this copy.

## Refreshing

1. Run `python tools/eval_impact.py <evaluated> <new>` before the copy. It
   says which evaluations the new revision makes stale (root `CLAUDE.md`,
   "Checks").
2. Copy these files from the commit of `OntoGSN_fortiss` to the same path
   under `vendor/ontogsn/`: `ontology/ontogsn-main.ttl`,
   `ontology/shapes/ontogsn-main-shapes.ttl`, the folder `ontology/queries/`
   with `rules/`, the registry and the READMEs, and from `augmentation/` the
   ontology `ontogsn-augmentation.ttl`, `shapes/ontogsn-augmentation-shapes.ttl`,
   the folder `queries/` with `rules/`, `derivations/`, the registry and the
   READMEs, `README.md` and `HOW-TO.md`. Take the files from the commit, for
   example with `git archive`, and not from the working tree.
3. Update the rows `Revision` and `Vendored` and the counts above. Name the
   upstream revision in the commit message. Say there what the refresh
   changes for the hub. This file describes the vendored revision only, and
   the commits hold the record of each refresh.
4. Run `python tools/selftest_process.py`, `python tools/selftest_runner.py`
   and `python tools/gen_cq_audit.py --check`. The selftest of the runner
   makes sure that every selected rule still has its SPARQL and its SWRL
   twin, and that the selection of the process runs. A new text of a
   registry makes `docs/CQ-AUDIT.md` stale: `python tools/gen_cq_audit.py`
   writes it again.
5. `python tools/tables_paper.py` stops when the count of the rules, the
   reads or the writes is not the count that it expects (`EXPECT`). It also
   stops when a rule of OntoGSN-Main has no section in `RULE_SECTIONS`. Copy
   the section from `development/design/ontogsn-design-sections.ttl` of the
   new revision.

Some files here can have an improved copy under `process/ontogsn/`, at the
same path, which replaces them wherever they run. Its README lists each copy
and what it changes. After a refresh, compare each copy with its new vendored
file. Delete the copy when upstream has the fix, and otherwise carry the
fix over to the new upstream text.

## Not vendored

| Upstream path | Why it is not here |
|---|---|
| `ontology/serializations/`, `augmentation/serializations/` | The generated forms of the two ontologies (RDF/XML, JSON-LD, a Turtle copy with the file name `ontogsn.ttl`, and the two ontologies in one file). The hub reads the two source files. Upstream makes the generated forms again at the release, so at `4ef8ade` they are not current |
| `ontology/shapes/ontogsn-shapes_0_full.ttl` | A second copy of the shape file, under the name that a link of w3id.org names. Upstream copies it from `ontology/shapes/ontogsn-main-shapes.ttl` at the release, so at `4ef8ade` it is not current |
| `ontology/example/`, `augmentation/example/` | The example case of OntoGSN and the test data of the Augmentation. Nothing here runs them |
| `ontology/README.md`, `ontology/shapes/README.md`, `augmentation/shapes/README.md`, `augmentation/catalog-v001.xml` | Nothing here reads them |
| `alignments/`, `development/`, `docs/` | OntoGSN-Alignments, OntoGSN-Design with the tools, and the website. The hub evaluates none of them. The design file `development/design/ontogsn-design-sections.ttl` states the section of the GSN standard of each rule, and OntoGSN-Main does not. `tools/tables_paper.py` holds a copy of these sections (`RULE_SECTIONS`) |

The SWRL rules need no file of their own: they are `swrl:Imp` resources in
`ontology/ontogsn-main.ttl` (63) and in
`augmentation/ontogsn-augmentation.ttl` (19). Each is a blank node, and its
`rdfs:label` names it. The SHACL shapes have no
SHACL rules (`sh:rule`). Their SPARQL constraints (`sh:sparql`, 17 in the
shapes of OntoGSN-Main and 4 in those of the Augmentation) run
with the shapes under a check. The `rule_*.sparql` files under `docs/playground/assets/data/queries/` upstream are
not OntoGSN rules: they belong to the car example of the website.
Upstream, `ontology/example/run_rules.py` and the tools under
`development/dev_tools/` drive the rules. Here `tools/ac/rules.py` does that.
