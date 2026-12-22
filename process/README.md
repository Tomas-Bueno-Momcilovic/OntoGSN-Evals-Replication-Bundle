# process/ — notes for writing the queries

This folder holds the audit pattern (`audit-pattern.ttl`), the process spec
(`rsc-audit.json`) and one SPARQL query for each box or arrow of the audit
process. `python tools/ac_process.py` reports the steps. This file records
where the queries come from and how they deal with rdflib, one of the stores
that run them (`tools/ac/stores.py`).

## The queries are generated

Do not edit the `*.rq` files by hand, the ones in `augmentation/`
included. Edit `rsc-audit.json`, `audit-pattern.ttl` and `audit-roles.ttl` by
hand.

- `tools/gen_process_queries.py` writes every `*.rq` file, the OntoGSN
  Augmentation queries in `augmentation/` included. Change a query
  there, then run the script. With `--check`, it lists the files that
  differ and writes nothing. The queries share their keys and binding
  filters as tokens, and a family of queries is one template. The keys,
  their placeholders and their families come from `rsc-audit.json` (`keys`).
- `audit-pattern.ttl` holds the "Audit Pattern" sheet of the drawing of
  the assurance case. The example of the OntoGSN Workbench holds a copy
  with the same namespace.
- `tools/selftest_process.py` makes sure that `process/` holds what the
  generator writes, and that every query parses. The reads also run over
  the pattern. The updates only parse.
  What the queries write is tested where they run: `tools/selftest_runner.py`
  runs two audit cycles through the runner, over every box and arrow, and
  validates the result against the OntoGSN and the Augmentation shapes.

## The data model is in the spec

The data model of the audit is written once, in `rsc-audit.json`: the keys, the
variables and the files. The runner (`tools/ac/runner.py`) and the query
generator read them there. `hub.json` at the root of the hub names the
default spec (`process.spec`). The runner holds no name of the audit: no
key, no variable, no box, no arrow and no file. `tools/selftest_runner.py`
fails when a string of `runner.py` is such a name.

| Section of `rsc-audit.json` | What it holds | Who reads it |
| --- | --- | --- |
| `keys.order` | The keys of a work item, in the order in which they nest. A question belongs to its control, and its issue to the question | the runner, the generator |
| `keys.values` | The values that go with each key from box to box, such as `software_label` with `software` | the runner |
| `keys.ids` | The id rule. `placeholders`: the placeholder of each key in a template id. `families`: the sets of keys that a copy can carry, each by the name of its token. `value`: the SPARQL value of a key, where it is not the key's variable. `with`: what a copy records beside a key, such as the test of an evidence item. `unnamed`: the keys that a family leaves out of an id whose template does not name them | `tools/ac/idrule.py`, for the generator |
| `variables` | Per variable: its `type` (`boolean`, `iri`, `lane`, `dateTime` or `identifier`, and plain text without one), its fixed choices (`options`), the namespace of a plain word (`in`), the key whose values a form suggests (`suggest`), and the key that its value replaces in the item after a box (`replaces`: a `new_issue` becomes the `issue`) | the runner |
| `runner.graphs` | The files that a new run starts from: the pattern and the roles | the runner |
| `runner.template`, `runner.lanes` | Two reads over the run: the template arguments with their ids, and the lanes with their roles | the runner |
| `runner.binds` | The variables that get what the runner itself knows: the template argument, the name of the run, the lane of the box and the time | the runner |
| `runner.keeps` | The values that a run keeps once a box set them. The runner binds them in every later query | the runner |
| `runner.words` | The name of the variable that holds the words of another, with `{name}` for that variable | the runner |
| `runner.register`, `runner.instantiate` | The variables that the registration of an instantiation and its mechanism take | the runner |
| `rules.guarded` | The selected rules that are guarded under the engine `swrl`: `RL-AUG-revise_issue_challenges_goal`, `RL-AUG-revise_issue_challenges_solution`, `RL-GSN-solution_propagation_true`, `RL-AUG-conforming_report_confirms_solution`, `RL-AUG-conforming_part_report_confirms_solution` and the rules of the group `issue_goal`. SWRL cannot state "no other value". So these rules run after the others, and a value of theirs enters only where the element has no value of that property | the runner, for `Reasoners` of `tools/ac/rules.py` |
| `domain.terms`, `domain.prefix`, `domain.label` | The namespace of the domain vocabulary, its prefix, and the label of a run's domain | the runner |
| `domain.space` | The variable that gets the namespace of the run in a data entry | the runner |
| `domain.draw` | `references`: the read of the data references of a run that is drawn as a case. `leave`: the case files of the root that the drawing leaves out | The builder of the OntoGSN Workbench |

A field of a data entry (`domain.entries`) can carry three flags. `upload`
says that the field takes files. `place` names the variable that gets the
place of the entry: the path of an uploaded file, else the link. `each`
makes one row per name in the field's list, and `under` names the variable
that gets the name of the field.

The start box is the box that no arrow enters. A choice can name a path of
the drawing, such as `happy`. The path means its arrow without a guard,
else its first arrow.

## A read names its inputs with BOUND()

The runner binds a read only the values that the read tests with
`BOUND(?x)`. An arrow's read tests the pattern argument, the audit, the
cycle, and the keys that it takes from the item at hand (see "The reads on
the arrows"). A domain read tests what it takes from the item, for example
`RQ-RSC-developers.rq` the software.

Where the pattern of a read binds the value itself, the test does not
narrow the read. It only declares the input. `RQ-RSC-registered_software.rq`
declares the software and the procedure in this way. So Define Control
fans out over every software of the control, and runs for one software
when its task already names one.

A box query is different. The runner binds it every value of its item, and
its `BOUND()` tests say which values the form asks for.

## The reads on the arrows

After a box, the runner runs the read of each arrow out of it. The read
gets the item at hand as its input. It returns one row per item that goes
on, with the keys of that item as its columns. The runner makes one task
per row and knows no key by name. So the read decides which items go on.

| Rule of the runner | Example in the audit |
| --- | --- |
| An arrow without a read passes the item on | Retrieve Evidence to Generate Evidence: the evidence item goes on as it is |
| A read without rows closes the arrow | `RQ-RSC-checked_evidence.rq` returns nothing while the solution is not true, so Check Evidence Correctness does not go on to the next delivery |
| Each row is one item, in row order, each item once | `RQ-RSC-requested_resolutions.rq` after Generate Report Entry returns one row per open control issue: one Request Resolution per issue |
| A column that is a key is a key of the item | `RQ-RSC-checked_evidence_control.rq` returns the audit, the cycle, the software and the control, and no evidence item. So every evidence item of a control makes the same task Check Control Compliance |
| A column that the arrow hands over (`run.hand`) is a value of the next box | `RQ-RSC-generated_clarifications_revision.rq` returns `?superseded` and `?clarification`: the new issue of Request Revision supersedes the question |
| The values of an item come from the latest registered item with the same keys (`keys.values`) | The label and the file of an evidence item that comes back from a question are the ones of its last box |
| One open arrow makes the next tasks. Several make one choice | After Retrieve Evidence the developer chooses among four arrows |
| A row without a key, or without a key that the next box needs and does not make, is refused | A read that returns no software for Request Evidence stops the action with an error |

A read takes a key by testing it with `BOUND()`. There are three ways.

- The pattern matches the key: the data reference `<evidence>` attached to
  `?solution`, and the identifier of the record it refers to. The key then
  narrows the read to the item at hand.
- The read only tests the key. The key passes through to the row. The
  issue of a question is no triple of the case, so the clarification reads
  pass it through.
- The read tests a key that the item at hand does not have. The pattern
  then binds it. `RQ-RSC-requested_resolutions.rq` returns the one issue of an
  item that has an issue, and every open issue for the report, which has
  none.

Several arrows share a pattern and differ in what they take or return.
Each has its own file, written from the one pattern by `read()` in the
generator.

| Pattern | Files | What differs |
| --- | --- | --- |
| A control that is defined | `RQ-RSC-defined_controls.rq`, `RQ-RSC-defined_controls_evidence.rq` | The second also takes the evidence item and hands it over. A question about an evidence item is asked of its control, and `WQ-RSC-request_clarification.rq` records the item on the question (a data reference `<evidence>`) |
| A solution without an artefact | `RQ-RSC-claims_awaiting_evidence.rq`, `RQ-RSC-claims_awaiting_evidence_control.rq` | The evidence item, or its control for Fail: Missing Evidence |
| A solution that is true | `RQ-RSC-checked_evidence.rq`, `RQ-RSC-checked_evidence_control.rq` | The evidence item, or its control for Check Control Compliance |
| An open control issue | `RQ-RSC-challenged_controls.rq`, `RQ-RSC-requested_resolutions.rq` | The same text under two names: the revision and the resolution |
| A control issue that waits | `RQ-RSC-pending_resolutions.rq`, `RQ-RSC-pending_resolutions_evidence.rq` | The issue, or each evidence item of its control, which needs new evidence |
| An answered question | `RQ-RSC-generated_clarifications.rq`, `-control.rq`, `-evidence.rq`, `-revision.rq` | The question on its way back, the control that asked, the evidence item that the question records, or each evidence item of the control with the question handed over |

Three points are as they are on purpose.

- `RQ-RSC-retrieved_evidence.rq` returns the item at hand while any artefact of
  the case waits for a solution. The artefacts name no evidence item.
- A question that the Auditor asks at Check Control Compliance records no
  evidence item. If its answer reveals a defect, Request Revision gets one
  task per evidence item of the control.
- The test of an evidence item is a value, not a key.

## The input of a run

A data source gives the runner its input, and the runner does not know
where the input comes from. The command line, a replay, the play
of a world and a synthetic generator are data sources. The input is a
list of entries, in order. The log of a run (`steps.json`, `log`) has this
form, so `hub.py run replay` runs any such list again
(`tools/ac/runner.py`, `replay`).

| Entry (`do`) | What it is | Fields |
| --- | --- | --- |
| `enter` | Data entry into the domain of the run | `what`: the kind of entry (`domain.entries` of the spec). `values`: the fields of the entry by name |
| `run` | A box runs for one item | The task (see below). `values`: the values of the form. `time`: the time of the action, optional |
| `choose` | An arrow is taken at a choice | The task. `arrow`: the arrow, by its step id, its target box, or a path of the drawing |
| `close` | An open task is closed without a run | The task |
| `snapshot` | The graph is kept as a state of the run | `label` |

An entry names its task in one of two ways.

| Field | Meaning |
| --- | --- |
| `task` | The runner's id of the task (`t12`). The runner's own log uses it |
| `step` and `keys` | The box, and the keys of the item, for example `{"software": "Ledger", "control": "Ctrl1"}`. The cycle and the audit can be left out, because the runner knows them. The runner takes the one open task at that box with those keys. It refuses the entry when no task or several tasks match |

The runner adds its own fields to an entry of its log: the number (`n`),
the time stamp (`ts`), the items that a box made (`items`), the identifiers
that an entry made (`made`), and the times (`queries`, `rules`, `ms`). A
source does not write them.

The play of a world is such a source, written as data
(`process/play.json` under the root of the world, from `world/process/play.json`). `tools/ac/play.py` holds one loop and
no box. The docstring of that module explains the fields: the order of the
boxes, and per box the reads that give its values and the arrow that a
choice takes.

## The id and the IRI of a copy

The id rule is code in `tools/ac/idrule.py`, built from `keys.ids` of the
spec. The generator writes every id and IRI expression with it.

A copy's id is the id of its template with each placeholder replaced by
the key of its value. `<a>.<cy>.G1.1.<s>.<ct>` for the audit RSC, the
cycle 2025, the software Ledgerline and the control CHG01 is
`RSC.2025.G1.1.Ledgerline.CHG01`.
The instance that the builder of the OntoGSN Workbench makes from the same
values has the same id. The placeholders
are `<a>` audit, `<cy>` cycle, `<s>` software, `<ct>` control, `<e>`
evidence (the item, then `-` and the test when one is named), `<i>` issue
and `<r>` response.

- A copy made before all values are known keeps the other placeholders.
  The cycle's copy of the control goal is `RSC.2025.G1.1.<s>.<ct>`.
- A key whose placeholder the template id does not name follows the id,
  after a dot. So a query that looks up a copy with more keys than its
  template names finds none: `<a>.G1` with the keys of the cycle is
  `RSC.G1.2025`, which no query makes. The only exception is the evidence
  of an issue or a response. Their templates have no `<e>`, so the
  evidence is left out.
- Two keys have no placeholder in any template, and real copies carry them
  after the id: the legal statement
  (`RSC.2025.C1.1.<ct>.BAITII.7.9-statement`) and the clarification
  (`RSC.2025.J1.1.Ledgerline.CHG01_<i>.<r>.Clar1`).

A copy's IRI is the namespace and the id, without the brackets of an open
placeholder, with every other character than a letter, a digit, `-` and
`_` written as `_`: `RSC_2025_G1_1_Ledgerline_CHG01`. A pattern IRI is its id
written the same way (`a_cy_G1_1_s_ct`), so a query builds the IRI of a
copy from the IRI of its template alone, with no lookup.

One exception keeps a lookup apart from a real copy. A key whose
placeholder the template does not name is appended to the IRI after `__`.
Else the control goal with the keys of an issue,
`RSC.2025.G1.1.Ledgerline.CHG01.I2`, would get the IRI of the issue goal
`RSC.2025.G1.1.Ledgerline.CHG01_I2`. No copy the process makes has such
a key.

The IRI of a copy does not start with the IRI of its template. So every copy
names its template with `gsn:instantiationOf`. End, the report entry and the
registered mechanism find the copies of a template by it. The template is
no key of a work item.

The keys of a copy are OntoGSN data. A data reference per key and value is
attached to every copy made for the item. It is shared: there is one per
item and placeholder. Its label is the placeholder (`<control>`), and it
refers to an artefact whose identifier is the key: the domain entry for
the software, the control and the test, and a record of the case for the
evidence item, the issue, the response and the clarification. A record is
shared in the same way, and the box that makes the item writes it.
`process/INTERFACES.md` lists the terms outside OntoGSN that a query may
use.

The identifier of a record is unique in the run (`Issue1`, `Resp1`).
OntoGSN's `RQ-GSN-duplicate_identifiers` reports two artefacts with one
identifier.

The audit and the cycle are inputs of every query, and no triple on a copy
names them. The instantiation argument of the audit contains the copy. A
run holds one cycle in its own graph. The test of an evidence item is a
value and no key, and a copy gets the data reference of the test only when
the test is bound.

A read gets a key of a copy with one fragment per key, which the generator
writes (`IdRule.read_key` of `tools/ac/idrule.py`):

```sparql
?r_control gsn:attachedTo ?claim ;
  rdfs:label "<control>" ;
  gsn:refersTo ?a_control .
?a_control schema:identifier ?control .
```

A read starts from the instantiation argument
(`?instantiation gsn:contains ?claim`). Else it also finds the template
elements, because the data references of the variables carry the same
labels.

A write that makes a copy adds one `gsn:attachedTo` per key, and
`gsn:instantiationOf`. For a new item it also writes the data reference
and the artefact (`IdRule.refer`). The item fixes their IRIs, so a second
write adds nothing. The IRI of a domain item is the run's namespace, a
class prefix and the code (`Software_Quillmark`). The spec names the
prefix of each domain key once (`keys.refer`), and the runner binds the
namespace to every query (`runner.binds.namespace`). So a write builds the
same IRI as the data entry.

Three queries differ from that. A query that removes a copy also removes
each data reference that only that copy held (`gone()` in the generator).
Else the shapes report a free data reference. The mechanism
(`augmentation/WQ-RSC-instantiate.rq`) writes the data reference of its
variable itself, because it builds the IRI of its copies in its own way.
The report entry (`augmentation/WQ-RSC-report_entry.rq`) lists the claims
of the cycle by their template: an element below the pattern's goal that
reads `<cycle>`.

These are named after the pattern argument and keep the audit and the
cycle after it: the instantiation `Arg-Audit.RSC`, the case, the archive,
the audit cycle `Arg-Audit.RSC-2025`, the report and the registration
(`IDR-control.RSC-2025`). An archived copy is its element with `-` and the
issue id added (`RSC.2025.G1.1.Ledgerline.CHG01-I2`), and so is an issue
node of the Augmentation. With a dot, the archive and the issue goal would
get one IRI. A finding or a response is an artefact named after the
solution that refers to it, with `-artefact` added. The pattern's data
reference `IDR1` is copied as `IDR1.` and the id of the copy it is
attached to (`IDR1.RSC.G1`).

## One issue goal with a choice of three targets

The pattern has one issue goal, `<a>.<cy>.G1.1.<s>.<ct>_<i>` with one
solution `<a>.<cy>.Sn1.1.<s>.<ct>_<i>`. Its challenge is a choice
(`gsn:choice true`) of three targets: the control goal
`<a>.<cy>.G1.1.<s>.<ct>`, its evidence `<a>.<cy>.Sn1.1.<s>.<ct>.<e>`, or
the link between them. A copy of the issue goal takes only the challenge
that the runner's `at_fault` names:

- `claim`, and a non-compliant verdict of Check Control Compliance: the
  control goal. The copy's words name the control.
- `evidence`: the evidence solution. The copy's words name the evidence.
- `relation`: the copy of the pattern's challenged link, reified for this
  claim and this solution. Its id is `R-`, the claim's id, `-supportedBy-`
  and the solution's id, and its IRI follows the id. The copy's words name
  the control and the evidence, or the evidence alone when no control
  label is bound.

Only the Auditor raises a claim fault in a revision: only the Auditor's
Request Revision has the arrow to Revise Controls. This is by design.
The Owner and the Officer are internal roles. They
raise a problem with a control at Define Control, or they define a new
control, which starts that branch again. So the Request Revision of their
lanes writes no issue for the fault `claim`, and no arrow opens.
`tools/gen_world.py` lets an Auditor raise every claim issue.

An evidence issue and a control issue with the same issue key on the same
control get the same id, because the issue templates have no `<e>`. The
runner numbers its issues, so the keys differ. An evidence issue records
its evidence item (a data reference `<evidence>`), a control issue does not.

`audit-roles.ttl` holds the four lanes of the process drawing as
`gsnaug:Role`. A step's `role` is the name of one of them. The runner reads
the lanes with `augmentation/RQ-RSC-lanes.rq`, and offers them in a form in the
order of `schema:position`.

An Augmentation query that writes an agent must not bind a node to a
variable that the runner binds. `?issue` and `?response` are ids from the
runner, so the nodes are `?issueNode` and `?responseNode`. A BIND to a
bound variable fails silently, and the query writes nothing.

## rdflib applies a write while it still evaluates the WHERE clause

The SPARQL 1.1 Update standard evaluates the WHERE clause to the end
first. Then it applies DELETE and INSERT for all solutions together.

rdflib up to 7.2 works differently (`evalModify` in
`rdflib/plugins/sparql/update.py`). It evaluates the WHERE clause lazily.
It applies DELETE and INSERT for each solution as soon as it finds that
solution. So rdflib computes a later solution against a graph that the
earlier solutions already changed.

From rdflib 7.3.0, `evalModify` collects all solutions of the WHERE clause
before it writes. The hub uses rdflib 7.6.0. In that version too, the short
form `DELETE WHERE` (`evalDeleteWhere`) writes while it reads. No process
query uses that form.

The behavior of rdflib up to 7.2 breaks a query whose WHERE clause reads
triples that the same query deletes. A removal query that follows
`gsn:supportedBy` down from a goal is an example. The first deletions remove
links that the search still needs. The search stops early, and half of the
goal stays in the graph.

Three removal queries find their targets in a subquery: `WQ-RSC-end.rq`,
`WQ-RSC-end_optional.rq` and `WQ-RSC-fail_missing_evidence_remove.rq`. The subquery finds
each target once, and a UNION then reads every triple of the target.

```sparql
DELETE { ?element ?p ?o . ?s ?q ?element . }
WHERE {
  { SELECT DISTINCT ?element WHERE { ...find the targets... } }
  { ?element ?p ?o } UNION { ?s ?q ?element }
}
```

So the queries need rdflib 7.3.0 or newer, and `requirements.txt` says so.

Four more writes use a subquery in place of a FILTER EXISTS, to run faster:
`WQ-RSC-request_revision.rq`, `WQ-RSC-request_revision_control.rq`,
`WQ-RSC-check_control_compliance.rq` and `augmentation/WQ-RSC-report_entry.rq`.
Their subquery reads no triple that the write deletes.

The runner runs each write query as the SPARQL Update that its file holds,
on every store. The store `rdflib+split` (`tools/ac/stores.py`,
`Store._split`) splits a write into two CONSTRUCT queries, one per
template, and then removes and adds the triples. It is right on every
version of rdflib. The store `rdflib` refuses an rdflib older than 7.3.0.

## rdflib tests every filter of a group on every row

In one group, rdflib combines all FILTERs and tests them on every row of
the group. It does not first drop the rows that a cheap filter rejects. A
FILTER EXISTS in the same group as a cheap filter then runs on every row.

`WQ-RSC-end.rq` shows the form. Its inner group holds the cheap part: the
uninstantiated element with its template, and the binding filter. The
EXISTS stands in the outer group, so it runs only on the rows that pass the
inner group.

Put a cheap FILTER and the triple patterns it limits into an inner group
when the outer group has a FILTER EXISTS.

The same holds for a binding that is missing. If a key is unbound, a BIND
that builds an IRI from it fails, and the IRI variable stays unbound. An
EXISTS over that variable then matches every element. The link queries of
Request Revision and Check Control Compliance run without an issue id
when no issue is raised. With the binding filter in the same group as the
EXISTS, such a query tests the EXISTS on every row for nothing. So
`WQ-RSC-check_control_compliance_link.rq` holds its binding filter in an
inner group.

## rdflib matches the patterns after a BIND in an update with nothing bound

For a query, rdflib marks a join lazy: it hands the values bound so far to
the next patterns. For an update, `translateUpdate` never does this (rdflib
7.6.0). In an INSERT or DELETE, a triple pattern after a BIND is matched
over the whole graph first, and joined afterwards. The same WHERE clause as
a SELECT stays fast, so time a query as the update it is.

In `WQ-RSC-request_revision_challenge_relation.rq`, a pattern links `?claim`
and `?solution` after the BINDs that build them. As `?claim ?predicate
?solution`, the pattern matches every triple of the graph. So the query
names the predicate, `gsn:supportedBy`. After a BIND in an update, name the
predicate of every pattern, and start each pattern from a term that few
triples share.

## rdflib resolves a common prefix in a later operation through the graph

A request can hold several operations, separated by `;`. In the second and
later operations, rdflib resolves a prefix that it binds by default through
the graph's binding, not through the request's own `PREFIX` line. rdflib
binds `schema:` to `https://schema.org/`, but the case uses
`http://schema.org/`. So `schema:description` in a later operation matches
nothing, and the operation writes nothing, with no error.

In a request with one operation, the `PREFIX schema:` line applies. A prefix
that rdflib does not bind by default, such as `gsn:` or `gsnaug:`, works in
every operation. The process queries hold one operation each, so the
problem does not arise there. If you write a request with several
operations, name a `schema:` term in full in the later ones.

## An IRI that cannot be built turns a pattern into a wildcard

`CONCAT()` takes strings. Given an IRI, or an unbound value, it fails, and
the IRI built from it stays unbound. A pattern after it, such as
`OPTIONAL { ?product rdfs:label ?old }`, then matches every product. A
data-entry query with this defect writes the facts of one entry onto every
software product.

Build the IRIs of a query in an inner group that ends with
`FILTER(BOUND(...))` over them, and put the patterns after the group. The
data-entry queries do this. The runner also passes a data entry its codes
as plain strings, never as IRIs.

## The rules a run applies

After a box, the runner applies the OntoGSN rules that `rules.select` in
`rsc-audit.json` names, in that order. The rules run after every box,
whatever the box wrote, and all of them run, under both engines. Under
`sparql`, a round runs every selected rule once, and the rounds repeat until
one changes nothing. `tools/ac/rules.py` holds the code.

Each rule exists twice upstream, and each selected id must have both twins:

| Engine | Where the rule comes from | How it runs |
|---|---|---|
| `sparql` | `vendor/ontogsn/ontology/queries/rules/` and `vendor/ontogsn/augmentation/queries/rules/`, each file replaced by its copy under `process/ontogsn/` | One SPARQL update. It replaces a flag (DELETE, then INSERT) and carries guards that SWRL cannot state. |
| `swrl` | The `swrl:Imp` rules in `vendor/ontogsn/ontology/ontogsn-main.ttl` and `vendor/ontogsn/augmentation/ontogsn-augmentation.ttl`, paired with the SPARQL file of the same name | Each selected rule goes to the first reasoner of `tools/reasoners/` that runs it: Openllet 2.6.5, and then the SWRLAPI 2.1.4 with Drools, under the profile `rules`. A reasoner gets the graph of the run and all its rules in one pass. The pass runs after every box, and it runs the rules until nothing changes. The runner adds the rule triples of the pass. With two reasoners, one runs again when the other added a triple after its last pass. A rule that makes a new node runs in the SWRLAPI, which names the node from a random number. The runner gives the node the name that the SPARQL file of the rule gives it, so a later pass makes no second copy and the passes end. Nothing is removed or negated. Class atoms match the asserted type only. |

The engine `swrl` needs a JDK 11 or newer (`java` and `javac`) on the PATH or
in `JAVA_HOME`. Maven fetches the libraries of a reasoner at its first start.
Without a JDK, `hub.py run new --rules swrl` stops with a message that says
what to install. A reasoner starts at its first pass of a run and stays
until the process ends.

A run picks its engine when it starts (`rules.engine` is the default). The
log of each box records, per rule that ran, how often it ran, what it added
and removed, and its time in milliseconds. Under `swrl` the log records one
entry per reasoner, under its name, and one for the guarded rules of that
reasoner. A reasoner reports per pass and not per rule, so an entry holds
the number of its passes. The time of the start is not in the time of an
entry: the entry holds it apart (`warmup_ms`). `hub.py run status <run>`
shows the engine, the selection, and the rules that changed something after
the last box.

The log of each action also records the time of every query it ran, per
file and kind: a box update, an arrow read, an instantiation query, a
fan-out read, a domain read, a key read or a data entry. It records the
time of the whole action too, so the runner's own work shows as the
difference. `hub.py run report <run>` sums the times per kind, box, arrow,
query file, rule and phase, with the count, the total, the median and the
maximum. `hub.py run replay <run>` runs
the log again and keeps the new times in `<run>/timings/`. The evidence
mechanisms run in the builder of the OntoGSN Workbench
(`connect --fetch`), outside the run, and `--times` prints their times there.

The selection:

| Rule | Name | Why the process runs it |
|---|---|---|
| `RL-AUG-revise_issue_challenges_goal`, `RL-AUG-revise_issue_challenges_solution` | Revise Issue Challenges Goal, Solution | A revise issue the boxes raise challenges its target. |
| `RL-AUG-resolve_issue_defeats_goal`, `RL-AUG-resolve_issue_defeats_solution` | Resolve Issue Defeats Goal, Solution | A resolve issue defeats its target. |
| the rules of the group `issue_goal` | Issue Goal Statement, Context, Context From Solution | The goal that an issue becomes takes the issue's description as its statement, and the contexts of the goal that it challenges or of the goal above the challenged solution. An issue that only the Augmentation wrote has neither, for example a question turned into a revision, or the issue of Fail: Missing Evidence, and OntoGSN warns about a goal without them. The SPARQL rules write only where the goal has none. The SWRL rules have no such test, so the runner guards them under `swrl` (`rules.guarded`). |
| `RL-AUG-part_inherits_checkable_with` | Part Inherits Checkable With | Evidence with parts is checked part by part. |
| the rules of the group `truth_from_report` | Conforming and Failing (Part) Report | The newest report of a mechanism that decides truth sets the truth value of the solution. The check of Check Evidence Correctness decides truth (`gsnaug:decides "truth"`). |
| `RL-GSN-solution_propagation_true`, `RL-GSN-solution_propagation_false` | Solution Propagation (True), (False) | The truth value of a solution goes up to the claim it supports. |
| `RL-GSN-contradictory_goal_truth` | Contradictory Goal Truth | A true claim over a false claim is marked not valid. |
| `RL-GSN-challenge_doubt` | Challenge Doubt | A true goal that challenges an element puts it in doubt: an open issue. |
| `RL-GSN-defeated_invalidation` | Defeated Invalidation | A defeated element is not valid. |
| `RL-GSN-defeater_declaration` | Defeater Declaration | An element that challenges another is a defeater. |

The rules left out, and why:

| Rules | Why the process does not run them |
|---|---|
| `RL-GSN-assumption_invalidation`, `RL-GSN-assumption_false_propagation`, `RL-GSN-context_inheritance` | They need an assumption. The pattern and the process have none. |
| `RL-GSN-contextual_relation`, `RL-GSN-evidential_relation`, `RL-GSN-inferential_relation`, `RL-GSN-inferential_relation_goal` | They type reified relationships. The one relationship the process reifies gets its type from its query, and no read uses a type. |
| `RL-GSN-goal_top_flag`, `RL-GSN-goal_top_flag_challenge` | They set the top-goal flag on every copy. No read uses the flag. |
| the rules of the group `validity_from_report` | They set `gsn:valid` from a mechanism that decides validity. No mechanism of the process decides validity. |
| `RL-GSN-mixed_support_invalidation`, `RL-GSN-challenge_defeat` | They need `gsn:valid true`. Nothing in the process writes it. |
| `RL-GSN-relation_false_propagation` | It needs a contextual relationship with a truth value. The process makes none. |
| `RL-GSN-support_relation_creation`, `RL-GSN-context_relation_creation`, `RL-GSN-confidence_relation_creation`, the rules of the group `confidence_relations`, `RL-GSN-challenge_relation_creation`, `RL-GSN-challenge_chain_invalidation` | They make a new node for every link or claim point. No read uses them. |
| `RL-GSN-final_pattern_invalidation`, `RL-GSN-template_undeveloped_invalidation_a`, `RL-GSN-template_undeveloped_invalidation_b` | They need a final or published pattern. The process marks neither. |
| `RL-GSN-cross_module_away_support`, `RL-GSN-cross_module_away_context`, `RL-GSN-duplicate_identifier_invalidation`, `RL-GSN-contract_violation_relation`, `RL-GSN-context_contract_invalidation`, `RL-GSN-contract_support_invalidation`, `RL-GSN-away_goal_invalidation`, `RL-GSN-contract_activation`, `RL-GSN-contract_relation_invalidation`, `RL-GSN-context_consistency`, `RL-GSN-substitution_invalidation`, `RL-GSN-module_support_propagation`, `RL-GSN-module_context_propagation`, `RL-GSN-cross_module_support`, `RL-GSN-public_context_propagation`, `RL-GSN-public_contract_invalidation`, `RL-GSN-module_membership`, `RL-GSN-nested_module_membership` | They need modules. A run holds one argument and no module. |
| `RL-GSN-duplicate_acp_identifier_invalidation` | It needs assurance claim points. The process makes none. |
| `RL-GSN-undeveloped_defeat` | It needs `gsn:undeveloped false`. The process writes only `true`. |
| the rules of the group `cycles` | They find cycles of support, of module context and of challenges. The process makes no cycle. |
| `RL-GSN-support_doubt_propagation`, `RL-GSN-context_doubt_propagation` | They carry the doubt of a relationship to its subject. The process does not select them. |
| `RL-GSN-context_scope`, `RL-GSN-context_scope_inheritance` | They derive `gsn:inScopeOf`. No read of the process uses it. |
| the rules of the group `validity_propagation` | They carry `gsn:valid false` up the argument, and from a context to the elements in its scope. No read of the process uses `gsn:valid`. During a cycle, a copy that still holds a placeholder has `gsn:uninstantiated true`, and `RL-AUG-uninstantiated_invalid` marks such a copy not valid. |

## What SWRL can state of each rule

A SWRL rule only adds, and it cannot say "no", "no other", "all of" or "the
newest". A SPARQL rule can. This list sorts the 82 rules by what the SWRL
form can state of the SPARQL form. It has three classes.

| Class | What it means | Rules |
|---|---|---|
| 1 | SWRL states the rule fully | 61 |
| 2 | SWRL states the rule when a box keeps a pointer or a mark, which the rule then reads | 4 |
| 3 | The rule needs a closed world. SWRL states only a part of it | 17 |

Of the 82 SPARQL forms, 40 use `NOT EXISTS`, `MINUS` or `MAX`. In 19 of
them the negation only prevents a second insert of a triple that is there,
for example `FILTER NOT EXISTS { ?I gsn:challenges ?E }` in `RL-AUG-revise_issue_challenges_goal`. A graph
holds a triple once, so SWRL needs no such test, and these rules are in
class 1. The other 21 are the rules of the classes 2 and 3.

A rule of class 1 that sets a flag has a `DELETE` in its SPARQL form, which
removes the old value of the flag. The SWRL form adds its value beside the
old one. The two forms give the same graph when no box and no other rule
writes the opposite value. A conclusion whose premise is gone stays under
SWRL, in every class. So a run under `swrl` rebuilds the inferred triples
after a box (`docs/FINDINGS.md`).

SWRL cannot delete. Under `swrl`, the runner does the deletes in two ways.
After each box it derives the inferred triples again from the asserted
ones, so an inferred old value leaves when its premise is gone. The value of
a guarded rule enters only where the element has none (`_reason` and
`Reasoners.run` of `tools/ac/rules.py`). An old value that a box stated
stays beside the new one. So does an old value that an unguarded rule still
derives. 53 of the 82 SPARQL forms have a `DELETE`: 44 of class 1, and 9 of
the 27 rules of `FORMS_DIFFER` in `tools/eval_reasoners.py`.

Quant1 (`tools/eval_reasoners.py`) has no layer and no guard, and its vote
compares only the triples that a line adds. Over the data of the rules, no
`DELETE` removes a triple, so the vote shows no difference from it. Over a
played world one `DELETE` acts:
`RL-GSN-solution_propagation_false` replaces the `gsn:true true` that
`RL-AUG-revise_issue_challenges_goal` or
`RL-AUG-revise_issue_challenges_solution` set on an issue goal. The SWRL
form keeps both values, and `RL-GSN-challenge_doubt` then puts the target
of the issue in doubt. A run of the audit guards
`RL-AUG-revise_issue_challenges_goal` and
`RL-AUG-revise_issue_challenges_solution`, so there the true value stays out
(`docs/FINDINGS.md`).

The tables below describe the SWRL form alone. A run under `swrl` adds two
things. The rules of class 2 read the pointer `gsnaug:currentReport`. The
runner guards eight rules: a guarded value enters only where the subject
has no value yet. With both, the selected rules of the classes 2 and 3 give
the result of the SPARQL form, except for
`RL-GSN-solution_propagation_true`. Its SPARQL form tests three premises
that SWRL cannot state: each other solution is true, no assumption is false,
and the goal is not defeated. The guard tests only that the goal has no
value. So under `swrl`, a goal with no other value is true when one solution
is true, also when one of these premises fails. `docs/FINDINGS.md` describes
the pointer and the guard.

The mark of the tables is no term of its own. A solution names the parts
that it relies on with `gsn:refersTo`, and the rules read that.

The selected rules:

| Rule | Class | What the SPARQL form says and the SWRL form does not | What a run under `swrl` gets |
|---|---|---|---|
| `RL-AUG-revise_issue_challenges_goal`, `RL-AUG-revise_issue_challenges_solution` | 1 | Nothing. The `NOT EXISTS` prevents a second insert | The same triples |
| `RL-AUG-resolve_issue_defeats_goal`, `RL-AUG-resolve_issue_defeats_solution` | 1 | Nothing. The `DELETE` replaces an old `gsn:defeated` | The same triples, because nothing writes `gsn:defeated false` |
| `RL-AUG-part_inherits_checkable_with` | 1 | Nothing. The `NOT EXISTS` prevents a second insert | The same triples |
| `RL-AUG-failing_report_refutes_solution` | 2 | Only the newest report that is not struck counts. The pointer: one link to the current report of a mechanism over an artefact, which the check sets | Without the pointer, an old failing report keeps the solution false after a new report conforms |
| `RL-AUG-failing_part_report_refutes_solution` | 2 | The same pointer, over a part. A part counts only if the solution names it, or names no part of the artefact. The mark: which parts count for the solution | Without them, an old report of a part, or a part that the solution does not name, makes the solution false |
| `RL-AUG-conforming_report_confirms_solution` | 3 | The pointer of `RL-AUG-failing_report_refutes_solution`. And no current report over any artefact or part of the solution fails | The solution is true when one report conforms, also when another one fails. With `RL-AUG-failing_report_refutes_solution` it then holds true and false |
| `RL-AUG-conforming_part_report_confirms_solution` | 3 | The pointer and the mark of `RL-AUG-failing_part_report_refutes_solution`. And no current report over any artefact or part of the solution fails | As `RL-AUG-conforming_report_confirms_solution`, over the parts |
| `RL-AUG-issue_goal_statement` | 3 | The description becomes the statement only where the goal has no statement | An issue goal with its own words gets the description as a second statement |
| `RL-AUG-issue_goal_context`, `RL-AUG-issue_goal_context_from_solution` | 3 | The contexts are added only where the issue goal has no context | An issue goal with its own context also gets the contexts of its target |
| `RL-GSN-solution_propagation_true` | 3 | No other solution of the goal lacks `gsn:true true`. No assumption of the goal is false. The goal is not defeated | A goal is true when one solution is true. With one true and one false solution it holds true (`RL-GSN-solution_propagation_true`) and false (`RL-GSN-solution_propagation_false`) |
| `RL-GSN-solution_propagation_false` | 1 | Nothing. The `DELETE` replaces an old `gsn:true` | The same triples. The second value on a goal comes from `RL-GSN-solution_propagation_true` |
| `RL-GSN-contradictory_goal_truth` | 1 | Nothing. The `DELETE` replaces an old `gsn:valid` | The same triples, because nothing writes `gsn:valid true` |
| `RL-GSN-challenge_doubt` | 1 | Nothing. The `DELETE` replaces an old `gsn:inDoubt` | The same triples, because nothing writes `gsn:inDoubt false` |
| `RL-GSN-defeated_invalidation` | 1 | Nothing. The `DELETE` replaces an old `gsn:valid` | The same triples |
| `RL-GSN-defeater_declaration` | 1 | Nothing. The `NOT EXISTS` prevents a second insert | The same triples |

`RL-GSN-solution_propagation_true`, `RL-AUG-conforming_report_confirms_solution` and `RL-AUG-conforming_part_report_confirms_solution` have one form: a value is true only if nothing beside it
fails. `RL-GSN-solution_propagation_true` says it of the solutions of a goal, and `RL-AUG-conforming_report_confirms_solution` and `RL-AUG-conforming_part_report_confirms_solution` say it of
the reports of a solution. A decision on `RL-GSN-solution_propagation_true` is a decision on all three.

The rules that the process does not select:

| Rules | Class | What the SPARQL form says and the SWRL form does not |
|---|---|---|
| `RL-AUG-failing_report_invalidates_solution`, `RL-AUG-failing_part_report_invalidates_solution` | 2 | As `RL-AUG-failing_report_refutes_solution` and `RL-AUG-failing_part_report_refutes_solution`, for `gsn:valid` |
| `RL-AUG-conforming_report_validates_solution`, `RL-AUG-conforming_part_report_validates_solution` | 3 | The pointer of `RL-AUG-failing_report_refutes_solution`, and for `RL-AUG-conforming_part_report_validates_solution` the mark of `RL-AUG-failing_part_report_refutes_solution`. And the value is written only where the solution has no `gsn:valid` |
| `RL-GSN-goal_top_flag` | 3 | A goal that an element of another module supports stays a top goal |
| `RL-GSN-goal_top_flag_challenge` | 1 | Nothing. A goal that challenges something is no top goal |
| `RL-GSN-support_relation_creation`, `RL-GSN-context_relation_creation`, `RL-GSN-confidence_relation_creation`, the rules of the group `confidence_relations`, `RL-GSN-challenge_relation_creation` | 3 | A relationship node is made only where the pair has none. The SWRL form makes one for every pair with `swrlx:makeOWLThing`, also beside a node that a box wrote. Its head has no identifier and no `rdf:predicate` |
| `RL-GSN-challenge_chain_invalidation` | 1 | Nothing. It needs `swrlx:makeOWLThing` |
| `RL-GSN-support_closure`, `RL-GSN-module_context_closure`, `RL-GSN-challenge_closure` | 1 | Nothing, with a reasoner that reads the ontology. The SPARQL form walks a chain of links. The SWRL form writes one step, and the ontology declares the property transitive |
| `RL-GSN-module_membership` | 1 | Nothing, with a reasoner that reads the ontology. The SPARQL form takes every subclass of `gsn:GSNElement` |
| `RL-GSN-context_consistency` | 1 | Nothing that SWRL cannot state. The SPARQL form skips a context that is consistent with itself, and the SWRL form does not |
| `RL-GSN-context_inheritance`, `RL-GSN-context_scope`, `RL-GSN-context_scope_inheritance`, `RL-GSN-module_support_propagation`, `RL-GSN-module_context_propagation`, `RL-GSN-cross_module_support`, `RL-GSN-nested_module_membership` | 1 | Nothing. The `NOT EXISTS` prevents a second insert |
| `RL-AUG-uninstantiated_invalid`, `RL-AUG-invalid_support`, `RL-AUG-invalid_context` | 1 | Nothing. The `DELETE` replaces an old `gsn:valid`. An element with `gsn:valid true` keeps that value under SWRL, beside the new `false` |
| `RL-GSN-assumption_invalidation`, `RL-GSN-contextual_relation`, `RL-GSN-evidential_relation`, `RL-GSN-inferential_relation`, `RL-GSN-inferential_relation_goal`, `RL-GSN-mixed_support_invalidation`, `RL-GSN-relation_false_propagation`, `RL-GSN-assumption_false_propagation`, `RL-GSN-final_pattern_invalidation`, `RL-GSN-template_undeveloped_invalidation_a`, `RL-GSN-template_undeveloped_invalidation_b`, `RL-GSN-cross_module_away_support`, `RL-GSN-cross_module_away_context`, `RL-GSN-duplicate_identifier_invalidation`, `RL-GSN-contract_violation_relation`, `RL-GSN-context_contract_invalidation`, `RL-GSN-contract_support_invalidation`, `RL-GSN-away_goal_invalidation`, `RL-GSN-contract_activation`, `RL-GSN-contract_relation_invalidation`, `RL-GSN-substitution_invalidation`, `RL-GSN-public_context_propagation`, `RL-GSN-public_contract_invalidation`, `RL-GSN-duplicate_acp_identifier_invalidation`, `RL-GSN-challenge_defeat`, `RL-GSN-undeveloped_defeat`, `RL-GSN-support_cycle_invalidation`, `RL-GSN-support_cycle_relationship_invalidation`, `RL-GSN-module_context_cycle_invalidation`, `RL-GSN-module_context_cycle_relationship_invalidation`, `RL-GSN-challenge_cycle_invalidation`, `RL-GSN-challenge_cycle_relationship_invalidation`, `RL-GSN-support_doubt_propagation`, `RL-GSN-context_doubt_propagation` | 1 | Nothing. The `DELETE` replaces an old value of the flag |
