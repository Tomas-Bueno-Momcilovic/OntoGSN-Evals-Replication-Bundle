# Evaluations

## 1. Design
Note to Claude: Do not edit this section directly.

### 1.1 Overview

The evaluations cover three thematic areas. Each area has a qualitative evaluation, with competency questions, and a quantitative evaluation, with queries, runners, datastores and reasoners.

| Thematic area | Ability of the OntoGSN framework to support | Qualitative | Quantitative |
| --- | --- | --- | --- |
| GSN operations | Classic GSN assurance operations, e.g., add a solution, reason over the AC | Qual1 | Quant1 |
| Software audits | The operations of an audit cycle, as modeled on a realistic "regulatory software controls" (RSC) auditing case | Qual2 | Quant2 |
| Change impact analysis | Change impact analyses for the period between two audit cycles, as modeled on the RSC audit | Qual3 | Quant3 |

| Step | Area | Question | Reported in |
| --- | --- | --- | --- |
| Pre-check: reasoners | All | Which reasoners are suitable candidates, and which rules does each one support? | Paper, one sentence |
| Pre-check: database | All | Which candidate database is the most suitable for the evals? | Paper, one sentence. Website, the numbers |
| Qualitative evaluation 1 (Qual1) | GSN operations | Can OntoGSN, without and with the Augmentation, answer the competency questions of the GSN operations? | Paper |
| Qualitative evaluation 2 (Qual2) | Software audits | Can OntoGSN, without and with the Augmentation, answer the competency questions of an audit cycle? | Paper |
| Qualitative evaluation 3 (Qual3) | Change impact analysis | Can OntoGSN, with a domain ontology, answer the competency questions of a change impact analysis? | Paper |
| Quantitative evaluation 1 (Quant1) | GSN operations | How do the rules, the reads and the writes perform in isolation, and the rules across different reasoners? | Paper |
| Quantitative evaluation 2 (Quant2) | Software audits | How does an audit cycle with OntoGSN perform, from the smallest scope to the worst case? | Paper |
| Quantitative evaluation 3 (Quant3) | Change impact analysis | How does a change impact analysis perform on the AC at the end of an audit cycle? | Paper |

### 1.2 Data

- **One dataset**: All three areas evaluate on the same worlds. The docstring of `tools/gen_world.py` defines a world, and `evaluation/databases/README.md`, "The dataset", gives the sizes.
- **Generation**: `Scope : AC_Templates × Criteria × Domain_Ontologies → Worlds`. A world is the audit-relevant part of the domain ontology of an organization. The AC template says which kinds of things count, and the criteria say which instances count. All worlds come from the RSC template and one domain ontology, and only the criteria differ.
- **Sizes**: `n1`, `n5`, `n10`, `n20` and `worst`, with `n1 ⊆ n5 ⊆ n10 ⊆ n20 ⊆ worst`. `worst` is the realistic worst case.
- **Structure**: Every world has the same structure and the same kinds of things, issues included. The worlds differ only in size, and no world is a special case.
- **Use of a world**:
  - **Pre-check: reasoners**: The AC of one world at six moments of its audit cycle, for the 18 rules of the audit as one set.
  - **Pre-check: database; Quant2**: The audit cycle of the world, as a play.
  - **Quant1**: The AC of the world at the end of its audit cycle.
  - **Quant3**: The AC of the world at the end of its audit cycle, with the cycle closed, and the part of the domain ontology that a change enters.
  - **Qual1; Qual2; Qual3**: The world `n10`, which carries the proof of each competency question.
- **Rule data**: The only data outside the worlds. An audit cycle makes only the 18 rules of the audit fire. So each of the 82 rules has data of its own: N matches of the rule, for N = 1, 10, 100 and 1000. The pre-check of the reasoners and Quant1 use it.
- **Example**: The public example `rsc` is for show. It is no world of an evaluation.

### 1.3 Pre-checks

- **Order**: The pre-checks run first, or right after the qualitative evaluations. They are the filter for all quantitative evaluations: Quant1, Quant2 and Quant3 take only the database, the reasoners and the rules that pass.
- **Reasoners**: Which reasoners are suitable candidates for the evaluations, and which rules does each one support?
  - Candidates: SWRLAPI 2.1.4 with Drools; Openllet 2.6.5 (i.e., maintained Pellet); HermiT 1.4.5.519; GraphDB 10.5.0 reasoner; owlready2 0.47 with Pellet 2.3.1.
  - Method: Each candidate takes all 82 rules. Then each rule runs alone over its rule data, in one pass, against the triples that the rule must derive. Then the candidates vote on each derived triple, and the SPARQL form of each rule is compared with the majority. Then the 18 rules of the audit run as one set over the AC of a world, and each candidate is compared with the reference, SWRLAPI with Drools.
  - Result: The reasoners of Quant1 to Quant3, and the rules that each reasoner does not support.
- **Database**: Which candidate database is the most suitable for the evals?
  - Candidates: rdflib 7.6.0; Oxigraph (pyoxigraph 0.5.13); GraphDB 10.5.0.
  - Method: the same plays on each candidate, with the times of the queries.
  - Result: The database of Quant1 to Quant3.

### 1.4 Qualitative evaluations

- **Method**: Each area has a list of competency questions. A question has a stored query or a rule: a read (`RQ-`), a write (`WQ-`) or a rule (`RL-`). The proof runs each query over a world and records its answer. The result names what each question needs: OntoGSN-Main alone, the Augmentation, or a domain ontology.
- **Qual1: GSN operations**: The competency questions of the catalog of OntoGSN: 68 reads, 16 writes and 82 rules.
- **Qual2: software audits**: The competency questions of an audit cycle: the 59 reads and the 82 operations of the RSC audit process. `docs/CQ-AUDIT.md` is the record. For each read and each operation, it names the questions of the catalog with the same question and the ontology that the query needs.
- **Qual3: change impact analysis**: The competency questions of a change impact analysis: the question of each scenario of Quant3, and the question of the next cycle. `docs/CQ-CIA.md` is the record. Each scenario is a change (a write) and a question (a read).
- **Overlap**: A question that Qual1 and Qual2 share belongs to Qual1, which comes first.

### 1.5 Quantitative Evaluation 1: GSN operations

- **Question**: How do the GSN operations perform in isolation? How do the rule operations perform across different reasoners?
- **Independent variables**:
  - **Type of reasoning engine**: SWRLAPI 2.1.4 with Drools; Openllet 2.6.5 (i.e., maintained Pellet); HermiT 1.4.5.519; GraphDB 10.5.0 reasoner; SPARQL engine as reasoner.
  - **Operation**: The rule itself. The read or the write itself.
  - **World size**: The AC of a world at the end of its audit cycle (`n1`, `n5`, `n10`, `n20`, `worst`), resulting in a number of triples. For the rule data, the number of matches of a rule.
- **Ruleset**: 82 rules (63 OntoGSN-Main, 19 Augmentation). Over the rule data, each rule runs alone, and all rules run in one pass. Over the worlds, the 18 rules of the audit run as one set, and the 14 of them that HermiT runs as a second set.
- **Queries**: The 68 reads and the 16 writes of the catalog of OntoGSN. `tools/eval_catalog.py` measures them over the graph at the end of the play of each world.
- **Fixed by the steps before**: The database, the candidate reasoners and the rules that each one supports (pre-checks).
- **Dependent variable**: Execution time of a warm pass, in milliseconds (ms). The fixed "warm-up" time is reported as a single number per reasoner.
- **Result**: The times of each operation, and the reasoner of each rule in Quant2 and Quant3.

### 1.6 Quantitative Evaluation 2: software audits

- **Question**: How does an audit cycle with OntoGSN perform, from the smallest scope to the worst case?
- **Independent variables**:
  - **Version of the audit process**: SPARQL only (`sparql`); SPARQL + SWRL + guards (`swrl`).
  - **World size**: The criteria of the world (`n1`, `n5`, `n10`, `n20`, `worst`), resulting in a starting number of triples.
  - **Operation**: The activity, and the whole play.
- **Ruleset**: The 18 rules that the audit selects.
- **Fixed by the steps before**: The database (pre-check) and the reasoner of each rule (pre-check, Quant1).
- **Dependent variable**: Execution time per activity and for the whole play, in milliseconds (ms).
- **Plays**: 3 plays for each version and world, and 1 play for `worst`: 26 plays.

### 1.7 Quantitative Evaluation 3: change impact analysis

- **Question**: One audit cycle is complete, and then something changes in the organization. How long does the analysis of the change take, and how large is its impact, at each scale?
- **Independent variables**:
  - **Version of the analysis**: SPARQL only (`sparql`); SWRL + guards (`swrl`).
  - **World size**: The AC of a world at the end of its audit cycle (`n1`, `n5`, `n10`, `n20`, `worst`), with the cycle closed, resulting in a starting number of triples.
  - **Scenario**: A change in the domain and its impact on the AC (on an instantiation, on the evidence of a solution, by a defeater, on a context, by a revised term); a state of the AC and its impact on the organization; all six kinds of change, mixed.
  - **Number of changes**: One change; one change per software product.
  - **Rule setting**: All rules; the rules of the analysis only.
- **Ruleset**: The 82 rules of OntoGSN-Main and of the Augmentation, and the 15 rules of the analysis (`RL-CM-`), by the groups of the scenario.
- **Fixed by the steps before**: The database (pre-check), the reasoner of each rule (pre-check, Quant1), and the AC at the end of the audit cycle (Quant2).
- **Dependent variables**: Execution time of the analysis after a change, in milliseconds (ms); the impact, as the triples that the analysis adds and removes; the work of the next cycle, as the elements of the AC and the entries of the domain that the change flags.
- **Passes**: 3 passes for each cell. Each pass draws its own targets of the changes, by seed.

### 1.8 Confounding variables

- **Cold vs warm start**: Cold start is the mode that just adds some fixed "warm-up" time per reasoner, so we should only report warm-start mode results. The fixed "warm-up" time can/should be reported as a single number per reasoner.
- **Python orchestrator execution times**: In the audit, the time of the runner is the time of an activity less its queries and its rules. It includes the comparison of the graph, once per round of the rules, which tells the runner if the round changed something. In a reasoner pass, the Python preparation and the transfer of the graph are part of the pass, and the transfer differs per engine (a file or HTTP). So the reports give the queries, the rules and the reasoning phase apart from the whole.
- **Load of the graph**: A single rule gives no useful time for SWRLAPI, Openllet and GraphDB, because the load of the graph dominates the pass. So the load of GraphDB is measured without rules and subtracted, and all rules also run in one pass.
- **Same work in both versions**: All selected rules run after every activity, under `sparql` and under `swrl`, in rounds until a round changes nothing. Otherwise the two versions do not do the same work.
- **Machine load**: A play differs from the median of its configuration by up to 25 %. So no other long job runs during a measurement.
- **Noise**: A difference below a factor of 1.5 between two reasoning engines is no finding.

### 1.9 Consistency/comparability checks

- **Same results**: The number and content of resulting triples should be the same across reasoners.
- **Same rules**: Each reasoner runs the same rules. Where a reasoner cannot run a rule, the result names the rule.
- **Same graph**: The graph at the end of a play is the same across databases, and across the two versions of the audit process.
- **Same impact**: The triples that the two versions of the analysis add are compared.
- **Same inputs**: Each kind of data has a manifest with a hash of each file. A tool refuses data that does not match its manifest.
- **Same code**: Every evaluation run records one commit of the repository, with no changed file.

### 1.10 Constants

- **Machine**: One laptop with Windows 11, an Intel Core i7-1165G7 with 8 logical CPUs, and 15.7 GB of memory.
- **Software**: Python 3.12.2, Java 18.0.2.1.
- **Heap of Java**: A heap of at most 8 GB for each Java reasoner, in the pre-check of the reasoners and in Quant1 to Quant3.
- **Ontology**: OntoGSN-Main v1.5.0 with shapes v1.4.0 and OntoGSN-Augmentation v0.8.0 (`4ef8ade`).
- **Process pattern**: The Regulatory Software Controls (RSC) audit template.
- **Ruleset**: 82 rules (63 OntoGSN-Main, 19 Augmentation).
- **Process spec**: The RSC audit process.
- **Database**: Oxigraph (pyoxigraph 0.5.13), as the pre-check of the databases decides.
- **Seed**: 1 in `tools/gen_world.py`
- **Timeout**: 600 seconds for one pass.
- **Passes**: One session per engine and input: 2 passes that do not count, then 5 measured passes. A cell whose first pass takes more than 30 seconds has 1 pass that does not count and 3 measured passes. The first pass alone decides, and each record names the passes of its cell. The result is the median.
- **Machine state**: No other long job runs during a measurement.

### 1.11 Notes

- **Goals**: An evaluation is truthful, robust and efficient, in that order.
- **Engines**: A reasoner or a database runs as it is, with the best that it offers, e.g., a warm session. A slow engine is a finding, and the paper reports it.
- **Pellet**: The differences in other Pellet implementations (i.e., owlready2 with Pellet, Pellet in Protege) are "just" intricacies of versions & maintenance, and they can be reported in Discussion or the website if needed, but it's best to stick to the most recent & maintained implementation (i.e., Openllet).
- **Plays**: Each world needs an audit play before Quant1 and Quant3 can take its AC. A play of `worst` takes hours.
- **Triples during audit**: The rules and queries run on the graph as it grows during the play, so the size at the moment of the operation is the one to report.
- **Differences between reasoners**: Not all rules can be executed by all reasoners, and some need specific options (`rules` vs `full`). This difference will be reported in the paper/website.
- **Differences between SPARQL and SWRL**: The SPARQL rules delete values and test "no other", so they give other triples than the SWRL rules.
- **Early evaluations**: Every measurement before this design is an early evaluation. Their records are outside the repository.

### 1.12 Open points

No point is open.

## 2. State

Each evaluation ran in the final configuration, and no evaluation runs again. One run of `tools/eval_all.py` holds each call: `evaluation/all/20261213T193516Z-run/`, with the state of each call (`state.json`) and one log per call. Section 4 holds the results. Step 11 of section 3 is the work that is left.

| Step | Tool | Results | State |
| --- | --- | --- | --- |
| Data: the worlds | `tools/gen_world.py`, and `worlds` of `tools/eval_databases.py` | `evaluation/databases/worlds/`, not tracked, with the manifest `worlds.json` | Done. The generator makes one domain ontology, and each world is its scope under the criteria of the world. `world/` holds what each world shares: the schemas of the domain ontologies, and the reads of the loader and of the play. From `n5` on, a play takes each of the six paths of the process. A play of `n1` takes all but `fail` (section 2.1) |
| Data: the rule data | `tools/reasoners/witness.py`, and `inputs` of `tools/eval_reasoners.py` | `tools/reasoners/.cache/inputs/`, not tracked | Done |
| Pre-check: reasoners | `tools/reasoners/smoke.py`, and `expect` and `agree` of `tools/eval_reasoners.py` | `evaluation/reasoners/20261213T200011Z-expect/`, `20261213T201808Z-vote/` and `20261213T202013Z-agree/` | Done. `agree` without `--vote` reads the world `n5` at six moments of its play |
| Pre-check: database | `tools/eval_databases.py` | `evaluation/databases/20261213T203544Z-run/` for `n1` to `n10` on each store, and `20261213T222420Z-run/` for `n20` on Oxigraph | Done |
| Qual1 | `proof` of `tools/eval_catalog.py` | `docs/CQ-GSN.md`, `docs/cq-gsn-proof.json` | Done. The proof plays the world `n10`. `docs/cq-gsn-expected.csv` states the answer that each read must give, before the play, and the proof compares. Tomas reviewed the 68 answers against a play of `n10` and agreed with each. A read of the catalog reads the whole graph, so its rows hold the elements of the audit pattern, with placeholders such as `<a>` in their identifiers, beside the copies of the audit. `docs/cq-gsn-addendum.ttl` holds one example for each read that is expected to give no row, and the proof runs these reads again over the graph at the end with the addendum. No world holds the addendum, and no quantitative evaluation reads it |
| Qual2 | `tools/gen_cq_audit.py` | `docs/CQ-AUDIT.md`, `docs/cq-audit-proof.json` | Done. The proof plays the world `n10` |
| Qual3 | `tools/gen_cq_cia.py` | `docs/CQ-CIA.md`, `docs/cq-cia-proof.json` | Done. The proof plays the world `n10`, closes its audit cycle and runs each scenario once. The write-up is missing (section 3.12) |
| Quant1 | `run` of `tools/eval_reasoners.py`, and `run` of `tools/eval_catalog.py` | `evaluation/reasoners/20261213T231632Z-run/` for the rule data, `20261219T185851Z-run/` for the rules of the audit over the worlds, and `20261219T180932Z-catalog/` for the reads and the writes | Done. The two folders of the rules hold each line, HermiT too |
| Quant2 | `tools/eval_audit.py` | `evaluation/audit/20261213T222733Z-run/` for `n1` to `n20`, and `20261214T055735Z-run/` for `worst` | Done. A result folder keeps the graph at the end of the first play of each world, for Quant1 and Quant3 |
| Quant3 | `tools/eval_cia.py` | `evaluation/cia/20261219T194113Z-run/` for the three series, and `20261220T025737Z-run/` for the diagnostic pass | Done. The two trials of the mixed cell are beside the repository: `../cia-probe-20261213T193516Z-n20` and `../cia-probe-20261213T193516Z-worst` |

Each tool describes its measurement: the cells, the passes, the records and the files of a result folder. `tools/reasoners/README.md` and the README of each folder under `evaluation/` hold the same for a reader.

The run has 39 calls in five starts. 36 calls have the status `ok`, and 3 calls of Quant3 have the status `bad`: the two trials of the mixed cell, and the three series. The status `bad` means that the call ended with an exit code other than 0. `eval_cia.py run` ends with the code 1 when a cell ends in an error. Each such cell is a result (section 4.7), and each result folder is complete.

The calls record six commits. Each call that measures records no changed file.

| Commit | Calls |
| --- | --- |
| `fe8cf12` | Steps 1 to 4 |
| `a4c2d81`, the commit of step 4 | Steps 5 and 6, the plays of `n1` to `n20`, and the rule data without HermiT |
| `45cc27d` | The play of `worst` |
| `7bb01e7` | The catalog, the rules of the audit over the worlds without HermiT, and the inputs of Quant3 |
| `a9100f9` | The checks, the trials, the three series and the diagnostic pass of Quant3 |
| `a231bef` | The two calls of HermiT |

### 2.1 The paths of a play

`tools/gen_world.py` writes each world as the scope of one domain ontology under the criteria of the world, and `python tools/gen_world.py --check` tests the worlds. From `n5` on, the play spec of a world takes each of the six paths of the process. The play spec of `n1` takes five.

| Path | Boxes that a play takes | What the domain ontology holds for it |
| --- | --- | --- |
| `happy`, `revision` | All 22 | The evidence files, and the issues with their responses |
| `automation` | 1 of 1 | A script that makes one evidence file of each software product |
| `clarification`, with the escalation | 10 of 10 | The questions with their answers. From `n5` on, two kinds of question are passed on |
| `resolution` | 4 of 4 | The findings with their resolutions |
| `fail` | 2 of 2 from `n5` on, and 0 of 2 in `n1` | Findings that a role refuses to resolve, and evidence files that no person can produce. `n1` has one control and holds neither |

So a play takes each of the 39 boxes from `n5` on, and 37 boxes in `n1`. The table gives the arrows. `docs/FINDINGS.md`, "The data", holds the facts of the process behind the fail ends.

| World | Arrows that a play takes | Arrows that it does not take |
| --- | --- | --- |
| `n10`, `n20` | 56 of 58 | The two arrows from an answered question into a revision |
| `n5` | 55 of 58 | Also the arrow from Implement Resolution into Fail: Cannot Resolve: the compliance officer and the owner refuse its two findings |
| `n1` | 49 of 58 | Also the four arrows into the fail ends. It has no question that is passed on, and no issue that the owner raises |

## 3. The commands

This section holds the commands of the evaluations as eleven steps, in the order of the work.

Tomas starts each command, or one command that starts steps 1 to 10 in their order: `python tools/eval_all.py run` (section 3.14). Run the commands in PowerShell, from the root of the repository. The commands need this repository alone: no step reads or starts a part of the OntoGSN Workbench. Each time is the time of the call in the run of section 2.

### 3.1 The order

| Step | What | Time |
| --- | --- | --- |
| 1 | Set up the machine | Once. The two self-tests take 1.5 minutes |
| 2 | Make the data | 10 minutes |
| 3 | The qualitative evaluations: Qual1, Qual2 and Qual3 | 12 minutes |
| 4 | The commit of the evaluation runs | Seconds |
| 5 | Pre-check: reasoners | 25 minutes |
| 6 | Pre-check: database | 2.0 hours |
| 7 | Quant2: the plays of the worlds | 49 minutes, and 22.4 hours for `worst` |
| 8 | Quant1: the rule data, and the reads and the writes of the catalog | 4.9 hours, and 11 minutes |
| 9 | Quant3: the change impact analysis | 12.2 hours |
| 10 | Quant1, the last calls: HermiT, and the rules of the audit over the worlds | 6.4 hours for HermiT, and 55 minutes for the other lines |
| 11 | The results | Session work |

The qualitative evaluations come before the commit, because each proof writes tracked files. The pre-checks come before the quantitative evaluations, because they filter the reasoners and the database. Quant2 comes before the other two, because Quant1 and Quant3 take the graph at the end of each play. Step 10 comes last, because no other evaluation reads its results.

| Point | Decision |
| --- | --- |
| The release of OntoGSN | The evaluations ran on the vendored copy of the next row. Each cell that did not end shows a limit of an engine (section 4.7), and no fix of OntoGSN. So that version is the cited version, and step 11 names its tag |
| The version | OntoGSN-Main 1.5.0, shapes 1.4.0 and OntoGSN-Augmentation 0.8.0, in `vendor/ontogsn/`: the commit `4ef8ade` of the branch `release/2026.12.0`. OntoGSN-Alignments and OntoGSN-Design are not evaluated in the hub |
| A later change of OntoGSN | If it changes a rule, a query or a shape constraint, the evaluations run again. If it changes only annotations, the hub vendors it and says so |
| A task that changes what an evaluation run reads | Such a task changes a rule, a query, an input or the code of a tool. It ends before the commit of step 4, or it waits until the last evaluation run ended. After step 10, no evaluation runs again |

### 3.2 Step 1: set up the machine

Install the Python packages with `pip install -r requirements.txt`, and a JDK 11 or newer. Then `python tools/selftest_process.py` and `python tools/selftest_runner.py` pass.

| Condition | How to make sure |
| --- | --- |
| The working tree is clean | `git status --porcelain` prints no line |
| No other program loads the machine during a measurement | Close the browser and the editors, VS Code included. Turn off the sleep of the laptop |
| GraphDB 10.5.0 answers at `http://127.0.0.1:7200` | Steps 5, 6, 8 and 10 use it. Each of these steps names the call without it |
| No session edits a file of the repository while an evaluation run goes | An evaluation run records the commit, so a changed file makes its record wrong |

### 3.3 Step 2: make the data

No input is on the disk: the worlds, the rule data and the inputs of Quant3 are made again.

| Call | Command | Time, and what to expect |
| --- | --- | --- |
| The worlds | `python tools/eval_databases.py worlds` | 1.4 minutes. Each line says "written". It writes `evaluation/databases/worlds/worlds.json` |
| The inputs of the reasoners | `python tools/eval_reasoners.py inputs`, then `python tools/eval_reasoners.py inputs --check` | 9 minutes, with the JDK. It makes the rule data, and it plays the world `n5` one time for the six states of the agreement. It writes only ignored files. It logs that no folder of the audit evaluation holds a world yet. Step 10 adds the worlds |

### 3.4 Step 3: the qualitative evaluations

Each proof reads the world `n10`, so it comes after step 2. Each proof writes tracked files, so it comes before step 4.

| Call | Command | Time, and what to expect |
| --- | --- | --- |
| Qual1, the proof of the catalog | `python tools/eval_catalog.py proof`, then `python tools/eval_catalog.py proof --check` | 3.7 minutes. It plays the world `n10` under `sparql`, and writes `docs/cq-gsn-proof.json` and `docs/CQ-GSN.md`: the answer of each of the 68 reads, the 16 writes and the 82 rules. It compares the answer of each read with its expected answer (`docs/cq-gsn-expected.csv`), and it does not start without an expected answer for each read. Then it adds the addendum (`docs/cq-gsn-addendum.ttl`) to a copy of the graph at the end, and each of the 11 reads that are expected to give no row gives rows. `python tools/eval_catalog.py proof --addendum` tests the addendum alone, with no play |
| Qual2, the proof of the competency questions of an audit cycle | `python tools/gen_cq_audit.py --proof`, then `python tools/gen_cq_audit.py --check` | 3.4 minutes. It plays the world `n10` under `sparql`, and writes `docs/cq-audit-proof.json` and `docs/CQ-AUDIT.md` |
| Qual3, the proof of the competency questions of a change impact analysis | `python tools/gen_cq_cia.py --proof`, then `python tools/gen_cq_cia.py --check` | 5.0 minutes. It plays the world `n10` under `sparql`, closes its audit cycle, and runs each scenario once. It writes `docs/cq-cia-proof.json` and `docs/CQ-CIA.md` |

### 3.5 Step 4: the commit of the evaluation runs

| Call | Command | Time, and what to expect |
| --- | --- | --- |
| The commit | `git add -A`, then `git commit`, then `git status --porcelain` | The last command prints no line. Every evaluation run records this commit |

An evaluation run does not count the result folders of the evaluation runs before it as changed files, so no commit is needed between two of them.

### 3.6 Step 5: the pre-check of the reasoners

| Call | Command | Time, and what to expect |
| --- | --- | --- |
| The brief test of the reasoners | `python tools/reasoners/smoke.py --ontogsn --verbose` | 46 seconds, "All checks passed". SWRLAPI and GraphDB take 82 rules, owlready2 73, Openllet 70 and HermiT 54. Without GraphDB: `python tools/reasoners/smoke.py swrlapi openllet owlready hermit --ontogsn --verbose` |
| Each rule alone, one pass | `python tools/eval_reasoners.py expect` | 18 minutes, 410 cells. Without GraphDB: `--lines swrlapi,openllet,hermit,sparql` |
| The vote and the agreement | `python tools/eval_reasoners.py agree --vote --only-together`, then `python tools/eval_reasoners.py agree` | 2 and 5 minutes, with GraphDB |

### 3.7 Step 6: the pre-check of the databases

| Call | Command | Time, and what to expect |
| --- | --- | --- |
| The same graph in each store | `python tools/eval_databases.py check` | 11 minutes. The graphs are the same, apart from the types of 8 literals in Oxigraph. Without GraphDB: `--stores rdflib,oxigraph` |
| The plays on each store | `python tools/eval_databases.py run`, then `python tools/eval_databases.py run --stores oxigraph --worlds n20` | 109 minutes, and 3 minutes, with GraphDB. Without GraphDB: `--stores rdflib,oxigraph`. The second call writes a folder of its own: a second call into one folder loses the record of the first |

The store of the evaluation runs stays as it is: `hub.json` keeps the store `oxigraph`. The store option `oxigraph+stage` exists, and the pre-check plays every store as written, without `stage`.

### 3.8 Step 7: Quant2

Run each call of steps 7 to 10 alone, one after the other.

| Call | Command | Time, and what to expect |
| --- | --- | --- |
| The plays of `n1` to `n20` | `python tools/eval_audit.py run`, then `python tools/eval_audit.py report <folder>` and `python tools/plot_audit.py <folder>` | 49 minutes for 24 plays. No GraphDB. The folder keeps the graph at the end of the first play of each world (`ends/`), and Quant1 and Quant3 take it |
| The play of `worst` | `python tools/eval_audit.py run --worlds worst --repeat 1 --limit 2400` | 22.4 hours for both versions, in a folder of its own: 10.0 hours under `sparql` and 12.4 hours under `swrl`. The default limit of 180 minutes for one play is too short. Before the step, turn off the sleep of the laptop, and hold back the updates of Windows. A play writes a checkpoint every 30 minutes. `python tools/eval_audit.py pause` ends it after its action under way, and the same command with `--out <folder>` goes on from the checkpoint. So the play of `worst` can take several nights. The cell records its segments: each one adds a warm-up of the reasoners and a cold start of its first actions. Each play ends, and the report prints |

### 3.9 Step 8: Quant1, the rule data and the catalog

| Call | Command | Time, and what to expect |
| --- | --- | --- |
| Each rule alone, and all rules in one pass | `python tools/eval_reasoners.py run --mode rules --profiles rules --lines sparql,openllet,swrlapi,graphdb,graphdb-load` | 4.9 hours. Without GraphDB: `--lines sparql,openllet,swrlapi`, and later `python tools/eval_reasoners.py run --resume <folder> --lines graphdb,graphdb-load` |
| The reads and the writes of the catalog | `python tools/eval_catalog.py run` | 11 minutes. It takes the graph at the end of the play of each world from the newest folder of the audit evaluation that holds it. No play. A cell has 2 passes that do not count and 5 that count. Before the play of `worst` ends, it logs that `worst` is missing. Then run `python tools/eval_catalog.py run --worlds worst` after that play, which writes a folder of its own |

### 3.10 Step 9: Quant3

| Call | Command | Time, and what to expect |
| --- | --- | --- |
| The inputs | Close GraphDB Desktop first. `python tools/eval_cia.py inputs`, then `python tools/eval_cia.py check` | 2 minutes. The inputs come after step 7, because `inputs` takes the graph at the end of each play from the newest folder of the audit evaluation that holds it. It plays only a world that no folder holds. `worst` is an input when a folder holds its graph. Without it, the evaluation run takes `n1` to `n20`, and the paper names the limit |
| The trial | `python tools/eval_cia.py check --world n1`, then `python tools/eval_cia.py check --world n5 --changes 1,5`. Then, with GraphDB Desktop closed: `python tools/eval_cia.py run --worlds n20 --scenarios mixed --settings all --repeat 1 --out ../cia-probe-n20`, and the same call with `--worlds worst --out ../cia-probe-worst` | 3 and 7 minutes for the checks, and 4 and 10 minutes for the two other calls. The checks run under both versions, and they have no fault. The two other calls run the mixed cell with 20 changes. Under `swrl`, both cells end in an error, so the line of `swrl` ends at a smaller world, as the table below says. The trial prints the count of the cells. It is the first recorded cell with the draw by seed and with the order of a pass |
| The three series | `python tools/eval_cia.py run`. Then one diagnostic pass under `sparql` with `--counts`, in a folder of its own | 7.3 hours for the three series under both rule settings, with 3 passes, and with no other long job on the machine. 4.5 hours for the diagnostic pass. Every cell under `sparql` ends. Under `swrl` with all rules, the cells over `n20` and over `worst` end in an error, and the call ends with the exit code 1. In the diagnostic pass, no rule of an interface derives before the change |

| Point of Quant3 | Decision |
| --- | --- |
| The heap of 8 GB does not hold for `swrl` over `n20` or over `worst`, or the machine starts to swap | The line of `swrl` ends at the largest world that ends, and the limit goes into the paper. No larger heap |
| The cells | The three series: one change, one change per software product, and the mixed cell over each world. Not the full grid. The example is out of the evaluation run |

### 3.11 Step 10: Quant1, the last calls

No other evaluation reads the results of these calls, so they can run at any later time, for example over a weekend. Step 11 needs their times for the figures and the numbers.

| Call | Command | Time, and what to expect |
| --- | --- | --- |
| HermiT over the rule data | `python tools/eval_reasoners.py run --resume <folder> --lines hermit`, at any later time, for example over a weekend | 5.7 hours, in the result folder of step 8. Between the two calls, no file under `tools/`, `process/`, `vendor/` or `world/` changes, apart from `tools/eval_all.py`, `tools/eval_audit.py`, `tools/gen_cq_audit.py`, `tools/selftest_process.py`, `vendor/ontogsn/README.md` and the Markdown files under `tools/` and `process/`, and the inputs stay: `git diff --stat <commit of step 4> HEAD -- tools process vendor world hub.json ':(exclude)tools/eval_all.py' ':(exclude)tools/eval_audit.py' ':(exclude,glob)tools/**/*.md' ':(exclude,glob)process/**/*.md' ':(exclude)tools/gen_cq_audit.py' ':(exclude)tools/selftest_process.py' ':(exclude)vendor/ontogsn/README.md'` prints no line before the call. After it, `status <folder>` lists no cell of HermiT as left |
| The worlds of Quant1 | `python tools/eval_reasoners.py inputs --only-worlds`, then `python tools/eval_reasoners.py inputs --check` | 38 minutes. It takes the graph at the end of the play of each world from the newest folder of the audit evaluation that holds it. No play. Before the play of `worst` ends, it logs that `worst` is missing, and a second call after that play adds it |
| The rules of the audit over the worlds | `python tools/eval_reasoners.py run --mode warm --lines swrlapi,openllet,graphdb,graphdb-load,sparql --profiles rules --rule-sets A,B --inputs world-n1,world-n5,world-n10,world-n20,world-worst` | The rule set `A` is the 18 rules of the audit, for every line but HermiT. The rule set `B` is the 14 of them that HermiT runs, for every line. Both sets take 17 minutes over the five worlds, with GraphDB. A line that passes the timeout ends at that world. Before the play of `worst` ends, leave `world-worst` out, and run it later in a folder of its own. Without GraphDB: `--lines swrlapi,openllet,sparql`. Step 11 reads these times for three figures |
| HermiT over the worlds | `python tools/eval_reasoners.py run --resume <folder of the row above> --lines hermit`, at any later time | HermiT runs the rule set `B` in the result folder of the other lines, in a call of its own, as over the rule data. It takes 42 minutes, and HermiT passes the timeout over `world-worst`. The condition of the first row holds here too: no file changes between the two calls |

### 3.12 Step 11: the results

| Task | What to do |
| --- | --- |
| The old names | `git grep --untracked --no-exclude-standard -l -E "n-financials/world\|kg/world" -- ":!docs/EVALS.md"` prints no line. The search reads the ignored input folders too. It leaves this document out, because this row holds the two names |
| The worst case in the figures | The figures and the report of Quant2 take `worst` from the folder of its play beside the folder of the other plays. `tools/plot_paper.py` reads one folder of the audit (`RUN_AUDIT`), and so do `tools/plot_audit.py` and `eval_audit.py report`. Then each figure of the audit has a point of `worst`, and says that it has 1 play |
| The figures | Name the result folders in the four constants at the top of `tools/plot_paper.py`: `RUN_RULES` (step 8), `RUN_SIZES` (step 10), `RUN_AUDIT` (step 7) and `RUN_CIA` (step 9). Make sure that `CIA_WORLD` names the largest world in which both versions end. Then run `python tools/plot_paper.py`. It leaves out a figure whose constant names no folder, and it says so. Each graph of a figure with panels is also a figure of its own. Run `python tools/plot_databases.py <folder of the first call of step 6> <folder of the second call>`, and copy the two charts to `docs/evaluation/databases/` of OntoGSN |
| The figures of Quant3 | Put the figures into the paper repository. Each number of the text is in the result folder. The table below holds the notes for the text |
| The commit of the results | The result folders are committed (`c9af6f5`). Commit the plots |
| The cited version | Name the tag of the release of OntoGSN in `vendor/ontogsn/README.md`. Compare each vendored file with the tag by hash. `EXPECT` of `tools/tables_paper.py` says 22 change reads, so the tables of the paper change at this step. The sentence of `../ontogsn_jws_paper/contents/discussion.tex` on what SWRL can state changes to 61, 4 and 17 of 82 rules. `python tools/tables_paper.py` writes the versions into two captions of the supplement of the paper |
| The worlds in the paper | In `contents/eval.tex` and `contents/eval_supplement.tex` of `../ontogsn_jws_paper`, the caption of `fig:time-by-size` names a dashed line for the example, the text gives the time of the example audit, and the scale axis says "the example audit and the four synthetic audits". The supplement gives the triples of the example audit at the start of an analysis. The worlds become `n1` to `n20` and `worst`, and the text names the three thematic areas. Tomas decides the words |
| The page of the pipeline | The artifact "OntoGSN evaluation pipeline", outside the repository, marks the parts that wait for a run and the open points of the terminology. Publish it again with the results, and when an open point closes |

| Note for the text | Detail |
| --- | --- |
| `sparql` against the SWRL lines over a played world | The difference has two causes: the rules of the group `issue_goal`, and the DELETE of `RL-GSN-solution_propagation_false` |
| The two versions over `worst` | Count the differences by report entry, and not by control |
| The report rules | Name their cost growth as a limit of scale |
| The time of an analysis and the number of changes | A reader expects that the time grows with the number of changes. The paper says that every rule runs over the whole graph in each round. It shows the impact against the changes |
| The two sizes of Quant3 | The input of Quant3 is larger than the world of Quant2, because it holds the part of the domain ontology that a change enters. The plot takes the triples, and not n. The table names both numbers |

The write-up of Qual3 puts the qualitative part of the change impact analysis into section 4, and draws one figure. It comes after step 9, which gives the numbers of the rules that carry a change. Each number of the text is in a recorded file. The text of the paper is for Tomas, and the write-up delivers the tables and the figure for it. `evaluation/cia/README.md` holds the scenarios with their competency questions and their reads.

| Part of the write-up | Content |
| --- | --- |
| Setting | One closed audit cycle. The domain ontologies are attached. The sentence of Tomas: "For convenience, we improve the domain ontology before proceeding with CIA" |
| Interfaces | An artefact is the one interface from a domain to the AC: under a solution, a context or an instantiation data reference. `gsnaug:assures` leads from the AC to the domain |
| One block per scenario | The competency question, the change, the path through the AC, the rules that fire by name, and the answer by kind of item |
| The chain | Each `a_` scenario ends in a product goal that is not valid. `b_impact` reads that state and reaches the organization |
| The two versions | Where `swrl` adds the same triples, and where a node from a SWRL rule lacks `schema:identifier` and `rdf:predicate` |
| The rules that carry a change | Which of the 82 rules derive a triple, and how many of them are among the 18 rules of the audit. The diagnostic pass of step 9 gives the numbers |
| What OntoGSN does, and what the analysis adds | 82 rules of OntoGSN-Main and of the Augmentation carry the change. 15 rules `RL-CM-` connect the domain |
| Figure | The path of one scenario from the item of the domain to the product goal and to the organization. Working name `cia-example.pdf` in `../ontogsn_jws_paper/figures` |

### 3.13 What a faster form must keep

A speed-up serves the goals of section 1.11: truthful, robust and efficient, in that order. A speed-up is of use only before the submission.

| Part | What must not change | What can change |
| --- | --- | --- |
| The reasoners and the databases | The engine itself. A slow engine is a finding, and the paper reports it | How a tool uses the engine: the best that the engine offers, for example a warm session |
| The operational queries of the process | What a query provides | How the query gets there: a faster form with the same result |
| The rules of OntoGSN-Main and OntoGSN-Augmentation | What a rule does | How the runner runs the rules, and how the audit process is built around them |
| The rules of the change impact analysis | The goal of the analysis | The rules themselves: they are custom |
| The actions of the audit cycle | What an action does, unless a change is absolutely necessary | A faster form of an action, and a better form of the cycle that keeps the spirit of the audit |

### 3.14 One command for steps 1 to 10

`python tools/eval_all.py run --stop-graphdb` starts each call of steps 1 to 10, one after the other, so that the run needs nobody at the machine. The tool starts the commands of sections 3.2 to 3.11 as they are written, and it measures nothing itself. `python tools/eval_all.py plan` prints each call with its command, and starts nothing. Step 11 stays session work.

The calls of the run of section 2 took 40.8 hours by `state.json`, which keeps the last start of a call. The play of `worst` under `sparql` took 10.0 hours more, in an earlier start of its call. So a run takes two days or more in one piece. After one night, the run is in the play of `worst`.

A run can take many nights in place of one piece. `--to`, `--only` and `--skip` leave calls for a later start, and the same command without them goes on with what is left. Each start goes on in the folder of the run, and each call of HermiT goes on in the result folder of the other lines.

| Night | Command | What runs, and the time |
| --- | --- | --- |
| 1 | `python tools/eval_all.py run --skip 7d --to 8a` | Steps 1 to 6, the plays of `n1` to `n20`, and the rule data without HermiT: 8.6 hours, with GraphDB |
| 2 | `python tools/eval_all.py run --to 7d` | The play of `worst`: 22.4 hours. No GraphDB. To stop before the end, run `python tools/eval_audit.py pause` in a second terminal. The same command goes on in a later night |
| 3 | `python tools/eval_all.py run --to 9 --stop-graphdb` | The catalog and the rules of the audit over the worlds, with GraphDB. Then Quant3, with GraphDB closed: 13.3 hours |
| Any later night | `python tools/eval_all.py run` | The two calls of HermiT: 5.7 hours over the rule data, and 42 minutes over the worlds. No GraphDB |

`python tools/eval_all.py run --only hermit` runs the two calls of HermiT at any time after night 3, also before Quant3 ends in a later start. The second call needs the result folder of the rules of the audit over the worlds.

| Before the start | How |
| --- | --- |
| The working tree is clean | `git status --porcelain` prints no line. The tool refuses a start with a changed file |
| GraphDB answers | Start GraphDB Desktop. The tool refuses a start without it, unless `--no-graphdb` is there |
| No other program loads the machine | Close the browser and the editors, VS Code included. The tool names an open one, and it does not close it |
| The machine stays on | Connect the power, leave the lid open, and hold back the updates of Windows. The tool keeps Windows from sleep while it runs |

| Point | What the tool does |
| --- | --- |
| The order | Steps 1 to 8, then the calls of step 10 without HermiT, then step 9, then the two calls of HermiT. Steps 5, 6, 8 and 10 use GraphDB, and step 9 runs with GraphDB Desktop closed. Step 9 and step 10 do not read a result of each other. So GraphDB answers until the rules of the audit ran over the worlds, and closes one time |
| HermiT | HermiT over the rule data and HermiT over the worlds are the last two calls. No other call reads their results, and they need no GraphDB. Each one resumes the result folder of the other lines. Before a call of HermiT, the tool makes sure that no file under `tools/`, `process/`, `vendor/` or `world/` and not `hub.json` differs from the commit of step 4, apart from `tools/eval_all.py`, `tools/eval_audit.py`, `tools/gen_cq_audit.py`, `tools/selftest_process.py`, `vendor/ontogsn/README.md` and the Markdown files under `tools/` and `process/`. No call of HermiT plays an audit or loads one of the next two tools, and a document changes no measurement |
| GraphDB before step 9 | With `--stop-graphdb`, the tool ends GraphDB Desktop by force, because the program does not close on a request. GraphDB then does not close its repositories itself. No call writes to GraphDB at that time. Without the option, the run stops before step 9 while GraphDB answers |
| The commit of step 4 | The tool commits what steps 2 and 3 wrote, on the current branch. It pushes nothing |
| The manifest of the inputs of Quant3 | `eval_cia.py inputs` writes `evaluation/cia/inputs.json`, which Git tracks. The tool commits that file alone, so that the evaluation runs of step 9 record no changed file. The commit of step 9 differs from the commit of step 4 by that file |
| The result folders | The tool names each result folder with `--out`, so that the report, the plot and the resume of HermiT get the right folder. `state.json` of the run holds the names |
| The play of `worst` | It runs after the plays of `n1` to `n20`. So the catalog, the worlds of Quant1 and Quant3 take `worst` in their first call, and no second call is needed. A call takes `worst` only when its input is there. `--no-worst` leaves the play out |
| A call of steps 1 to 4 fails | The run stops. Read the log, repair the cause, and give the same command again |
| A call of steps 5 to 10 fails | The run goes on with the next call. A call that reads the result folder of a failed call is skipped when that folder is not there. `--redo` with the id of the call starts it again |
| A break, or a restart of the machine | The same command goes on with the call that did not end. An evaluation run of the audit, of the reasoners or of the change impact analysis goes on in its result folder, with the cells that it lacks. A play of the audit that did not end goes on from its last checkpoint, and a play without a checkpoint starts again |
| A pause of a play of the audit | `python tools/eval_audit.py pause` ends the play after its action under way, with a checkpoint. The call exits with the code 75 and stays `started`, and the run stops. The same command goes on with it |
| The call that the tool leaves out | `eval_cia.py check --world n1`, which is the same call as `eval_cia.py check` |

A run has a folder, `evaluation/all/<UTC time>-run/`, with `state.json` and one log per call. `python tools/eval_all.py status` prints the state of the newest run: for each call its status, its time and its result folder.

| Option of `run` | What it does |
| --- | --- |
| `--stop-graphdb` | End GraphDB Desktop by force before step 9 |
| `--graphdb-pid <file>` | Before step 9, end the GraphDB server whose process ID the file holds. `replicate.py` of the replication bundle gives the option for a server that it started |
| `--no-graphdb` | Take the form without GraphDB of each call. The lines of GraphDB are then missing |
| `--no-worst` | Leave the play of `worst` out |
| `--only`, `--from`, `--to` | Take only some calls. A name is the id of a call (`7a`), the number of a step (`7`), or `hermit` for the two calls of HermiT |
| `--skip` | Leave some calls out of this start. They stay for a later start |
| `--redo` | Start a call again that ended |
| `--new` | Start a new run, although one did not end |

## 4. Results

Each number comes from a result folder of section 2. `report <folder>` of the tool of an evaluation prints its full tables. A time is the median of the measured passes or plays.

### 4.1 Pre-check: reasoners

| Reasoner | Rules that it takes in one set, of 82 | Rules that it runs alone | Rule triples over six states of `n5` |
| --- | --- | --- | --- |
| SWRLAPI 2.1.4 with Drools | 82 | 82 | The reference: 374 |
| GraphDB 10.5.0 | 82 | 82 | The same |
| owlready2 0.47 with Pellet 2.3.1 | 73 | No line of `expect` | The same |
| Openllet 2.6.5 | 70 | 73 | The same |
| HermiT 1.4.5.519 | 54 | 62 | The same, for its 14 rules of the audit: 284 |

- **Each rule alone**: Over one match, each line derives each expected triple of each rule that it runs. The line `sparql` runs 82 rules.
- **The vote**: Over one match of each rule, the SWRLAPI and GraphDB derive the same 562 triples from the 82 rules. Three voters agree on the 195 triples of the 70 rules of Openllet, and on the 174 triples of the 54 rules of HermiT. No triple is undecided.
- **The SPARQL forms**: They derive 259 of the 562 triples, and 13 other triples. The forms of 27 rules differ by design (`docs/FINDINGS.md`, "The SPARQL form and the SWRL form of a rule").
- **Outcome**: Quant1 has the lines `swrlapi`, `openllet`, `hermit`, `graphdb` and `sparql`. owlready2 has no warm pass, so it is no line. A play under `swrl` uses Openllet for each rule that it runs, and the SWRLAPI for the rest.

### 4.2 Pre-check: database

The time of one play under `sparql`, in seconds.

| World | rdflib 7.6.0 | Oxigraph 0.5.13 | GraphDB 10.5.0 |
| --- | --- | --- | --- |
| `n1` | 240.2 | 4.2 | 386.1 |
| `n5` | 609.3 | 10.3 | 802.2 |
| `n10` | 2,301.4 | 44.4 | 2,030.8 |
| `n20` | Not played | 188.2 | Not played |

- **Same graph**: Each store ends each play with the same graph. The graph of Oxigraph differs only in the types of literals.
- **Outcome**: Oxigraph is 52 to 59 times faster than rdflib, and 46 to 92 times faster than GraphDB. It is the database of Quant1 to Quant3.

### 4.3 Qualitative evaluations

Each proof plays the world `n10` under `sparql`: 1,073 actions.

| Evaluation | Record | Result |
| --- | --- | --- |
| Qual1 | `docs/CQ-GSN.md` | 68 of 68 reads give their expected answer: 57 give rows, and 11 give no row. Each of the 11 gives rows over the addendum. Each of the 16 writes ends with the status `ok`. The 82 rules derive each of their 126 expected triples |
| Qual2 | `docs/CQ-AUDIT.md` | The proof records 78 reads: the runner asks 45 on the arrows of the play, and the proof asks 33 over 37 states of the play. 73 reads give rows, and 5 give no row |
| Qual3 | `docs/CQ-CIA.md` | Each of the 7 scenarios reaches each expected item, with no extra and no missing item: 7 to 25 items for one change, and 141 items for the mixed scenario |

| Read of Qual2 without a row | Reason |
| --- | --- |
| `RQ-AUG-artefacts_to_change` | The audit raises each resolve issue against a control goal. No resolve issue defeats a solution, so the read finds no artefact to change |
| `RQ-AUG-requirement_revised`, `RQ-AUG-system_revised` | The RSC audit revises control goals and evidence. It states no revision of a requirement or of a system |
| `RQ-RSC-mechanisms_generation`, `RQ-RSC-mechanisms_retrieval` | Each read suggests a mechanism of the domain for a field of a box. The load read of a world gives each mechanism the purpose "check", so no mechanism has the purpose "generation" or "retrieval". The play goes on without the suggestion |

Qual1 states the first three answers before the play (`docs/cq-gsn-expected.csv`), and each of the three reads gives rows over its addendum.

### 4.4 Quant1: GSN operations

**Each rule alone, over the rule data.** The sum of the passes of the single rules that finished, in milliseconds.

| Line | 1 match | 10 matches | 100 matches | 1000 matches |
| --- | --- | --- | --- | --- |
| `sparql`, 82 rules | 66.3 | 150 | 1,172 | 30,987 |
| `openllet`, 73 rules | 1,134 | 1,813 | 5,512 | 97,325 |
| `hermit`, 62 rules | 1,447 | 3,135 | 179,089 | 2,889,911 |
| `graphdb`, 82 rules | 29,427 | 29,737 | 34,460 | 60,641 |
| `swrlapi`, 82 rules | 105,752 | 106,561 | 133,044 | 393,558 |

- **Expected triples**: At 1, 10 and 100 matches, each line derives each expected triple of each rule that it runs. At 1000 matches, `sparql`, `openllet` and `graphdb` do the same.
- **1000 matches**: The SWRLAPI fills its heap in 10 rules, and HermiT passes the timeout in 10 rules (section 4.7).
- **Load of the graph**: A pass of the SWRLAPI over one rule with one match takes about 1.3 seconds, and a pass of GraphDB about 0.36 seconds. The reasoning phase is 1,173 of the 105,752 milliseconds of the SWRLAPI.

**All rules in one pass, over the rule data.** A line runs the rules that it takes in one set. The time is in milliseconds.

| Line | 1 match, 411 triples | 10 matches, 4,110 | 100 matches, 41,100 | 1000 matches, 411,000 |
| --- | --- | --- | --- | --- |
| `sparql` | 90.2 | 436 | 13,742 | Timeout |
| `graphdb` | 492 | 1,921 | 17,332 | 721,831 |
| `openllet` | 122 | 3,175 | Error | Skipped |
| `swrlapi` | 4,036 | Error | Skipped | Skipped |
| `hermit` | 50,764 | Timeout | Skipped | Skipped |

A line that does not finish a size is skipped at each larger size. Each pass that finished derives each expected triple.

**The 14 rules of the audit that each line runs (rule set `B`), over the worlds.** A warm pass, in milliseconds.

| Line | `n1`, 1,795 triples | `n5`, 3,461 | `n10`, 7,751 | `n20`, 14,985 | `worst`, 104,260 |
| --- | --- | --- | --- | --- | --- |
| `sparql` | 46.2 | 82.6 | 181 | 409 | 3,654 |
| `openllet` | 134 | 196 | 376 | 630 | 4,099 |
| `graphdb` | 579 | 520 | 657 | 1,038 | 4,702 |
| `graphdb-load`, no rule | 443 | 458 | 574 | 757 | 2,933 |
| `swrlapi` | 1,471 | 1,545 | 1,744 | 1,826 | 8,496 |
| `hermit` | 2,119 | 8,311 | 63,980 | 384,944 | Timeout |

**The 18 rules of the audit (rule set `A`), over the worlds.** A warm pass, in milliseconds. HermiT does not run this set.

| Line | `n1` | `n5` | `n10` | `n20` | `worst` |
| --- | --- | --- | --- | --- | --- |
| `sparql` | 48.8 | 87.3 | 193 | 396 | 6,148 |
| `openllet` | 132 | 184 | 378 | 704 | 4,099 |
| `graphdb` | 547 | 515 | 681 | 944 | 4,979 |
| `swrlapi` | 1,577 | 1,605 | 1,790 | 2,029 | 8,541 |

- **Same results**: The SWRLAPI, Openllet and GraphDB derive the same rule triples in each world, under both rule sets. HermiT derives the same triples in `n1` to `n20`.
- **`sparql` against the SWRL lines**: The rule triples differ in each world, by design: 37 to 2,159 triples under the set `A`, where the reference has 73 to 2,553.
- **Warm-up**: The warm-up of a session takes 5.0 seconds for the SWRLAPI, 1.5 for Openllet, 1.4 for HermiT, 0.9 for GraphDB and 0.5 for `sparql`.
- **Noise**: Over `worst`, the times of Openllet, of GraphDB and of `sparql` lie within a factor of 1.5.

**The reads and the writes of the catalog.** The sum of the medians over the graph at the end of a play, in milliseconds.

| World | 68 reads | 16 writes |
| --- | --- | --- |
| `n1` | 41.6 | 10.4 |
| `n5` | 85.5 | 15.9 |
| `n10` | 220.6 | 23.6 |
| `n20` | 630.7 | 45.1 |
| `worst` | 30,792.9 | 235.6 |

Three reads take 29.6 of the 30.8 seconds over `worst`: `RQ-GSN-stale_evidence` (25.1 seconds), `RQ-GSN-elements_unreachable_from_top_goal` (3.5) and `RQ-GSN-goal_support_tree` (1.0).

### 4.5 Quant2: software audits

The time of the whole play. `n1` to `n20` have 3 plays for each version, and `worst` has 1.

| World | Actions | Triples at the end | `sparql` | `swrl` |
| --- | --- | --- | --- | --- |
| `n1` | 198 | 1,834 | 6.9 s | 20.3 s |
| `n5` | 452 | 3,552 | 10.8 s | 40.0 s |
| `n10` | 1,073 | 7,967 | 45.5 s | 142.9 s |
| `n20` | 2,146 | 15,416 | 190.7 s | 506.3 s |
| `worst` | 18,471 | 106,452 | 10.0 h | 12.4 h |

- **Each play ended**: 26 of 26.
- **The versions**: `swrl` takes 2.7 to 3.7 times as long as `sparql` up to `n20`, and 1.2 times as long over `worst`.
- **The parts of a play**: Under `sparql`, the queries take 45 to 54 % of the play, and the rules 17 to 33 %. Under `swrl`, the rules take 55 to 64 % up to `n20`, and 36 % over `worst`.
- **Same graph**: The graph at the end under `swrl` differs from the graph under `sparql` in 8, 18, 48, 96 and 175 lines. `docs/FINDINGS.md`, "The SWRL version of a play", names the differences.
- **Spread**: The plays of a cell lie within 6 % of their median. One cell is the exception: `n1` under `sparql`, from 5.2 to 7.1 seconds.
- **Checkpoints**: The play of `worst` under `swrl` wrote 24 checkpoints in 125.7 seconds, which are in no action.

### 4.6 Quant3: change impact analysis

The series "one change": the time of the analysis with all rules, as the median over 6 scenarios.

| World, with its triples at the start | `sparql` | `swrl` | Share of the audit play under `sparql` |
| --- | --- | --- | --- |
| `n1`, 2,505 | 0.15 s | 2.6 s | 2.2 % |
| `n5`, 5,899 | 0.27 s | 5.6 s | 2.5 % |
| `n10`, 12,733 | 0.80 s | 17.7 s | 1.8 % |
| `n20`, 24,915 | 2.3 s | Error | 1.2 % |
| `worst`, 183,657 | 47.6 s | Error | 0.1 % |

- **The cells**: Each cell under `sparql` ends. Under `swrl` with all rules, each cell over `n20` and over `worst` ends in an error: 26 of 59 cells (section 4.7). Under `swrl` with the rules of the analysis alone, each cell ends.
- **The number of changes**: The time follows the size of the graph. Over `n20`, the analysis of 1 change takes 2.3 seconds, and the analysis of 20 changes 2.4 seconds.
- **The rule settings**: With the rules of the analysis alone, the analysis under `sparql` takes 12 milliseconds over `n1` and 1.3 seconds over `worst`. Its impact is not complete: 50 of its 59 cells miss expected items, under each version.
- **Expected items**: With all rules, each cell that ended has no extra and no missing item, under both versions.
- **Same impact**: With all rules, `swrl` adds the same triples as `sparql` in 26 of the 33 cells that ended. In 7 cells the impact differs in 2 to 16 triples.
- **The impact**: One change reaches 1.3 to 9.2 % of the elements of the case, and one change per software product 9.2 to 27.3 %.
- **The rules that carry a change**: In the diagnostic pass, 20 rules add or remove a triple: 11 of the 15 rules of the analysis, and 9 rules of OntoGSN. 2 of the 9 are among the 18 rules of the audit.

### 4.7 The cells that did not end

Each cell of this table is a result. No cell ended in an error of a tool.

| Evaluation | Cells | Outcome |
| --- | --- | --- |
| Quant1, a rule alone with 1000 matches, `swrlapi` | 10 rules: `module_support_propagation`, `module_context_propagation`, `cross_module_away_support`, `cross_module_away_context`, `contract_activation`, `substitution_invalidation`, `challenge_chain_invalidation`, `away_goal_invalidation`, `goal_confidence_relation`, `solution_confidence_relation` | `java.lang.OutOfMemoryError: Java heap space`, with the heap of 8 GB |
| Quant1, a rule alone with 1000 matches, `hermit` | 10 rules: `issue_goal_statement` of the Augmentation, `cross_module_support`, `cross_module_away_support`, `cross_module_away_context`, `module_context_propagation`, `module_support_propagation`, `duplicate_identifier_invalidation`, `duplicate_acp_identifier_invalidation`, `substitution_invalidation`, `contract_activation` | Timeout of 600 seconds |
| Quant1, all rules in one pass | `swrlapi` at 10 matches. `openllet` at 100 matches. `hermit` at 10 matches. `sparql` at 1000 matches | `OutOfMemoryError`. `java.lang.StackOverflowError` in `ATermUtils.makeList`. Timeout. Timeout |
| Quant1, the rules of the audit over the worlds | `hermit` over `worst` | Timeout of 600 seconds |
| Quant3, `swrl` with all rules | 13 cells over `n20`, and the trial over `n20` | The SWRLAPI: `java.lang.OutOfMemoryError: Java heap space` |
| Quant3, `swrl` with all rules | 13 cells over `worst`, and the trial over `worst` | Openllet: `java.lang.StackOverflowError` in `ATermUtils.makeList` |

The heap stays at 8 GB (section 3.10). So the line of `swrl` in Quant3 ends at `n10` with all rules.

### 4.8 The checks of section 1.9

| Check | Result |
| --- | --- |
| Same results | The SWRL engines derive the same triples in the pre-check and over each world. The line `sparql` differs by design |
| Same rules | Section 4.1 names the rules that each reasoner runs |
| Same graph | The same across the three databases, apart from the types of literals in Oxigraph. The two versions of the audit differ in 8 to 175 lines |
| Same impact | The same in 26 of 33 cells. 7 cells differ in 2 to 16 triples |
| Same inputs | `inputs --check` of `tools/eval_reasoners.py` passed before the rule data and before the worlds |
| Same code | The calls record six commits (section 2). Each call that measures records no changed file |
