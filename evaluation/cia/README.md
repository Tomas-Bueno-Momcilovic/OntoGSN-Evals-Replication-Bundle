# The change impact analysis

This folder holds Quant3: the change impact analysis (CIA) over the graph
at the end of an audit. One audit cycle is complete, and then something
changes in the organization. The question is what the change means for the
next cycle. The evaluation shows this: when you attach an ontology of your
domain to the assurance case, and define the rules from the domain to the
case and back, you can see the change move through both. The tool is
`tools/eval_cia.py`. The design is data: `process/impact/cia/cia.json`.

## The domain ontologies

The domain is that of an organization, and not of the audit. Both
ontologies are in `world/kg/`. No rule
derives a class or a property of a domain ontology that the organization
does not have: a rule reads the domain as it is.

| Ontology | Prefix | What it holds | What the analysis adds |
| --- | --- | --- | --- |
| Azure DevOps | `ado:` | An export of the REST API: projects, repositories, branches, branch policies, pull requests, votes, identities (`kg/ado/ado.ttl`) | `process/impact/cia/ado-extension.ttl`: two facts about the scope of a policy that the export does not write, `ado:scopedToProject` and `ado:overrides` |
| The organization | `nf:` | Software products, controls, procedures, files, excerpts of files, people (`kg/nf/nf.ttl`) | `process/impact/cia/nf-business.ttl`: the version of a control (`nf:hasVersion`), the operation of a product in a country under a license (`nf:Operation`, `nf:suspended`, `nf:underReview`), and the business that depends on a product (`nf:BusinessProcess`, `nf:dependsOn`, `nf:atRisk`) |
| The audit | `dom:` | The entries of an audit run: controls, products, evidence files, stores, people (`process/domain/domain.ttl`). An entry names the item of the organization that it was entered from (`dom:source`) | `process/impact/cia/audit-reading.ttl`: the period that an audit cycle audits (`dom:auditedFrom`, `dom:auditedUntil`), and what an artefact read from its source (`dom:sourceRevision`, `dom:sourceChecksum`) |

An audit cycle has two periods. It runs from `prov:startedAtTime` to
`prov:endedAtTime`, and it audits the period from `dom:auditedFrom` to
`dom:auditedUntil`. The analysis looks at the time after the audited period
of one cycle and before the next cycle. The two properties and the two
readings of an artefact are candidates for the Augmentation.

## The interface between the case and the domain

The goal structure does not name an item of a domain ontology. From the
domain to the case, the one interface is an artefact of the case
(`gsn:Artefact`) that was derived from an item of the domain
(`prov:wasDerivedFrom`). There are four places for such an artefact. A
fifth chain goes on from the artefact to the mechanism that the audit used
on it, and to the term of a domain ontology that the mechanism reads. So
five scenarios go from the domain to the case.

| Kind | The chain |
| --- | --- |
| Instantiation | claim and evidence <-- `gsn:InstantiationDataReference` --> artefact --> `nf:Control` |
| Evidence | goal --> solution --> artefact <-- `gsnaug:ArtefactPart` --> `nf:Excerpt` |
| Defeater | goal <-- solution --> artefact --> `ado:ADOPullRequest` |
| Context | goal --> context --> artefact --> `ado:ADOPolicy` of the project |
| Term | solution --> artefact --> `gsnaug:Mechanism` --> a class of `nf:` or of `ado:` |

A rule tells a change from the state that the audit read in one of two
ways. The artefact holds the revision or the checksum of its source at the
time of the audit, and the source has another one now. Or the item of the
domain has a date after the audited period of the cycle.

A rule of the first four kinds is the check of a mechanism. An attach write
gives each artefact or part that a rule reads a `gsnaug:Mechanism`
(`gsnaug:checkableWith`), which names the rule files and the term of the
domain that they read (`gsnaug:readsTerm`). The link `prov:wasDerivedFrom`
stays: it tells the rule which item of the domain to compare with.

A rule of the kind Term reads the mechanisms of the audit itself. An audit
gives each evidence artefact a mechanism of its retrieval and a mechanism
of its check, and it states no term for them. So an attach write states
that such a mechanism reads the class of each item that its artefact was
derived from: `nf:File`, or `ado:ADOBranch`.

From the case to the domain, a rule goes from the goal of a product over
`gsnaug:assures` to the entry of its system, and over `dom:source` to the
product of the organization.

## The categories

| Category | Where it starts | The impact |
| --- | --- | --- |
| `domain_to_case` | A change in Azure DevOps, in the organization or in a domain ontology | On the assurance case |
| `case_to_domain` | A state of the assurance case, whatever its cause | On the organization |

Every scenario of the first category but `a_term` ends in the state that
the scenario of the second category starts from: a goal of a product that
is not valid. So none of the six scenarios runs both parts. `a_term` ends
in solutions in doubt.

## The rules

A scenario runs the rules of its groups, and all 82 rules of OntoGSN and
of the Augmentation, under the rule setting `all`. Each rule has a SPARQL
form and a SWRL form. `tools/gen_impact_rules.py` writes the 15 rules
`RL-CM-` of `process/impact/cia/`.

| Group | Rules | What they do |
| --- | --- | --- |
| `instantiation` | 2 | From the organization to the case. A control has a newer version than the one that its artefact read. Each claim of the control, and each piece of its evidence, has to be instantiated again. The elements of an issue of the last cycle stay as they are |
| `evidence` | 1 | From the organization to the case. The text of an excerpt of a document is not the text that the part of the evidence artefact read. The rule is the check of the part: it writes a failing `sh:ValidationReport`. `RL-AUG-failing_part_report_invalidates_solution` of the Augmentation then makes each solution that refers to the artefact not valid |
| `defeater` | 2 | From Azure DevOps to the case. A pull request that was completed after the audited period, and that its creator approved, is counterevidence. It gets an artefact that was derived from it, in the store that is the repository. A valid solution that refers to the artefact challenges each claim whose evidence was derived from the branch of the pull request. As in the group `instantiation`, a claim is a goal that a requirement asks for (`gsnaug:requiredBy`), so the elements of an issue of the last cycle stay as they are. `RL-GSN-challenge_defeat` of OntoGSN defeats the claim. The artefact and the solution are new nodes of the case, with an identifier and a statement from the number and the title of the pull request |
| `context` | 1 | From Azure DevOps to the case. A context is not valid when the policy of the project that its artefact was derived from has a newer revision than the artefact read |
| `term` | 3 | From a domain ontology to the case. A term has a definition from after the audited period (`dom:revisedAt`), and a mechanism reads the term. Each solution that refers to an artefact that the mechanism retrieved, generated or checked is in doubt. The group has one rule for each of the three uses, because SWRL states no choice between properties |
| `impact` | 6 | From the case to the organization, whatever the cause. When the goal that assures a product is not valid, or false, each operation of the product is suspended, and each process that depends on the product is at risk. The license of a suspended operation is under review. A process that depends on a process at risk is at risk |
| OntoGSN and the Augmentation | 82 | A failing report makes a solution not valid, a valid solution that challenges an element defeats it, a defeated element is not valid, and the relationship nodes are made. Five of the rules carry a result through the case, and the next table names them |

No rule `RL-CM-` takes a step in the case alone. These steps are rules of
OntoGSN-Main and of the Augmentation, and every scenario runs them under
the rule setting `all`.

| Rule | Where it is | What it does |
| --- | --- | --- |
| `RL-GSN-context_scope` | OntoGSN-Main | The holder of a context is in the scope of the context (`gsn:inScopeOf`) |
| `RL-GSN-context_scope_inheritance` | OntoGSN-Main | Each element that supports an element in the scope of a context is in that scope too. So each element under the holder is in the scope |
| `RL-AUG-uninstantiated_invalid` | The Augmentation, group `validity_propagation` | An instantiated element that has to be instantiated again is not valid |
| `RL-AUG-invalid_support` | The Augmentation, group `validity_propagation` | An element with a support that is not valid is not valid |
| `RL-AUG-invalid_context` | The Augmentation, group `validity_propagation` | An element in the scope of a context that is not valid is not valid |

The two rules of OntoGSN-Main state the scope of each context, also of a
valid one. So the baseline of a cell holds these links before a change, and
the impact of a change holds none. No rule `RL-CM-` states
`gsn:inContextOf`.

### The rule settings

A cell runs under one of two rule settings (`settings` of the spec). The
difference between their times is the cost of the rules of OntoGSN and of
the Augmentation.

| Setting | Rules | What it shows |
| --- | --- | --- |
| `all` | The rules of the groups of the scenario, and the 82 rules of OntoGSN and of the Augmentation | The full analysis |
| `analysis` | The rules of the groups of the scenario alone | The cost of the rules that connect the domain. Under `swrl` also whether `n20` ends without the 82 rules |

The setting `analysis` runs no rule of OntoGSN, also none of the five rules
of the table above. So its impact is not complete: in `a_evidence`,
`a_defeater` and `a_context` a rule of OntoGSN or of the Augmentation
carries the change. The report compares its times, and not its impact. Each
record names its setting (`setting`).

## The scenarios

The scenarios cover the six kinds of impact: on an instantiation, on the
evidence of a solution, by a defeater, on a context, by a term of a domain
ontology, and from the case on the domain.

| Scenario | The change | Group, and the rules of OntoGSN that carry the result | What follows |
| --- | --- | --- | --- |
| `a_instantiation` | The control CHG-01 gets version 2, which asks for one more piece of evidence in the test of effectiveness on each product: an auditor requested a sample of the change records for the next cycle | `instantiation`. Then `RL-AUG-uninstantiated_invalid` and `RL-AUG-invalid_support` | The 2 claims of CHG-01, on Ledgerline and on Quillmark, and their 5 pieces of evidence have to be instantiated again, and so they are not valid. Invalidity rises to the top goal. The two new evidence files are to collect |
| `a_evidence` | The text of one excerpt of the software development policy changes. Nobody knows yet whether the change matters | `evidence`. Then `RL-AUG-failing_part_report_invalidates_solution` and `RL-AUG-invalid_support` | The check of the changed part writes a failing report. The 3 solutions that refer to the policy are not valid: for CHG-01 on Ledgerline and on Quillmark, and for CHG-02 on Ledgerline. Invalidity rises to the top goal |
| `a_defeater` | A pull request into the main branch of `ledgerline` after the audited period, approved by its creator | `defeater`. Then `RL-GSN-challenge_defeat`, `RL-GSN-defeated_invalidation` and `RL-AUG-invalid_support` | The pull request is counterevidence, with an artefact and a solution. The solution challenges the claim of CHG-01 on Ledgerline, whose test of effectiveness is the table of the pull requests and votes of the branch, and OntoGSN defeats the claim. The claim, the strategy and the goal of Ledgerline, the cycle goal and the top goal are not valid |
| `a_context` | A policy of the project, which overrides the reviewer policy of each main branch, gets a new revision | `context`. Then `RL-AUG-invalid_context` over the scope that `RL-GSN-context_scope` and `RL-GSN-context_scope_inheritance` stated in the baseline, and `RL-AUG-invalid_support` | The context of the goal of Ledgerline is not valid, and with it every element under that goal, until a person checked them |
| `a_term` | The class `nf:File` of the organization ontology gets a new definition after the audited period. The data does not change. Nobody knows yet whether the files that the mechanisms read are still files under the new definition | `term`. No rule of OntoGSN derives a triple: a doubt rises from a relationship only, and not from a solution | The 31 solutions whose evidence a mechanism retrieved or checked from a file are in doubt. The next cycle reviews the definition, adapts the 46 mechanisms that read the term, and settles the doubt of each solution |
| `b_impact` | In the case: the goal of Ledgerline is not valid. The change names no cause | `impact`, and `RL-AUG-invalid_support` | The operation of Ledgerline is suspended in each country, and each license is under review. The nightly posting and the month-end close are at risk, and after them the financial statements and the regulatory reporting. Invalidity rises to the top goal |

Each scenario names its question (`question` of the spec). The question is
a read of `process/impact/cia/`. It answers the competency question of the
scenario over the graph after the analysis. Over a clean input it gives no
row before the change. The read `RQ-CM-next_cycle` stays the question over
all scenarios.

| Scenario | The competency question | The read |
| --- | --- | --- |
| `a_instantiation` | A control has a new version. Which claims and which evidence of the control must the next cycle instantiate again? | `RQ-CM-impact_control_version` |
| `a_evidence` | The text of a document changed after the audit read it. Which solutions rest on a part that the audit did not read in this form? | `RQ-CM-impact_changed_excerpt` |
| `a_defeater` | A pull request after the audited period was approved by its creator. Which claim does it challenge, and which goals does it defeat? | `RQ-CM-impact_counterevidence` |
| `a_context` | A policy that the argument states as its context has a new revision. Which elements hold only under the old revision? | `RQ-CM-impact_context_revision` |
| `a_term` | A term of a domain ontology has a new definition. Which mechanisms read the term, which solutions are in doubt, and which claims rest on them? | `RQ-CM-impact_revised_term` |
| `b_impact` | The goal of a software product is not valid. Which operations, licenses and business processes depend on the product? | `RQ-CM-impact_on_organization` |

A read takes the conclusions of the analysis, and not the steps of a rule.
In `a_defeater`, the claim is defeated, and the goals are the claim and
each goal above it that is not valid. In `a_context`, the elements are
those in the scope of the context that are not valid. In `a_term`, the
solutions are in doubt, and the claims are those that a requirement asks
for and that rest on such a solution (`gsn:supportedBy`). The read is
`RQ-AUG-term_impact` of the Augmentation with the doubt: it takes only a
term with a definition from after the audited period, and only a solution
in doubt.

### The expected items

Each cell has an expected set (`expected` of the spec): the elements of the
argument and the entries of the domain ontologies that its changes must
reach. The read `RQ-CM-expected_items` gives the set. It runs after the
change and before the analysis, so the set does not come from a pass of the
rules. It finds each changed target by what the change wrote, and it
follows the structure from there.

| Change | What the read follows from the target |
| --- | --- |
| `control` | The control, the new evidence files of its procedures, and each claim and each piece of evidence with a data reference to an artefact of the control |
| `excerpt` | The excerpt, and each solution that refers to the artefact of a part of the excerpt |
| `pull_request` | The pull request, and each claim with a solution whose artefact was derived from the branch |
| `project_policy` | The policy, the context whose artefact was derived from it, and each element under the holder of that context |
| `term` | The term, each mechanism that reads it, and each solution whose artefact such a mechanism retrieved, generated or checked |
| `goal` | The goal |

From an element that is not valid after the analysis, the read goes on to
each element above it (`gsn:supportedBy`). From a goal that assures a
software product, it goes on to the operations, the licenses and the
processes of the product. These rows count only in a scenario that runs the
group `impact`: `b_impact` and the mixed scenario.

The answer of a cell is the set of items that the change adds to the read
`RQ-CM-next_cycle`. An extra item is in the answer and not in the expected
set. A missing item is in the expected set and not in the answer. An item
that the analysis made, such as the solution of counterevidence, is in no
expected set, and the record counts it apart. `check` reports a fault when
the answer under `sparql` has an extra or a missing item. Under the rule
setting `analysis`, items are missing, because no rule of OntoGSN carries
the result through the argument.

### The mixed scenario

The mixed scenario (`mixed` of the spec) is the closest to a year of
changes, and then one analysis. Its cell enters n changes at once and runs
the analysis once, with the rules of the groups of all six scenarios. The
six scenarios are its breakdown.

| Point | What holds |
| --- | --- |
| The targets | n targets, drawn by seed from the targets of the six changes together. So the kinds of change differ from pass to pass. The record holds the number of each kind (`by_change`) |
| n | The size of the world, as for the series "one change per product" |
| The question | None of its own. `RQ-CM-next_cycle` answers for it, so `check` takes it only by its ID (`--scenarios mixed`) and tests the rest |

## The dataset

The worlds of a measured evaluation run are worlds of Quant2, the audit
evaluation (`tools/eval_audit.py`): `n1`, `n5`, `n10` and `n20`, and the world `worst`
when its input is there. `inputs` makes the input of `worst` when a result
folder of the audit evaluation holds its graph, or when a call names it.
`check` takes the world `n1` when its call names no world.

The input of a cell is the graph of a complete audit of a world, with its
domain, at the end of the audit cycle and before the next one. `inputs`
takes the graph at the end of the play of each world under `sparql` from
the newest result folder of the audit evaluation that holds it (`ends/` of
the folder). So Quant3 starts from the graph that Quant2 measured. When no
folder holds the graph of a world, `inputs` plays the world once to its
end. A play of `worst` takes hours. Then `inputs` closes the cycle.

| Step of `inputs` | What it does | Why |
| --- | --- | --- |
| The close, `WQ-CM-close_cycle` | It removes each `gsn:inDoubt` and each `gsn:valid false`, when every issue of the audit has an outcome | An issue puts its target in doubt, and the doubt goes on to the relationship and the claim. A resolution leaves the claim of its control not valid under `sparql`. No rule takes these values back when the issue is resolved. At the end of a cycle they are settled, and the rules derive again what still holds |
| The close, for a control that failed | The issue of the control ended as `declined` or as `infeasible`. The write finds the current claim that the issue is raised against or challenges. It replaces both links with `dom:settledAgainst`, and takes `gsn:defeated true` and `gsn:true false` from the claim | A rule of the Augmentation defeats a claim while a resolve issue is raised against it, and a rule of OntoGSN-Main puts in doubt a claim that a true issue challenges. Without this step, the software product of a failed control is not valid before the change, and its operations are suspended at the start of each cell. The failure stays on record, and `RQ-CM-next_cycle` lists the claim with the reason "audit the failed control again" |
| The read, `RQ-CM-cycle_end` | After the rules ran once over the closed graph, it lists what is open: an issue without an outcome, a claim of a control that is not true, or is in doubt, not valid or defeated, an operation that is suspended, a license under review, and a process at risk. It leaves out the claim of a control that failed | An input is clean when the read gives no row. Then each flag after a change comes from the change |

The manifest holds three numbers per world: `close.settled`, the triples
that the close removed, `close.failed`, the controls that failed, and
`close.open`. `inputs` reports a fault when `close.open` is not 0.

A scenario runs over a world only when the world has data of the domain
ontologies. The root of a world holds that data, and `inputs` adds the
links of the input graph to it (`attach`, `generated` of the spec). The
section "The domain data of a synthetic world" describes that data.

Git tracks `inputs.json` and not the files under `inputs/`. A graph holds
names from random numbers, so two plays give two files. The manifest holds
the hash of the graph with every UUID as the word UUID, and that hash is
the same for every play.

## The two sizes of a cell

The evaluation has two size axes (`scale` of the spec). The world gives the
size of the graph. The number of changes gives the size of the change.

| Axis | Levels | What grows |
| --- | --- | --- |
| The world | `n1`, `n5`, `n10`, `n20`, `worst` | The graph at the start of a cell: the case of the audit, the entries of its audit run, and the domain data |
| The number of changes | 1, 2, 5, 10, 20 (`scale`, `changes`) | The number of items that the change of the scenario changes before the analysis runs once |

The change of a scenario changes one item: its target. The read
`RQ-CM-change_targets` lists the targets of each change in a world, after
the attachment. A cell with k changes draws k of the targets, and enters
the write of the change once per target. With `--changes`, a scenario runs
over a world at each level that the world has targets for. In the series, a
cell with n changes over a world of size n takes each target when the world
has fewer than n, and its record holds that number (`changes_made`). `inputs` counts the targets of
each world into the manifest (`targets`).

The draw takes the seed of the spec (`scale`, `seed`), the name of the
change, k and the number of the pass. So both versions get the same
targets in a pass, and each pass has its own draw. The record of a cell
names its seed and its targets (`target_seed`, `chosen`).

A caller of `cell` can name the target of each change of the scenario
(`fixed`). Then the cell draws nothing, and its seed is the word `fixed`.
The cell fails when the world does not have such a target. The recorder of
the example in the OntoGSN Workbench names its targets so.

### The series

`run` without `--changes` takes the cells of the series (`scale`, `series`
of the spec), and not the full grid of the levels.
The size n of a synthetic world is the number after `--n` of its call:
1, 5, 10 and 20.

| Series | The cells | What it shows |
| --- | --- | --- |
| One change per product | Each scenario with n changes over a world of size n | The work grows with the world, as in the audit, where every control is audited |
| One change | Each scenario with 1 change over a synthetic world | The cost of one change as the graph grows. It is the lower line of the plot |
| Mixed | The mixed cell with n changes over each world | One number per world, as the whole play of the audit |

A cell of a scenario over `n1` is in the first two series. So an evaluation
run of the four worlds has 39 combinations of a scenario, a world and a
number of changes. Each scenario has 7, and the mixed one has 4. With 2
versions and 2 rule settings, that is 156 cells. Each cell has 3 passes, so
an evaluation run has 468 passes. `--changes` takes the levels
that it names, for each scenario and for the mixed cell, and so the level 2
and the other cells off the series.

Under `swrl`, each Java reasoner gets a heap of at most 8 GB, the limit
of every evaluation (`HEAP` of `tools/ac/rules.py`). The SWRLAPI holds
one fact per pair of individuals, so it fills the default heap of Java over
`n20` with the domain data.

### The targets of each change

| Change | Scenario | The target |
| --- | --- | --- |
| `control` | `a_instantiation` | A control that an artefact of the case was derived from |
| `excerpt` | `a_evidence` | The first excerpt of a document that an evidence artefact was derived from. So each change is in another document |
| `pull_request` | `a_defeater` | The main branch of a repository with earlier pull requests, when a claim rests on an evidence artefact that was derived from the branch. Each target gets a pull request with its own number |
| `project_policy` | `a_context` | A policy of an Azure DevOps project that overrides branch policies |
| `term` | `a_term` | A class of a domain ontology that a mechanism reads, when a solution refers to an artefact that the mechanism retrieved, generated or checked |
| `goal` | `b_impact` | The goal of a product that the organization operates, or that a process depends on |

A synthetic world of size n has n products and n controls. So it has n
targets of the changes `control`, `project_policy` and `goal`. A control
that failed for missing evidence has no evidence file under its claim. So a
world can have fewer targets of the changes `excerpt` and `pull_request`
than software products: `n5` has 4 of each, and `n10` has 10 and 8. The
manifest holds the numbers of each world (`targets`). Each world has 2 targets of the change `term`, whatever its size:
`nf:File` and `ado:ADOBranch`. So the cell of `a_term` with n changes
changes both terms, from `n5` on.

### The domain data of a synthetic world

The domain data of a synthetic world is a part of the domain ontology of
`tools/gen_world.py`: the part that a change enters, under the criteria of
the world. It has one structure per software product.
`tools/gen_cia_domain.py` makes it. The content is random (the numbers of
the items, the dates, the people and the words). The seed and the item give
the data of an item, so an item has the same data in each world that holds
it. The structure is fixed, because the rules and the attach writes read
it. The root of a world holds the part (`kg/ado/ado-data.ttl` and
`kg/business/business-data.ttl`), and no read of the audit takes it. The
last four rows of the table are the links of an input graph, which
`inputs` adds.

| Per | What the tool makes | Who reads it |
| --- | --- | --- |
| Software product | An Azure DevOps project with one repository, its main branch and 1 to 3 other branches | `WQ-CM-attach_configuration`, the group `defeater` |
| Main branch | A reviewer policy of the branch, and a policy of the project that overrides it | The group `context` |
| Main branch | 3 to 8 pull requests of the audited period, each approved by another person than its creator | `WQ-CM-change_pull_request` takes a creator from them. None is counterevidence |
| Software product | Its operation in 1 to 3 countries, each under a license | The group `impact` |
| Software product | 1 to 3 business processes that depend on it, and up to 2 that depend on those | The group `impact` |
| Control | Its version | The group `instantiation` |
| Evidence file of a design test | 2 to 5 excerpts with a text and its checksum | The group `evidence` |
| Audit cycle | The period that it audited, the year 2025 | The group `defeater` |
| Store of the audit run that is a repository | `dom:source` to the repository of Azure DevOps | The group `defeater` |
| Entry of the first evidence file of a test of effectiveness, per product | `dom:source` to the main branch of the product | The group `defeater` |

`inputs` writes the data of a world as `inputs/<world>.domain.nt`: the
organization data of the world (`kg/nf/nf-data.ttl` in its root), the part
that a change enters, and the links. The manifest row holds the numbers of
the triples of each, the numbers of the items by kind, and the hash of the
file (`domain`).

## The attachment

A cell attaches the domain to the input graph before it measures, and
records the triples of each step. The first step adds the domain data of
the world, and then the writes run.

| Step | What it adds | Why |
| --- | --- | --- |
| The data, `inputs/<world>.domain.nt` | The data of the organization (its controls, procedures, files and excerpts), the data of Azure DevOps, and the links of the input graph: `dom:source` from the store of the audit run that is a repository to its `ado:ADORepository`, and from the entry of an evidence file of each product to its main branch | The domain as the organization has it. An entry of the audit run names the item that it was entered from. The links are stated, and no write compares names or paths |
| `WQ-CM-attach_entries` | `prov:wasDerivedFrom` from an entry of the audit run that is an artefact, such as a control, to its source | The control of the organization reaches the data reference of the claims through this link |
| `WQ-CM-attach_evidence` | `prov:wasDerivedFrom` from the evidence artefact of the solution of a claim to each source of the entry of its evidence file. A claim is a goal that a requirement asks for (`gsnaug:requiredBy`) | An audit names the file of an evidence artefact only by its path. The solution of an issue or of a response names the file too, but its artefact is the record of the issue or of the response, which was not made from the file |
| `WQ-CM-attach_parts` | One `gsnaug:ArtefactPart` per excerpt of the file of an evidence artefact, with the checksum of the text that the audit read | The organization holds a policy as excerpts, and a change of a text is a change of one excerpt |
| `WQ-CM-attach_configuration` | A context on the goal of each product with a repository: a policy of the project that overrides a branch policy of the repository, with an artefact that was derived from the policy | An audit writes no context for the configuration of the project. The override says why the policy of the project matters for the evidence of a branch |
| `WQ-CM-attach_readings` | `dom:sourceRevision` on each artefact whose source has a version or a revision | The artefact holds what the audit read, so a rule sees a newer version |
| `WQ-CM-attach_review_table` | A new label for the evidence artefact that was derived from a branch, and a new statement for its solution: the table of the pull requests and votes of the branch | For convenience. The evidence of a test of effectiveness lists the pull requests into the main branch, and the figure of the paper names it so |
| `WQ-CM-attach_terms` | `gsnaug:readsTerm` from the mechanism that retrieved, generated or checked an artefact to the class of each item of `nf:` or of `ado:` that the artefact was derived from | An audit states the terms of the mechanisms of an instantiation only. The rules of the group `term` go from a term to the solutions over these mechanisms |
| `WQ-CM-attach_mechanisms` | One `gsnaug:Mechanism` per group of rules from the domain to the case, and `gsnaug:checkableWith` from each artefact or part that its rules read | A rule is the check of a mechanism. The mechanism of the excerpts decides the validity of a solution, so the Augmentation reads its report |

In the figure of the paper, the third solution of the claim of CHG-01 on
Ledgerline is a table of the pull requests and votes of the main branch.
`WQ-CM-attach_review_table` gives that name to each solution whose evidence
was derived from a branch.

`WQ-CM-attach_evidence` takes only the solution of a claim. So a changed
file marks only the claim whose evidence it is, and what rests on that
claim. The issues and the responses about the file stay valid.

## The commands

| Command | What it does |
| --- | --- |
| `python tools/eval_cia.py inputs` | Takes the graph at the end of the play of each world from the audit evaluation, or plays the world when no folder holds the graph. Closes its audit cycle, and writes `inputs/<world>.nt` and `inputs.json`. The worlds are those of a measured evaluation run. Then it makes the domain data of each world, and counts the targets of each change. A world that has its graph gets only what it lacks. `--again` makes an input again that is there, and `--domain` only the domain data |
| `python tools/eval_cia.py check` | Runs every scenario once over `n1` with one change, under both versions and the rule setting `all`. A scenario passes when it ends, when a rule of its groups derives a triple after the change, when none derives a triple before it, when its question gives no row before the change and a row after the analysis, and when its answer under `sparql` has no extra and no missing item against the expected set. It prints the targets, the rows of the question, the impact, the work of the next cycle, and where the versions differ. It writes no result. `--world` and `--changes` name other worlds and numbers of changes |
| `python tools/eval_cia.py run` | Measures the cells of the series under both versions and both rule settings, and writes a result folder |
| `python tools/eval_cia.py run --counts` | A diagnosis, in a result folder of its own: the store compares the graph after each rule, so each cell says what each rule derived. The impact is the same, and the times are not those of a measurement |
| `python tools/eval_cia.py report <folder>` | Prints the tables of a result folder. It starts nothing. `--audit <folder>` names the result folder of the audit evaluation for the share of the play |
| `python tools/plot_cia.py <folder>` | Draws `time-vs-triples.png` into the result folder, or into the folder of `-o`. It starts nothing |
| `python tools/gen_impact_rules.py` | Writes the 15 rules `RL-CM-` in their two forms. `--check` compares |
| `python tools/gen_cq_cia.py` | Writes `docs/CQ-CIA.md`, the competency questions of a change impact analysis, from the record of its proof. `--proof` plays the world `n10`, runs each scenario once and writes the record first. `--check` compares |

`run` takes `--worlds`, `--scenarios`, `--versions`, `--settings`,
`--changes`, `--repeat`, `--out` and `--counts`. `--out` goes on only in a
folder of the same form: a folder of a measured evaluation run takes no cell
with `--counts`, and a folder of `--counts` takes no measured cell. Without
`--worlds` it takes every world of a measured evaluation run that has domain
data. Without `--scenarios` it takes the six scenarios and the mixed one,
without `--settings` both rule settings, and without `--changes` the
series. The first version of `--versions` is the reference of the impact.

## What a cell is

A cell is one scenario over one world under one version and one rule
setting, with one number of changes.

| Step | What happens | What the cell records |
| --- | --- | --- |
| 1 | A new store gets the input graph, the data of the domain and the attach writes | The triples of the input, of the data and of each write, and the elements of the case in this graph (`case_elements`): its goals, strategies, solutions, contexts, assumptions and justifications, those of the pattern among them |
| 2 | The baseline: the rules run over the whole graph until nothing changes | The time, and the triples that follow from the audit alone. Under `sparql` with `--counts` also the triples that the rules of the groups derived: none, over a clean input |
| 3 | The change: the write of the scenario, once per target | The targets that the world has, the time of the writes alone, and the triples of the change. The cell reads the graph once after the writes, and not after each |
| 4 | The analysis: all rules of the scenario run until nothing changes | The time of the step, and of the rules in it. Under `sparql` also the rounds |
| 5 | The impact: what step 4 added and removed | The triples by property and kind of element, and their hash |
| 6 | The work of the next cycle: the rows of `RQ-CM-next_cycle` that are there after step 4 and not after step 2 | The rows by kind of item and by what to do, the items, and the items that are elements of the case (`case_items`) |
| 7 | The expected items: the read `RQ-CM-expected_items` runs after step 3, before a rule runs. The cell compares the items of step 6 with it | The numbers of the expected items, of the extra items and of the missing items, with up to 20 names of each, and the number of the items that the analysis made (`expected`) |

| Point | What holds |
| --- | --- |
| The version `sparql` | Every rule is a SPARQL update in Oxigraph. A round runs every rule of the scenario once, and the rounds repeat until one changes nothing. A step has at most 30 rounds. The store compares the graph once per round, outside the clock of the engine. `run --counts` compares after each rule and records what each rule derived: a diagnosis, and no measurement. `check` and `example` compare after each rule too |
| The version `swrl` | Every rule runs as a SWRL rule, in the two reasoners of the spec (`ontogsn`, `reasoners`). Openllet runs 70 of the 82 rules of OntoGSN beside the others, the five rules of the scope and of the group `validity_propagation` among them, and 12 of the 15 rules `RL-CM-`. The SWRLAPI with Drools runs the rest: the 9 rules of OntoGSN and the 3 rules of the groups `evidence` and `defeater` that make a new node, and the 3 cycle rules that Openllet refuses beside their partners. A reasoner runs again when the other added a triple after its last pass. More than 20 passes in a step are an error, and the cell fails. No rule is left out |
| The guard under `swrl` | The 8 rules that the audit guards (`rules.guarded` of `process/rsc-audit.json`) run behind the same guard here (`ontogsn`, `guarded` of the spec): a value of theirs enters only where the element has no value of that property. SWRL cannot state "no other value". Without the guard, `RL-GSN-solution_propagation_true` makes a resolved issue true again beside false, and the issue puts its target in doubt again |
| A new node under `swrl` | The SWRLAPI names a new node from a random number, and makes it again in each pass. The engine gives the node the name that the SPARQL twin of its rule gives it (`name_nodes` of `tools/ac/rules.py`). So a later pass adds nothing, the passes end, and a node has one name under both versions. A link that has a node already under another name gets no second node: the 24 links of the pattern have a relationship node from the file of the pattern. The SPARQL form tests the same before it makes a node |
| The session | Under `swrl`, the reasoners stay open for all cells of one scenario under one rule setting. The first cell holds the warm-up, apart from the times |
| The same impact | The tool compares the added triples of step 4 with those of the reference version. Both cells have the same scenario, world, number of changes, rule setting and pass |
| The two times | "analysis" is the whole of step 4, and "rules" the part of it in which an engine ran the rules. Under `sparql` the rest is the store: once per round it reads the graph again, to learn whether the round changed it |
| What `swrl` cannot do | A SWRL rule only adds, and a reasoner removes nothing. Where a SPARQL rule replaces a value, the graph under `swrl` holds both values, and a rule can read both. So the impact under `swrl` has no removed part, and its added part can be larger. The tool compares only the added triples |

## Where the versions differ

Both versions run the same rules over the same clean input. A reasoner
removes nothing, so the tool compares only the added triples of the impact.
The table names the known cause of a difference in the added triples.

| What only `sparql` adds | Where | Cause |
| --- | --- | --- |
| `schema:identifier` and `rdf:predicate` on a relationship node | A relationship node that a rule of OntoGSN makes in the analysis, such as the node of the challenge in `a_defeater` | The SWRL forms of OntoGSN that make a relationship node state no `rdf:predicate`, and no identifier |

A link `gsn:inScopeOf` gets no relationship node. So the scope of a context
adds no such triples. A mixed cell with a change of the kind `pull_request`
holds the difference of `a_defeater`.

In `a_defeater`, the counterevidence challenges the claim alone. The issue
that the audit raised against the evidence of the claim, and the response
to the issue, are goals with a solution too. The rule leaves them out,
because a requirement asks for neither (`gsnaug:requiredBy`).

The nodes that a rule of the analysis makes are the same under both
versions, with their identifier and their statement: a rule builds these
texts from data values with `swrlb:stringConcat`. SWRL cannot read the name
of an individual as a string, so a text cannot hold such a name.

One rule needs a detour under `swrl`. The SWRLAPI reads a string without a
datatype as `rdf:PlainLiteral`, and its `swrlb:notEqual` refuses that type.
The rule `RL-CM-excerpt_changed_report` passes both checksums through
`swrlb:stringConcat` before it compares them. Openllet has no such limit,
but a rule that makes a node runs in Drools.

Two more differences are in the baseline of every cell. Under `swrl`, the
three closure rules give only the direct links: their SWRL forms rely on
the transitive properties of the ontology, and a reasoner gets no such
axiom under the profile `rules`. And where a SPARQL rule replaces a value,
the graph under `swrl` holds both values. No rule of these scenarios reads
a value that was replaced: the argument has no `gsn:valid` before a change,
so `gsn:valid false` is its only value. A flag of the organization that a
rule sets to true has the value false beside it under `swrl`, and no rule
reads the value false.

## The files of a result folder

`run` writes a result folder, `evaluation/cia/<UTC time>-run/`. A result
folder is a record, and nobody edits it.

| Result folder | What it holds |
| --- | --- |
| `20261219T194113Z-run/` | The three series under both versions and both rule settings, with 3 passes |
| `20261220T025737Z-run/` | The diagnostic pass under `sparql`, with `--counts` |

`docs/EVALS.md`, section 4.6, holds the results.

| File | What it holds |
| --- | --- |
| `environment.json` | The machine, the versions of the software, the commit, the number of changed files outside the result folders (`null` without git), and the options |
| `inputs.json` | The manifest rows of the inputs that the evaluation run used |
| `cells.jsonl` | One record per cell: the number of changes, the rule setting, the times, the triples of the attachment and of the change, the elements of the case, the impact, the work of the next cycle, the rules that the version left out (none with both reasoners), and whether the impact is the same as the reference |
| `impacts/` | Per scenario, world, number of changes, pass and rule setting, the impact of the reference cell (`<scenario>-<world>-c<changes>-p<pass>-<setting>.nt`), and each impact that differs (the same name with the version after it). A pass has its own reference, because it has its own targets |

## The report

`report` prints a table per cell, and then the tables of the paper. The
table per cell holds the expected items of the cell, and the extra and the
missing items of its answer (section "The expected items"). Each
table of the paper has one row per world and series, and the table of the
series also one per rule setting.

| Table | What a row holds |
| --- | --- |
| The series | The analysis, its rules, and the store, which is the part of the analysis outside the rules, per version. The share of the audit play: the analysis against the median play of the audit of the same world and version. The factor of `swrl` against `sparql` |
| The items of the next cycle | Under the setting `all` and the reference version: the elements of the case at the start of a cell, the items of the next cycle, the items that are elements of the case, and their share of the elements of the case |

A row of the scenarios holds the median over the six scenarios, and each
scenario holds the median of its passes. The analysis has the shortest and
the longest scenario in brackets. The share of the case counts only the
items that are elements of the case. An item of the domain, such as a
license, is an item of the next cycle, and not an element of the case.

The play of the audit is from the newest result folder under
`evaluation/audit/` with a play of each world and version of the folder
that ended. When no folder holds them all, each pair of a world and a
version takes the newest folder with its play. `report --audit <folder>`
names the folder. The report names the folder that it used.

Two calls of step 7 of `docs/EVALS.md`, section 3, write newer folders of
the audit evaluation: the trial of two plays at the same time, and the play
of `worst`. Each of these folders holds one world. So the default takes the
folder of the plays of `n1` to `n20` when each of its plays ended. If one
did not end, each pair takes the newest folder with its play, which can be
a folder of the trial. Then name the folder of the plays of `n1` to `n20`
with `--audit`.

`python tools/plot_cia.py <folder>` draws the time of the analysis against
the triples at the start of a cell, one panel per rule setting. A point is
the analysis of one row of the table of the series. A line joins the
synthetic worlds of a series, per version.
