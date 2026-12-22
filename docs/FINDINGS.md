# Findings

This file holds what the early evaluations showed for the design of `docs/EVALS.md`. An early
evaluation is a measurement, a trial or a check from before the final configuration. The early
evaluations ran on earlier versions of OntoGSN and of the tools, and their records are outside the
repository.

A finding stays in this file only while it explains a part of the method: a parameter, a
workaround, a guard or a limit. A number in this file gives the reason for such a part. It is no
result of an evaluation. `docs/EVALS.md`, "Results", holds the results.

## The parameters and their reasons

| Parameter of `docs/EVALS.md` | Value | Reason |
| --- | --- | --- |
| The database | Oxigraph | It was the fastest store at every size, and its lead grew with the size (section "The stores") |
| The reasoners of a play under `swrl` | Openllet for each rule that it runs, and the SWRLAPI with Drools for the rest | Openllet was the fastest SWRL engine for one rule and over a played world. Of the SWRL engines, only the SWRLAPI runs the rules that make a node (section "The reasoners") |
| The heap of a Java reasoner | A limit of 8 GB in the pre-check of the reasoners and in Quant1 to Quant3 | One value for each measurement. The heap grows up to the limit, because a play under `swrl` has two Java sessions and a cell of Quant3 has three, on a machine with 15.7 GB. With the default heap of Java, the SWRLAPI filled the heap over `n20` with the domain data. A larger heap gives no other finding on this machine: with 8 GB, 2 of the 12 rules with a DifferentIndividualsAtom finished 1000 matches in the SWRLAPI, and one such rule needs 26 GB or more |
| The timeout of a pass | 600 seconds | The slowest pass of HermiT that finished took 335 seconds. A shorter timeout can change an outcome |
| The passes of a cell | 2 that do not count, then 5 measured | A warm session is much faster than a cold one: 2.6 against 10.3 seconds for the SWRLAPI over about 3,800 triples |
| The passes of a slow cell | 1 that does not count, then 3 measured, when the first pass takes more than 30 seconds | By an estimate, fewer passes in the slow cells save about 2.9 of the 12.8 hours of the rule measurement |
| The plays of a configuration | 3, and 1 for `worst` | Three plays of one configuration lay within 5 % of their median on a quiet machine. One play of `worst` takes hours |
| The limit of noise | A factor of 1.5 between two engines | A play on a busy machine took up to 21 % more time than the median of its row |
| The rule data | 1, 10, 100 and 1000 matches of each rule | A played world makes only the 18 rules of the audit fire (section "The data") |
| The rule loop | All selected rules after every activity, in rounds until a round changes nothing | With a test that leaves rules out, the two versions did not do the same work (section "The rule loop") |
| The input of Quant3 | The AC at the end of an audit cycle, with the cycle closed | Without the close, the doubt of a settled issue stays, and a change on that branch adds nothing (section "The change impact analysis") |
| The rules of Quant3 | All 82 rules, and the rules of the analysis | Most rules that carry a change are not among the 18 rules of the audit |

## The reasoners

### The rules that each reasoner runs

The pre-check gives each reasoner all 82 rules in one set.

| Reasoner | Rules that it runs, of 82 | What it does not run |
| --- | --- | --- |
| SWRLAPI 2.1.4 with Drools 7.74 | 82 | Nothing |
| GraphDB 10.5.0 | 82 | Nothing. It runs a translation of each rule to its own rule format |
| owlready2 0.47 with Pellet 2.3.1 | 73 | The 9 rules that make a node |
| Openllet 2.6.5 | 70 | The 9 rules that make a node, and 3 cycle rules beside their partners |
| HermiT 1.4.5.519 | 54 | The 9 rules that make a node, and 19 rules that set or test a data property with a constant |
| SPARQL, in the store | 82 | Nothing. It runs the SPARQL form of each rule, and it is the baseline |

- The 9 rules that make a node use the built-in `swrlx:makeOWLThing`. Only the SWRLAPI has it. GraphDB makes a blank node in its translation.
- The 18 rules of the audit are all among the rules of Openllet. HermiT runs 14 of them.
- A reasoner that runs a rule does not always derive the right result. So the pre-check also runs each rule alone against its expected triples, and lets the reasoners vote on each derived triple.
- The profile `rules` gives a reasoner the declarations and the rules, and no other axiom. Then each reasoner answers the same question. The profile `full` gives it the whole ontology. The profile changed little for the time.

### Openllet

- Openllet was the fastest SWRL engine for one rule alone, and it finished each of its rules at every number of matches.
- Openllet 2.6.5 applies an atom with one variable twice, `p(?x, ?x)`, to every pair, when another rule of the set reads `p` with two variables. The cause is in its rule network: `AlphaEdgeNode.matches` accepts every atom of the property with two variables, and does not test that the two variables differ. The fault depends on the order of the two atoms.
- So Openllet refuses the 3 cycle rules `RL-GSN-support_cycle_invalidation`, `RL-GSN-module_context_cycle_invalidation` and `RL-GSN-challenge_cycle_invalidation` beside their partners `..._cycle_relationship_invalidation` (`refuses` of `tools/reasoners/openllet.py`). Each rule alone is right.
- A changed rule does not help. With `sameAs(?E, ?F)` in the place of the variable twice, Openllet and Drools miss a real cycle.
- Openllet fails with all its rules in one pass over about 39,900 triples: a `java.lang.StackOverflowError` in `ATermUtils.makeList`.

### HermiT

- HermiT 1.4.5.519 loses rule results when one rule sets a data property with a constant, for example `gsn:true true`, and another rule tests the same value. Its rule normalizer gives the value one internal class for all rules, and it states only the direction of the first use. If a rule body comes first, a rule head does not entail the value. If a rule head comes first, a rule body does not match a stated value.
- HermiT takes the rules from a hash set, and the hash of a rule includes its annotations. So a change of an annotation can change which results HermiT loses.
- `tools/reasoners/hermit.py` gives HermiT each body atom `p(?x, c)` as `p(?x, ?v), {c}(?v)`, which means the same (`body_constants`). With the rewrite, HermiT derived every value of the agreement and of the pass with all rules in a study. The rewrite showed no clear cost in time.
- HermiT skips 28 of the 82 rules: the 9 rules that make a node, 11 rules whose body and head hold the same data property with the same constant, and 8 more beside rules that test a derived data property with other constants (`refuses` of `tools/reasoners/hermit.py`).
- HermiT is slow on large inputs. Over 1000 matches of one rule, several of its rules pass the timeout, and its time grows by more than 100 times for 10 times the data with all rules in one pass. These cells stay in Quant1, because a slow engine is a finding.
- HermiT names itself `HermiT 1.4.1.513`, because its `getReasonerVersion` returns that version. The jar is 1.4.5.519, and `environment.json` of a result folder names 1.4.5.519.

### The SWRLAPI with Drools

- The SWRLAPI holds the statement that all individuals differ as one fact per pair of individuals: 1.6 to 6 KB of heap for each pair. The 12 rules with a DifferentIndividualsAtom need the statement. One such rule over 1000 matches fills a heap of 4 GB.
- The SWRLAPI takes no comparison of names in the place of these facts: its built-in `swrlb:notEqual` refuses an individual.
- `swrlb:notEqual` also refuses a string without a datatype, which the SWRLAPI reads as `rdf:PlainLiteral`. A rule of the analysis passes both values through `swrlb:stringConcat` first, which gives an `xsd:string`.
- Each pass creates a new rule engine, because one engine for many passes gave wrong results. So a pass has a floor of about 1 to 2 seconds.
- Drools gives a node that a rule makes a random name in each pass. So each pass makes every node again. The runner gives such a node the name that the SPARQL twin of the rule gives it (`Maker`, `made_name` and `name_nodes` of `tools/ac/rules.py`). With the stable name, the passes of the two reasoners end, and a node has one name under both versions.
- A graph can hold a relationship node for a link already. A SWRL rule cannot test that, so the runner takes the node of the graph for the new node (`Maker.known`).

### GraphDB

- A head variable without a binding in the body becomes a blank node in the rule format of GraphDB. The new node was a match of the confidence rules again, so GraphDB derived without an end. The guard `schema:identifier(?R1, ?ID)` in the body of these rules stops the loop, and OntoGSN holds it.
- With the guard, a confidence moves one step only, and a stated relationship without a `schema:identifier` does not match.
- The timeout of GraphDB applies to each HTTP call, and not to a whole pass.
- Each write to the repository of GraphDB takes about 0.2 to 0.5 seconds, also for one triple. This varies by more than a rule costs over a small input. So the reasoning phase of GraphDB is its pass less the pass of the line `graphdb-load`, which loads the same input without rules.

### owlready2 with Pellet

- Its Pellet 2.3.1 is an old version of what Openllet maintains.
- owlready2 starts Pellet again in each pass, so it has no warm pass.
- So owlready2 is a candidate of the pre-check, and no line of Quant1.

### The timeout

- The `java` of the PATH can be a launcher that starts the JVM as a child process. A timeout that stops the launcher alone lets the JVM work on beside the next cells. So the bridge stops the process and its children (`Bridge._kill` of `tools/reasoners/javabridge.py`).

## The SPARQL form and the SWRL form of a rule

- SWRL has no negation, no maximum and no delete. A SPARQL form can test "no other value", read "the newest", and take an old value away.
- So the two forms of a rule do not always give the same triples. `FORMS_DIFFER` of `tools/eval_reasoners.py` holds the 27 rules whose forms differ by design, and the vote counts a difference over one of them as no error. The table "What SWRL can state of each rule" of `process/README.md` has a row for each of the 82 rules.
- The SPARQL forms of the 9 rules that make a node read a `schema:identifier` on the elements, because they make the name of the node from it. The SWRL forms need none. The rule data holds these triples, so both forms fire on the same data (`TWIN_READS`).
- A node that a SWRL rule makes has no `schema:identifier` and no `rdf:predicate`, because the SWRL forms do not state them. A SWRL rule can build a text from data values with `swrlb:stringConcat`, and it cannot read the name of an individual.
- Under the profile `rules`, the SWRL forms of the closure rules give the direct links only. They rely on the transitive properties of the ontology, and the profile gives a reasoner no such axiom.
- Over the rule data, no DELETE removes a triple, so the vote shows no difference from a DELETE. Over a played world, one DELETE acts: `RL-GSN-solution_propagation_false` replaces the `gsn:true true` that `RL-AUG-revise_issue_challenges_goal` or `RL-AUG-revise_issue_challenges_solution` set on an issue goal. A SWRL reasoner keeps both values, and `RL-GSN-challenge_doubt` then puts the target of the issue in doubt.
- So over a played world, the difference between the line `sparql` and a SWRL reasoner in Quant1 has two causes: the nodes of the group `issue_goal`, and this DELETE.
- A played graph already holds what the rules derived. So an input of the reasoners is stripped of the rule results first, with the reference reasoner (`tools/eval_reasoners.py`, "The inputs").

## The SWRL version of a play

A reasoner alone does not play an audit cycle to a right end. A log that was recorded under
SPARQL did not replay under SWRL, and a play under SWRL ended with goals that were true and false.
The version `swrl` runs no rule in its SPARQL form, because that defeats the purpose of the
comparison. Code of the runner complements the reasoners.

| Part of the runner | What it does | What SWRL lacks |
| --- | --- | --- |
| The inferred layer (`Layer` of `tools/ac/rules.py`) | After an activity, the reasoners derive from the asserted triples alone. An inferred triple that no longer follows leaves the graph | A rule only adds |
| The guard (`rules.guarded` of `process/rsc-audit.json`, 8 rules) | A guarded rule runs after the other rules, in a session of its own. A value of it enters only where the element has no value of that property | "No other value" |
| The pointer `gsnaug:currentReport` | The write of a validation report sets one link from the artefact to the report. The rules of the groups `truth_from_report` and `validity_from_report` read the link | "The newest" |

- A write can state a triple that a rule inferred before. So under `swrl`, the runner reads what a write states before the write, and counts those triples as asserted. The report shows that read apart.
- The reasoners get only the asserted triples that a rule names, about a quarter of the graph (`Reasoners.named`). A triple that no rule names cannot take part in a match under the profile `rules`. Before this, the transfer of the graph was 85 % of a pass.
- In a play, the bridge of Openllet and of HermiT keeps the data from one pass to the next (`keep_data` of `tools/reasoners/_owlapi.py`). A pass sends the lines that are new and the lines that left: about 30 lines in place of about 630, in plays of `n1` and `n5`. The reasoner gets the same axioms, and `tools/reasoners/smoke.py --session` compares them. The rule time under `swrl` is 20 to 30 % shorter in `n1` and `n5`. Without kept data, the parse, the add and the removal of the data are about 40 % of a pass of Openllet over the graph at the end of `n1`, and about 3 % of a pass of the SWRLAPI.
- A bridge that keeps the data only between the passes of one box saves no time: a box has about one pass per session. So the bridge keeps the data from one box to the next, and a pass also sends the lines that left.
- The axiom of a line depends on the declarations of its terms, and for some statements of OWL and RDFS on other lines and on their order. So a line comes back when a declaration of one of its terms changes, and data with such a statement goes to the bridge whole, for example that two individuals differ. No graph of a world holds such a statement.
- The measurements of Quant1 leave `keep_data` off. Each of their passes holds the transfer of its whole input.
- A session of a reasoner belongs to the audit run. A play pays the warm-up once.
- Openllet takes every rule that it runs, and the SWRLAPI takes the rest (`REASONERS` and `assign` of `tools/ac/rules.py`). A reasoner runs again only when the other added a triple after its last pass.

Three differences between the two versions stay, and the paper reports them.

| Difference | `sparql` | `swrl` |
| --- | --- | --- |
| A defeated goal whose solutions are all true | No value, or a false value that stays after its last false solution turned true. The SPARQL form of `RL-GSN-solution_propagation_true` skips a defeated goal | True. The SWRL form cannot state that the goal is not defeated, and the goal has no other value for the guard to test |
| The report entry of such a control | "not compliant" | "compliant" |
| The doubt on an element after the issue goal that challenges it turned false | `gsn:inDoubt true` stays, because no selected rule takes it back | The doubt is gone, because the layer derives again |

## The stores

- Oxigraph was the fastest store at every size, and its lead over rdflib grew from 10 times in `n1` to 15 times in `n10`. `hub.json` names it as the database.
- The time of GraphDB is the number of its updates times the cost of a commit. The pre-check sends each write as its own transaction, as the design asks: an update goes to the store when a person has something to enter.
- rdflib sorts the triple patterns of a group by their number of unbound terms. So it evaluates every pattern `?x a <Class>` first and forms their cross product. The runner registers its own join order while it runs a query (`tools/ac/sparql_order.py`). The order changes how long a query takes, and never what it answers.
- The store `rdflib` needs rdflib 7.3.0 or newer. An older rdflib writes while it still evaluates the WHERE clause, and gives another graph.
- Oxigraph reads `$1_` in the replacement text of a REPLACE as a group with the name `1_`. So the store writes the group as `${1}`.
- Oxigraph 0.5.13 parses a REPLACE with three arguments inside another REPLACE in exponential time. So each generated REPLACE has a fourth argument, the empty flags.
- Oxigraph keeps every integer type as `xsd:integer`. So its graph at the end differs from that of rdflib and GraphDB in the types of 8 literals, the `gsn:minCardinality` values of the template.
- Oxigraph takes no value from outside the text for an update, so the store writes the values into the text.
- A query of the process must be standard SPARQL. rdflib accepts a variable before the BIND that sets it, and the other stores do not.
- On Oxigraph, two activities can run in one second. So an action gets its time to the microsecond. Otherwise two reports of one mechanism get the same time, and no rule finds the newer one.
- The clock of the actions is fixed, so two plays of one world write the same times into the graph.

## The rule loop

- All selected rules run after every activity, under both versions. Under `sparql`, a round runs every rule once, and the rounds repeat until one changes nothing. Under `swrl`, the reasoners get all rules in a pass, and a pass runs them until nothing changes.
- Before this loop, a SPARQL rule ran only when a write named a term that the rule reads, and a reasoner ran all SWRL rules. So the two versions did not do the same work, and their times did not compare.
- The test that left rules out hid nothing: the plays ended with the same graphs with and without it. It saved less than the noise under `sparql`.
- A measured play compares the graph once per round, outside the clock of the engine. So the last round of a box derives nothing. Before this, the store compared the graph after each write and after each rule, and the comparisons took most of the time outside the engines.
- A measured play does not say what each rule derived. The option `--counts` compares after each rule and says it. That form is a diagnosis: its times are no measurement.
- One difference stays. A reasoner removes nothing. So after an activity, `swrl` derives again from the asserted triples, and `sparql` changes the graph in place.

## The data

- A played world makes only the 18 rules of the audit fire. So each of the 82 rules has data of its own (`tools/reasoners/witness.py`). A witness is one match of the body of the SWRL form of a rule: each variable gets a name of its own, and each atom becomes one triple.
- The witnesses of a rule share no individual. So the rule data holds no near miss of a rule, and its scale is the number of matches of one rule, and not the size of a world.
- The expected triples of a rule are the heads of the rule for its witnesses. They are the least that an engine must derive.
- The cache of the inputs does not notice a change of the process. So the inputs are made again before the evaluations run.
- The 18 rules of the audit are a complete selection for the worlds `n1` and `n5`. A play with all 82 rules gives each read and each write of the process the same input and the same answer: 1,028 of them in `n1` and 2,177 in `n5`. The 82 rules add 762 and 1,545 inferred triples to the graph at the end, and the rules take 4 to 5.5 times as long.
- The turns of a play follow the evidence files, the issues, the questions and the findings. A finding makes each evidence file of its control go through the checks again.
- The verdict of Check Control Compliance holds for every control issue of the control. With the verdict "not compliant", a claim issue that Revise Controls answered stands again. The report then requests its resolution together with the finding.
- Fail: Missing Evidence ends its control: no evidence file of the control goes on, and the control gets no compliance check. So a world with one control cannot take this box and reach the end box.
- Fail: Cannot Resolve leaves its issue in the list of the requested resolutions. The report offers the resolution of that issue again.
- So `n1` holds no control that fails. From `n5` on, a world holds findings that a role refuses to resolve, and one or two evidence files that no person can produce. A play of such a world takes both fail ends.
- A role refuses a finding at one of three boxes: the compliance officer and the owner decline it, and the developer finds it infeasible. `n5` has two refusals, so its play does not take the arrow from Implement Resolution into Fail: Cannot Resolve.
- The world `worst` has the size of the largest recorded RSC audit: its software products, its controls, its evidence files and its issues. The real audit did not record its developers, its requirements or its mechanisms. So these counts follow the rule of every world (`tools/gen_world.py`).

- The estimate of `worst` is 96,000 to 99,500 triples of the AC at the end of the audit cycle, and about 9,800 of the domain. One play takes an estimated 3 hours under `sparql` and 6 to 8 hours under `swrl`. The estimate does not count the 36 questions and the 12 findings of `worst`, which add about 10 % to the turns. It rests on worlds with one evidence file for each evidence type: no world with more was played.
- A play has no resume. A play of `worst` that stops starts again from its first turn.
- The time of a play grows with its number of actions. A claim issue delivers all evidence of its control again. This is the load that the pre-check of the databases measures.

## The change impact analysis

- An issue of the audit puts its target in doubt. When the issue gets its outcome, no rule takes the doubt back. With that doubt in the input, a change on the same branch adds nothing. So the input of a cell is clean: the close of the cycle removes the doubt of each settled issue (`WQ-CM-close_cycle`), the rules run, and a read shows that nothing is open (`RQ-CM-cycle_end`).
- A resolution leaves `gsn:valid false` on the claim of its control under `sparql`: the SPARQL form of a rule writes the value, and no rule takes it back. Under `swrl` the claim does not have it. The close of the cycle removes each `gsn:valid false` with the doubt, and the rules derive again what still holds.
- A control that failed stays defeated after its audit cycle. A rule of the Augmentation (`RL-AUG-resolve_issue_defeats_goal`) defeats a claim while a resolve issue is raised against it, whatever the outcome of the issue. The process moves an issue that was resolved to an archive copy of the claim, and it leaves an issue that a role declined. An issue that the developer finds infeasible is on the archive copy too, but it still challenges the current claim, and a rule of OntoGSN-Main (`RL-GSN-challenge_doubt`) puts that claim in doubt. So the close of the cycle settles a failed issue: the issue names the claim with `dom:settledAgainst`, and the claim loses its defeat. The read of the next cycle lists the claim.
- A control that failed for missing evidence has no evidence file under its claim. So a world can have fewer targets of a changed excerpt and of a new pull request than software products: `n5` has 4 of each, and `n10` has 10 and 8. A cell of the series changes each target that is there.
- A term of a domain ontology is a class that a mechanism reads. An audit states the terms of the mechanisms of an instantiation only. So an attach write states that the mechanism that retrieved, generated or checked an evidence artefact reads the class of each item that the artefact was derived from. Each world has two such terms, whatever its size: `nf:File` and `ado:ADOBranch`.
- A rule cannot read `dcterms:modified` of a term under `swrl`: OntoGSN-Main declares it as an annotation property, and a SWRL rule reads no annotation. So the change of a term states the time as a data value too (`dom:revisedAt`).
- No rule of OntoGSN takes a doubt from a solution to its claim. `RL-GSN-support_doubt_propagation` lifts a doubt from a support relationship only, and an audit makes that node only for a support that an issue names: 5 of the 33 supports of a solution in `n5`. So the impact of a revised term stays on the solutions, and the question reads the claims by structure.
- The expected items of a change come from the structure of the argument and of the domain data, and from no rule (`RQ-CM-expected_items`). In the test cells, the answer of each of the six scenarios and of the mixed scenario has no extra and no missing item under `sparql` over the example and over `n5`, and under `swrl` over the example. Under the rule setting `analysis`, the elements above a reached element are missing.
- An item that the analysis makes is in no expected set: the artefact and the solution of counterevidence get their names from a rule.
- A change counts only against what the audit read. A pull request counts only after the audited period of the cycle. A control, a policy or an excerpt counts only when it differs from what its artefact read. Otherwise a finding that the audit settled is a new defeater in the baseline.
- An artefact is the one interface from a domain to the AC. No rule derives a class of a domain ontology: a rule reads the domain as the organization has it.
- A cell first runs its rules over the whole graph (the baseline), then enters the changes, then runs the rules again (the analysis). The impact is what the analysis adds and removes.
- The read of the next cycle returns rows before any change: the elements of the template that no audit instantiates, the rows of each settled issue, and the claim of each control that failed. The tool subtracts them.
- The time of an analysis follows the size of the graph, and not the number of changes. A rule takes the whole graph, and not only the changed triples.
- A cell runs all 82 rules, because nobody knows before the analysis where a change lands. Most rules that derived a triple in an analysis are not among the 18 rules of the audit.
- The rule setting with the rules of the analysis alone shows the cost of the 82 rules. Its impact is not complete, so the report compares its times, and not its impact.
- The 8 guarded rules of the audit run behind the same guard in the analysis. Without the guard, a settled issue is true again under `swrl`, and the input is not clean.
- A cell draws the targets of its changes by seed, and each pass has its own draw. Both versions get the same targets in a pass. With the first targets in the order of their names, the cell with 1 change was not the same kind of item in each world.
- The GSN standard states the scope of a context (1:2.2.11 and 1:2.2.16). So OntoGSN-Main derives it for each context, as `gsn:inScopeOf`. The standard states no rule that lifts invalidity through one support, so those rules are rules of the Augmentation, in the group `validity_propagation`.
- The domain data of a world is generated: per software product, a code project with a repository, policies and pull requests, operations under licences, and business processes. It is no data of an organization.

## Limits

- The reasoner times of Quant1 are not times inside an audit. A pass of Quant1 takes the whole graph, and a pass of a play takes only the triples that a rule names.
- The SPARQL forms hold the graph in the process of the store. A reasoner gets it through a file or HTTP, and that transfer is in its time.
- GraphDB runs on the same laptop as the measurement.
- No evaluation measures GraphDB with several writes in one transaction.
- The world `worst` has 1 play of each version, so it has no median and no spread.
- One write of the process grows fast with the size of the world: `WQ-RSC-report_entry.rq` runs once in a play, and its time grows with about the square of the size.
- The revision write of the process finds no archived copy of a statement, so it binds no `?revised_statement`.
- The graph at the end of an audit is not a final argument of GSN. A final argument holds no uninstantiated element and no undeveloped element. The audit pattern stays in the graph beside its copies, so the graph holds uninstantiated elements: 21 at the start and 23 at the end of a play of `n10`, and at most 74 during the play. One goal stays undeveloped at the end, because the world loses one evidence file.
- Placeholders stay in identifiers and in IRIs. An element of the audit pattern has an identifier such as `<a>.<cy>.G1.1.<s>.<ct>`, and a copy that is made before all values are known keeps the other placeholders (`process/README.md`). A read of the catalog reads the whole graph, so its rows hold these elements beside the copies of the audit.
- `RQ-RSC-retrieved_evidence.rq` names no evidence item: it returns the item at hand while any artefact of the case waits for a solution. No play meets the case, because Retrieve Evidence runs for the same item in the same action: 0 of 118 reads in `n1`, `n5` and `n10`. The case needs two evidence items with one file, and no world has them. A stricter read must test that the solution of the item does not hold the artefact.
- The test of an evidence item is no key. Two items with one evidence identifier and two tests are one item for the runner, and the second test gets no artefact. No world holds such a pair, because `tools/gen_world.py` writes one new file for each procedure. A fix makes the test an optional key, and it changes 11 reads.
- The runner does not refuse a row that lacks a key which the process can make: a clarification, an evidence item, an issue or a response. The spec does not say which box makes which key. A box that only uses such a key then makes a new identifier, and the play can end early with the status `ok`. No play makes such an identifier: 0 of 19, 42 and 97 new identifiers in `n1`, `n5` and `n10`. Each read that leads into such a box returns the key.

## Improvements that the hub did not make

No evaluation needs a row of this table. The rows are material for a later tool.

| Part | What the hub does | The improvement |
| --- | --- | --- |
| The rules of a round | Every rule of a scenario runs in each round, over the whole graph. So the time follows the size of the graph, and not the number of changes. Only a few of the rules derive a triple in an analysis | A form of each rule that starts from the changed triples. It needs another form of each rule file, so the task list of OntoGSN holds the idea |
| The statement that all individuals differ | The SWRLAPI holds one fact per pair of individuals for it, and it fills the default heap of Java in `n20` with the domain data. Only a rule that tests that two individuals differ needs the statement (`Reasoning.open`, `unique_names` and `HEAP` of `tools/ac/rules.py`) | A tool that makes the statement only when a selected rule needs it. Nobody listed which rules of an analysis need the test |
| The queries of the process | `tools/gen_process_queries.py` writes the 183 queries of `process/`, and it is almost as long as its output | The `.rq` files as the source, and a lint that writes nothing. The lint makes sure that each query that makes a copy carries the right data references of its keys and the right id expression, from `tools/ac/idrule.py`. The queries do not change |
| The store option `+split` | `tools/eval_databases.py` can name it (`rdflib+split`, `oxigraph+split`, `graphdb+split`). No run of the hub uses it | A copy of `tools/ac/stores.py` without `Store._split` |
| The reads of a world | The copied reads name the namespaces of `world/kg/`, the audit `nf:RSCAudit` and the year 2025, and they know two tests (DnI, ToE). So a synthetic world uses these names and has two procedures per control | Inputs of the reads for these names (`world/process/load/*.rq`, `play/*.rq`), so that a world can differ |
| The kinds of world | `tools/gen_world.py` can write more than one evidence file per procedure (`--files`), more controls than products, and two claim issues on one control. No play took such a world. A world larger than `worst` needs larger sizes of the domain ontology (`WORLDS`) | One small play of each kind, before a tool relies on it |

## Defects of the engines

The table collects the defects for reports to the maintainers. The reports follow after the
submission of the paper. The task list of OntoGSN (`development/TODO.md`, "Reports to other
projects") holds the task of the reports.

| Engine | Defect | What the tools do |
| --- | --- | --- |
| HermiT 1.4.5.519 | It loses rule results when one rule sets a data property with a constant and another rule tests the same value | `body_constants` of `tools/reasoners/hermit.py` rewrites each such body atom |
| HermiT 1.4.5.519 | `getReasonerVersion` returns 1.4.1.513 | `environment.json` names the version of the jar |
| Openllet 2.6.5 | It applies an atom `p(?x, ?x)` to every pair, beside a rule that reads `p` with two variables | `refuses` of `tools/reasoners/openllet.py` gives these rules to the SWRLAPI |
| Openllet 2.6.5 | A `java.lang.StackOverflowError` in `ATermUtils.makeList` with all its rules over about 39,900 triples | Nothing. The cell is a result |
| SWRLAPI 2.1.4 | One fact per pair of individuals for the statement that all individuals differ | A heap limit. A cell that fills it is a result |
| SWRLAPI 2.1.4 | `swrlb:notEqual` refuses an individual, and it refuses an `rdf:PlainLiteral` | A rule passes both values through `swrlb:stringConcat` |
| SWRLAPI 2.1.4 | One rule engine for many passes gives wrong results | Each pass creates a new rule engine |
| SWRLAPI 2.1.4 with Drools | A node of `swrlx:makeOWLThing` gets a random name in each pass | The runner gives the node the name of the SPARQL twin |
| Oxigraph 0.5.13 | `$1_` in the replacement of a REPLACE is read as a group name | The store writes `${1}` |
| Oxigraph 0.5.13 | A REPLACE with three arguments inside another REPLACE parses in exponential time | Each generated REPLACE has a fourth argument |
| rdflib 7.6.0 | The join order forms the cross product of the typed patterns | The join order of `tools/ac/sparql_order.py` |
