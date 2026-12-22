# tools/reasoners: five reasoners behind one interface

This package runs SWRL rules over an RDF graph with a real reasoner. It is
apart from the hub and the runner: it imports nothing from `app/` or
`tools/ac/`. The `swrl` engine of the runner (`tools/ac/rules.py`) imports it
and runs Openllet under the profile `rules`, and the SWRLAPI with Drools
for a rule that Openllet does not run.

## The interface

```python
import sys
sys.path.insert(0, 'tools')
from reasoners import get

result = get('openllet').reason(
    data,                                  # an rdflib graph, a path, or a prepare.Data
    ontology=['vendor/ontogsn/ontology/ontogsn-main.ttl'],
    rules=['Solution Propagation (True)'], # labels, or None for every enabled rule
    unique_names=True)

result.inferred    # an rdflib graph: what the reasoner added
result.rule_triples  # the inferred triples that a rule head can produce
result.consistent  # False for a contradiction, None when the engine does not test it
result.rules       # the labels of the rules that the engine got
result.skipped     # (label, reason) of each rule that the engine cannot run
result.ms          # milliseconds by phase: `warmup`, `pass`, their sum `total`, and the phases
result.notes       # other facts about the pass
```

`reason` is a session with one pass. A session keeps the warm-up apart from
the use:

```python
with get('openllet').open(ontology=[...], rules=[...]) as session:
    session.warmup_ms              # the time of `open`, and `session.warmup` by phase
    first = session.reason(data)   # one pass: the use
    second = session.reason(more_data)
```

`open` does all that depends only on the ontology and the rules: the start
of the JVM, the parse of the ontology, the start of the rule engine, the
compilation of a GraphDB rule set. It does not time the installation (the
fetch of the libraries, the compilation of a bridge). The first result of a
session holds the warm-up in `ms['warmup']`. When an engine stops at a
timeout, the next pass starts it again and holds the new warm-up.

Several passes over data that only grows share one `prepare.Data`. Then each
triple is prepared once: `add` prepares the new triples, and a pass types
what the data uses. The rule loop of the runner does so for the passes of
one box (`Reasoners.run` of `tools/ac/rules.py`):

```python
from reasoners import prepare

data = prepare.Data(graph)             # once: the triples, and what each pass needs of them
first = session.reason(data)
data.add(first.rule_triples)           # the data grows, and add prepares the new triples
second = other_session.reason(data)    # takes the lines that are there already
```

A rule is named by its `rdfs:label`, because the `swrl:Imp` rules of OntoGSN
are blank nodes. A label that no rule has raises a `ReasonerError`. A module
changes neither `data` nor a file of the repository.

| Argument | Of | What it does |
| --- | --- | --- |
| `data` | `reason` | The graph to reason over. It holds no `swrl:Imp`: the rules are in `ontology` |
| `ontology` | `open`, `reason` of a reasoner | The files or graphs with the vocabulary and the `swrl:Imp` rules. Pass every needed file: `owl:imports` is left out, so that no reasoner reads from the network |
| `rules` | the same | The labels of the rules to apply. `None` applies every enabled rule |
| `profile` | the same | `'full'` (the default) gives the engine the ontology as it is. `'rules'` gives it the declarations and the selected rules only. See "Comparable results" |
| `unique_names` | the same | States that all named individuals of the data differ. Under OWL, a rule with a DifferentIndividualsAtom matches only then. GraphDB compares terms and needs no such statement |
| `timeout` | `open`, `reason` | Seconds for the start of the engine, or for the pass. A pass that takes longer raises a `ReasonerTimeout`, and the Java process stops, also the Pellet of owlready2. GraphDB works on after the HTTP call gave up |
| `keep` | `reason` | Keeps the work files and names their folder in `result.notes` |

## Comparable results

The engines do not compute the same thing for the same rules. An OWL
reasoner applies a rule also to facts that follow from the ontology: from a
subclass, a domain, a range or an inverse property. A rule engine matches a
class atom against a stated type only. Three things make the results
comparable.

| What | How | What it gives |
| --- | --- | --- |
| The profile `rules` | `open(..., profile='rules')` keeps the declarations of the ontology and the selected rules, and leaves out every other axiom | A class atom matches a stated type only, in every engine. The brief test with a subclass, a range and an inverse property gives the same 3 rule triples from all five |
| The profile `full` | The default: the ontology as it is | Openllet, owlready2 and HermiT return 12 rule triples for that test, the SWRLAPI and GraphDB 3. This is a second, separate comparison |
| The rule triples | `result.rule_triples`: the inferred triples with a property or a class that a head of the rules that ran can produce | The same question to every engine. `rule_triples_hash` of the record is the same for two engines when they derived the same rule triples. A new node (`swrlx:makeOWLThing`) has another IRI in each engine, so the sum differs for a rule that makes one |

`result.inferred` stays the whole answer of the engine. For Openllet and
HermiT, the whole answer is by default the answer to the questions for the
rule triples: the bridge asks the reasoner only for the classes and the
properties of the rule heads. `get('openllet', ask='all')` asks for every
class and every property of the ontology, for each individual. That is
much slower.

### The agreement with the reference

`python tools/eval_reasoners.py agree` runs each engine over seven small
inputs (the world `n5` at six moments of its play, and the played world `n1`), with the
18 rules that the audit selects. It compares the rule triples with the
reference over the same input, with the rules that the engine ran. The
reference is the SWRLAPI with Drools under the profile `rules` (`REASONER`
of `tools/ac/rules.py`). The result is `agreement.csv`, in a folder
`evaluation/reasoners/<UTC time>-agree/`. `agree` is a part of the pre-check
of the reasoners (`docs/EVALS.md`, "Pre-checks").

What the comparison shows about the engines, and what the package does about it:

| Finding | Engines | What the package does |
| --- | --- | --- |
| An ontology can declare a property `p` as an annotation property and as a data property. A parser of the OWL API then reads `x p "text"` as an annotation, and a rule that reads `p` matches nothing | `swrlapi`, `openllet`, `owlready`, `hermit` | Nothing. OntoGSN declares no property in both ways: `schema:description`, which rule `RL-AUG-issue_goal_statement` reads, is a data property only |
| owlready2 returns a plain literal as an `xsd:string`, and the text of a literal with the escapes of Pellet: an apostrophe with a backslash, and a backtick as `\140`. A stated value then counts as new | `owlready` | The module turns both back (`_unescape`). Java writes the answer in the code page of Windows. So a value with a character that the code page lacks still counts as new, for example a Greek letter or an emoji |
| owlready2 does not read a literal with a line break from the answer of Pellet. It makes terms that are no IRI, and rdflib logs a warning for each | `owlready` | The module leaves these triples out, and a note counts them |
| Next to rule `RL-GSN-contradictory_goal_truth`, HermiT loses every `gsn:true` value that another rule sets. `RL-GSN-contradictory_goal_truth` tests `gsn:true` with two constants in its body. A test rule `lifted(?b, true) -> flag(?b, false)` takes the derived `lifted` values away too, and that is the form of `RL-GSN-defeated_invalidation` | `hermit` | `hermit.py` refuses both forms. Of the 18 rules HermiT runs 14: not `RL-GSN-contradictory_goal_truth`, `RL-GSN-solution_propagation_true`, `RL-GSN-solution_propagation_false` and `RL-GSN-defeated_invalidation`. The cause is the defect of the next row. `hermit.py` keeps the refusals next to the rewrite of that row, so rule set B has 14 rules |
| HermiT 1.4.5.519 loses values when a data property with a constant, for example `gsn:true true`, is in the head of one rule and in the body of another. Which values it loses depends on the order of the rules, and the annotations of a rule change that order. So a change of one annotation can change the rule triples that HermiT gives. For example, the body of `RL-GSN-challenge_doubt` can miss the stated `gsn:true true` of an issue, and the `gsn:inDoubt` of its target is then missing | `hermit` | `hermit.py` gives HermiT each body atom `p(?x, c)` as `p(?x, ?v), {c}(?v)` (see "What each engine does and does not do"). The order of the rules then does not matter |
| The SPARQL twins of the rules delete triples and test "the newest", so they differ from the SWRL forms by design | the baselines of `eval_reasoners.py` | `process/README.md`, "What SWRL can state of each rule", sorts the rules. The records of `eval_reasoners.py` show the sums of both |

### The evaluation

`tools/eval_reasoners.py` measures the engines. It is outside this package,
because it needs the rule ids and the rule engines of the runner.
Its verb `run` is Quant1: the times of the rules. Its verbs `agree`,
`expect` and `agree --vote` are, with the brief test, the pre-check of the
reasoners. The table below holds the rules of the measurement.
`docs/EVALS.md` holds the design and the results.

```bash
python tools/eval_reasoners.py inputs                       # the input graphs and their manifest
python tools/eval_reasoners.py inputs --only-rules          # only the data of the 82 rules, in 1 minute
python tools/eval_reasoners.py inputs --only-worlds         # only the worlds: the graphs at the end of the plays of Quant2
python tools/eval_reasoners.py agree                        # the results against the reference
python tools/eval_reasoners.py expect                       # each of the 82 rules alone, one pass: does it fire?
python tools/eval_reasoners.py run --mode cold,warm  # the times: one record per pass
python tools/eval_reasoners.py run --mode rules             # the times of each of the 82 rules alone
python tools/eval_reasoners.py report <folder>              # the tables, from the files alone
python tools/eval_reasoners.py run --resume <folder>        # go on in a result folder, after a break or with other lines
python tools/eval_reasoners.py status <folder>              # the cells that are done and left, per line
```

| Point | What holds |
| --- | --- |
| The result folder | `evaluation/reasoners/<UTC time>-run/`, tracked by git: `records.jsonl`, `summary.csv`, `inputs.json`, `environment.json`, `phases.json`, and `per_rule.csv` for the mode `rules`. `expect` writes the same files into `<UTC time>-expect/` |
| The lines of the comparison | The five reasoners, `graphdb-load` (GraphDB without rules: the load alone) and `sparql` (the SPARQL twins in Oxigraph, the database of the evaluations) |
| The rule sets | `A`: the 18 rules that the audit selects, for every line but `hermit`. `B`: the 14 of them that HermiT runs, for every line. `all`: the 82 rules of OntoGSN and the Augmentation, where each line runs the rules that its engine can and its records name the others. `common`: the 51 of them that every engine runs |
| The data of the rules | The worlds of the audit make only the 18 rules of the audit fire. So each of the 82 rules has inputs of its own: `rule-<id>-k<N>` holds N witnesses of its body (`witness.py`), for N = 1, 10, 100 and 1000, and `rules-k<N>` holds the data of all rules. One witness makes the rule fire once |
| The mode `rules` | All 82 rules, or those of `--rules`. `--rule-inputs own-k1,own-k100` names the data of each rule itself. The pass with all rules then gets `rules-k<N>`. Another id, for example `world-n10`, is one input for every rule |
| The expected triples | A record of a pass over the data of the rules holds `expected` (the head triples of the witnesses) and `expected_missing` (those that the line did not derive). `report` prints them as a table per rule and line. A new node has another name in each line, so every new node counts as the same node |
| What only the SPARQL twin reads | For the 9 rules that make a node (`RL-GSN-support_relation_creation`, `RL-GSN-context_relation_creation`, `RL-GSN-confidence_relation_creation`, the rules of the group `confidence_relations`, `RL-GSN-challenge_relation_creation` and `RL-GSN-challenge_chain_invalidation`), the twin reads the `schema:identifier` from which it makes the name of the new node (`TWIN_READS` of the tool). A witness holds these triples too, so both forms fire on the same data |
| The improved SWRL forms | The tool gets the ontology from `swrl_sources` of `tools/ac/rules.py`, as the runner does. So a rule with an improved form in `process/ontogsn/` runs in that form. The hub has no such form |
| Individuals that differ | A session with a rule that has a DifferentIndividualsAtom states that all named individuals differ (`unique_names`). 12 of the 82 rules have one, and none of the 18 rules of the audit |
| Warm | One session per engine and input: 2 passes that do not count, then 5 measured passes. The 2 passes are in the file with `measured: false`, because Java is slow until it compiled its hot code. A cell is slow when its first pass takes more than 30 seconds (`SLOW_S` of the tool). A slow cell has 1 pass that does not count and 3 measured passes: a pass of 30 seconds gives Java the time to compile. The rule holds for the modes `warm` and `rules`. Each record of a cell names its passes (`k`, `n`, `slow`), and so does `summary.csv`. `open` of a session is timed once, as `warmup_ms`: the start of the JVM, the parse of the ontology, the first load of the rule engine, the compilation of a GraphDB rule set |
| The order of the cells | One engine at a time. The inputs run from the smallest to the largest, so an engine that fails stops before the larger inputs. A seed shuffles the cells of one input, and each record holds its place in the order. `--order shuffle` shuffles all cells |
| The same input | `inputs.json` names each input with its triples, its individuals and its SHA-256 sum |
| Cold | A new session for one pass. owlready2 is only here |
| An evaluation run in parts | `run --resume <folder>` goes on in a result folder with the options of that folder. It runs the cells that the folder does not hold yet, and a cell in which an evaluation run broke runs again from its first pass. A slow cell is finished with its 4 passes: its first record says that it is slow. `--lines` names the lines of the call, so each line can run in a call of its own, and GraphDB must answer only for its own lines. `--redo error` runs the cells again that ended with that status. The folder gets `run.log`, `progress.json` and `records-replaced.jsonl`. The docstring of the tool says more |
| The timeout | 600 seconds for one pass, the default of the tool |
| A pass that does not finish | A record with the status `timeout` or `error`. The engine then gets a record `skipped` for each input that is as large or larger. At a timeout, the bridge of a Java engine stops the process and its children (`Bridge._kill`): on Windows the `java` of the PATH can be a launcher that starts the JVM as a child |
| The baseline | `sparql` runs in a Python process that holds the triples of the input. A pass loads them into a new Oxigraph store, applies the rules as the runner does, and compares the graph with the input. So its pass is the same work as the pass of an engine of this package |
| The vote | `agree --vote` has no reference. The SWRL engines vote on each rule triple over the data of the rules, and the tool compares `sparql` with the result. The docstring of the tool holds the rules of the vote. A difference of `sparql` in a cell with one of the 27 rules of `FORMS_DIFFER` has the verdict `forms differ`. SWRL cannot delete. Where a SPARQL twin replaces the old value of a flag (`DELETE`, 53 of the 82 twins), a SWRL engine keeps both values. Under `swrl`, the runner does the deletes. It derives the inferred layer again after each box, and it lets the value of a guarded rule in only where the element has none. The tool has no layer and no guard, and the vote compares only the triples that a line adds. Over the data of the rules, no `DELETE` removes a triple (`process/README.md`, "What SWRL can state of each rule") |
| The reasoning phase | The report of the mode `rules` shows the whole pass and the reasoning phase side by side (`reason_ms_median` of `summary.csv` and `per_rule.csv`). `records.REASONING` names the phases of each engine, and "The times" below lists them. The reasoning of GraphDB is its pass less the pass of `graphdb-load` over the same input, so the mode `rules` runs that line once per input. The report marks such a difference with a star when it is smaller than the range of the passes of the two cells (`reason_ms_noise`, `records.below_noise`) |

## The modules

| Name | Module | The engine | How it runs |
| --- | --- | --- | --- |
| `swrlapi` | `swrlapi.py`, `java/SwrlapiBridge.java` | SWRLAPI 2.1.4 with Drools 7.74 | One Java process per session. The axioms of the ontology stay loaded, and each pass creates a new rule engine |
| `openllet` | `openllet.py`, `java/OwlBridge.java` | Openllet 2.6.5 | One Java process per session. The ontology stays loaded, and each pass creates a new reasoner |
| `owlready` | `owlready.py` | owlready2 0.47 with its Pellet 2.3.1 | owlready2 starts one Java process per pass. No engine stays, so each pass of a session is cold |
| `hermit` | `hermit.py`, `java/OwlBridge.java` | HermiT 1.4.5.519 | As Openllet |
| `graphdb` | `graphdb.py` | GraphDB 10.5.0 at `http://127.0.0.1:7200` | HTTP, in the dedicated repository `fincomp_ac_reasoner`. The rule set and the ontology stay for the session |

`owlready` is a candidate that the pre-check of the reasoners rejects. Its
Pellet is an old version of the reasoner that Openllet maintains, and it has
no warm pass. The engine stays in the package.

| Shared file | What it does |
| --- | --- |
| `base.py` | `Reasoner`, `Session`, `Result`, `ReasonerError`, `ReasonerTimeout`: the interface. `write_ntriples` and `read_ntriples` are the files of a pass |
| `prepare.py` | Builds what an engine gets, in two parts: `static` (the ontology and the selected rules, once per session) and `data_part` (the data of one pass). `Data` keeps the prepared data of several passes. `ntriples` and `parse_ntriples` write and read N-Triples without the serializer and the parser of rdflib. The module docstring lists the steps |
| `javabridge.py` | Finds the JDK, lets Maven fetch the libraries, compiles a bridge, and keeps its process for a session (`Bridge`) |
| `_owlapi.py` | The session that Openllet and HermiT share. With `keep_data`, the bridge keeps the data from one pass to the next, and a pass sends only the lines that are new and the lines that left (`_request`). The option is off by default, and the rule engine `swrl` of a play turns it on. `compare` names a file for a test: the bridge then compares its axioms with those of the whole data in each pass |
| `java/Triples.java` | What both bridges share: assertions as N-Triples, the lines of the serve mode, the peak heap |
| `java/<name>/pom.xml` | The library and the version of one Java reasoner |
| `records.py` | Writes the record of each pass to a file, and the summary, the environment and the phases |
| `witness.py` | Makes data that makes a SWRL rule fire: k matches of its body, and the triples that its head gives for them. The module docstring says what each atom and each variable becomes |
| `smoke.py` | The brief test |

## Installation

| Reasoner | What it needs | How to get it |
| --- | --- | --- |
| `swrlapi`, `openllet`, `hermit` | A JDK 11 or newer (`java` and `javac`) on the PATH or in `JAVA_HOME`. Tested with JDK 18 | For example https://adoptium.net |
| The same three | Their libraries, 66 to 77 jars each | Maven fetches them on the first pass, in 1 to 2 minutes each. When `mvn` is not on the PATH, the package downloads Maven 3.9.16 first |
| `owlready` | The package owlready2 and a Java runtime | `pip install owlready2` |
| `graphdb` | A running GraphDB | Start GraphDB Desktop. For another address: `get('graphdb', url=..., user=..., password=...)`. The module creates its repository when it is not there |

The libraries, Maven and the compiled bridges are in `tools/reasoners/.cache/`
(about 110 MB), which git ignores. The environment variable `REASONERS_CACHE`
names another folder. Delete the folder to fetch everything again. A reasoner
that lacks something raises a `ReasonerError` that says what to install.

## The brief test

```bash
python tools/reasoners/smoke.py                       # the small case, all five
python tools/reasoners/smoke.py hermit graphdb        # the small case, two of them
python tools/reasoners/smoke.py --ontogsn --verbose   # also the vendored OntoGSN rules, with times and notes
python tools/reasoners/smoke.py --session             # also three passes in one session
python tools/reasoners/smoke.py --profile             # also the two profiles, over a subclass, a range and an inverse property
python tools/reasoners/smoke.py --literal             # also how GraphDB matches a boolean that is written as "1"
python tools/reasoners/smoke.py --out <folder>        # also write the record files
```

The small case has its own vocabulary, three rules and eight triples.
The case "one constant" always runs too. One rule sets `holds true`, and
another rule tests it. Every engine must give the three results. HermiT also
runs once with the rules as they are (`Hermit(rewrite=False)`). That row must
show the defect, and it does not count as a failure: HermiT with the rules as
they are loses one of the three results.
`--ontogsn` reads the two vendored OntoGSN files with all 82 rules and
applies them to four triples. It reads no audit run and no case of the audit.
`--session` runs the graphs A, B, A in one session and as three one-shot
passes. The session must give the same triples, and a warm pass must be
faster than a one-shot pass.

The brief test is a part of the pre-check of the reasoners. With
`--ontogsn`, each engine gets the 82 rules in one session. The table gives
the rules that it runs and the rules that it skips:

| Reasoner | OntoGSN: rules run | Skipped |
| --- | --- | --- |
| `swrlapi` | 82 | 0 |
| `openllet` | 70 | 12 |
| `owlready` | 73 | 9 |
| `hermit` | 54 | 28 |
| `graphdb` | 82 | 0 |

`openllet` and `owlready` skip the 9 rules with `swrlx:makeOWLThing`.
`openllet` also refuses `RL-GSN-support_cycle_invalidation`, `RL-GSN-module_context_cycle_invalidation` and `RL-GSN-challenge_cycle_invalidation` next to `RL-GSN-support_cycle_relationship_invalidation`, `RL-GSN-module_context_cycle_relationship_invalidation` and `RL-GSN-challenge_cycle_relationship_invalidation`: Openllet
2.6.5 applies an atom with one variable twice, `p(?x, ?x)`, to every pair,
when another rule reads `p` with two variables (`Openllet.refuses`,
`docs/FINDINGS.md`). "What each engine does and does not do" names the
rules that `hermit` skips.

## What each engine does and does not do

These facts come from tests of each engine. A count of rules is a count of
the 82 rules, from `refuses` of the modules and the brief test.

| Engine | Fact | What it means |
| --- | --- | --- |
| SWRLAPI | It reads the `swrl:Imp` triples of the Turtle files: 82 of 82 rules | No conversion of the rules is needed |
| SWRLAPI | It runs `swrlx:makeOWLThing` | It is the only engine that runs the 9 rules as they are written |
| SWRLAPI | Its OWL 2 RL rules can be off (`owl2rl=False`, the default). Then only the SWRL rules add triples | An audit run under SWRL and an audit run under SPARQL can apply the same rules |
| SWRLAPI | It keeps the inferred axioms apart from the asserted ones | The module returns only the inferred ones. That fits the inferred layer of the runner |
| SWRLAPI | A new individual gets an IRI with a random part (`http://www.semanticweb.org/owl/owlapi/turtle##` and a UUID), so a second pass gives another IRI | A caller must not compare the new nodes of two passes by IRI. The same holds for the blank nodes of two GraphDB repositories |
| SWRLAPI | The engine needs 6 to 10 seconds to start with the rules, before it reasons | A session starts the JVM, parses the ontology and loads Drools once. That is the warm-up |
| SWRLAPI | It finds no contradiction | `consistent` is None |
| SWRLAPI | An engine that is created before the data can miss a rule, without an error. An engine numbers the properties and the classes again at each import, and its compiled rules keep the numbers of their creation. In a test with one rule, an engine made before the data gives no triple, and an engine made after it gives the right triples. With all OntoGSN rules the numbers can stay by chance, and both engines then agree | A session of the SWRLAPI builds a new engine in each pass. A test in which both engines agree does not show that one engine can serve many passes |
| SWRLAPI | The creation of an engine takes 1.0 to 1.8 seconds in a warm JVM, also for 36 axioms. The factory imports the axioms once with the OWL 2 RL rules on. Only a second import after `disableAll()` turns them off | A warm pass over 4,588 axioms takes about 2.1 seconds: 1.5 for the engine, 0.5 for the import, 0.05 for the Drools run. A cold pass takes 9 to 14 seconds |
| SWRLAPI | An engine listens to the manager of its ontology and is never released from it | Each pass uses a new ontology manager. The used heap then stays at 30 MB over 12 passes |
| Openllet | It skips the 9 rules with `swrlx:makeOWLThing` | The rules go to `result.skipped` |
| Openllet | It applies the OWL semantics of the ontology too: subclass, domain, range | Under the profile `full`, it derives more rule triples than a rule engine. With `ask='all'`, `inferred` also holds what follows from the ontology alone |
| Openllet | It stops at a contradiction and infers nothing | `consistent` is False |
| owlready2 | Its Pellet 2.3.1 reads the rules from N-Triples and behaves as Openllet | The 9 rules are skipped |
| owlready2 | It returns only the most specific classes of an individual | A superclass is missing from `inferred` |
| owlready2 | It also states of some terms of the ontology that they are an `owl:Thing`, and it returns the class hierarchy | The module leaves out `rdf:type owl:Thing` and every triple whose subject is a class |
| owlready2 | It gives no times by phase | Only `load`, `reason` and `read` are timed |
| owlready2 | It gives its own keyword arguments to `subprocess.run` | The module puts the timeout of a pass there, so Pellet stops after it |
| HermiT | It runs no built-in | The 9 rules are skipped |
| HermiT | It does not apply a rule whose body and head hold the same data property with the same constant, for example `true(?s, true) -> true(?g, true)`. The cause is the defect of the row after the next | 11 more OntoGSN rules are skipped, among them `RL-GSN-solution_propagation_true`, `RL-GSN-support_doubt_propagation`, `RL-GSN-context_doubt_propagation`, `RL-AUG-invalid_support` and `RL-AUG-invalid_context`. `hermit.py` keeps the refusal next to its rewrite of the rules, so rule set B has 14 rules |
| HermiT | Next to a rule that tests a derived data property with one constant and sets a data value with another constant, or that tests it with two constants, HermiT no longer entails the values of that data property. The cause is the defect of the next row | 8 more OntoGSN rules are skipped, `RL-GSN-contradictory_goal_truth` and `RL-GSN-defeated_invalidation` among them: 28 of 82 in all. `hermit.py` keeps this refusal too. See "The agreement with the reference" |
| HermiT | HermiT 1.4.5.519 gives an atom `p(?x, c)` with a literal `c` one internal class for all rules. It states only the direction of the first use (`OWLNormalization.java`, lines 1199, 1210 and 1282). After a first use in a body, a rule head does not entail the value. After a first use in a head, a rule body does not match a stated value. The order of the rules comes from a hash set, and the hash of a rule holds its annotations (line 417). So the text of an annotation decides which values HermiT loses | `hermit.py` gives HermiT each body atom `p(?x, c)` as `p(?x, ?v), {c}(?v)` (`body_constants`). No rule body then uses the internal class, so the order of the rules does not matter. In a test without the refusals, HermiT then runs all 18 rules of the audit. It gives the rule triples of the other engines |
| HermiT | A question for data values returns the stated values only | The bridge tests each value that a rule head can set: one test per individual, property and value |
| HermiT | The tests are narrowed by the rule. The individuals are those of the classes that the rule body states for the subject of the head atom. For a head atom with a variable, the values are the stated values of the body properties that bind the variable, and not every stated literal | The questions file holds fewer test lines. For example, rule `RL-AUG-issue_goal_statement` tests only the values of `schema:description`, on the individuals that are an Issue and a Goal |
| GraphDB | It does not read SWRL. The module translates each rule to the `.pie` format | All 82 rules have a translation. It is a translation, not the SWRL text |
| GraphDB | A head variable that the body does not bind becomes a new blank node. A second load makes no second node for the same match | That is the translation of `swrlx:makeOWLThing` |
| GraphDB | DifferentIndividualsAtom becomes a `Constraint a != b`, which compares terms | No statement that individuals differ is needed |
| GraphDB | It withdraws an inference when its premise is deleted | The runner needs no inferred layer of its own with GraphDB |
| GraphDB | It compiles a rule set in 6 to 20 seconds, once per repository | The dedicated repository keeps the compiled rule sets. The compilation is part of the warm-up of a session. A session with rules that the repository already saw opens in about 1 second |
| GraphDB | Each write to the repository takes about 0.2 to 0.5 seconds, also for one triple | A pass has two writes: the clear of the data of the pass before, and the load. The first pass of a session has no clear |
| GraphDB | The list of all repositories takes 4 seconds here, and the HTTP DELETE of all statements takes 5 seconds | A pass reads only its own repository, and clears it with `DELETE WHERE { ?s ?p ?o }` |
| GraphDB | The rule set holds only the translated rules | No RDFS or OWL rule runs |
| GraphDB | It compares the text of a literal. A rule with the constant `true` matches `"true"^^xsd:boolean` and does not match `"1"^^xsd:boolean` | Every graph of this package holds terms of rdflib, which keeps each true boolean as `"true"`. A graph that reaches GraphDB by another way can hold `"1"`, and the rule then misses it |

## The GraphDB repository

The GraphDB module works in one dedicated repository, `fincomp_ac_reasoner`.
It creates the repository when it is not there.

| Point | What holds |
| --- | --- |
| The content | When a session opens, the module removes all triples and loads the ontology into the named graph `urn:reasoners:ontology`. Each pass replaces the data in the named graph `urn:reasoners:data`. After a pass, the graph and its inferences stay, so that you can look at them in the GraphDB Workbench |
| The rule sets | The repository keeps up to four compiled rule sets of the module by default (their names start with `swrl`). With a fifth, the module removes the older ones |
| The label | "Owned by tools/reasoners: cleared before each reasoning pass. Safe to delete." The module clears or deletes a repository only when it carries this label. It refuses every other repository |
| Another repository | `get('graphdb', repository='another-id')`. Two sessions at the same time need two repositories |
| More rule sets | `get('graphdb', keep=20)` keeps up to 20 compiled rule sets in the repository |
| A load without rules | `get('graphdb', rules=False)` loads each graph under the rule set `empty` of GraphDB. No rule runs, so the time of a pass is the load alone |
| No dedicated repository | `get('graphdb', repository=None)` creates a temporary repository for the session and deletes it at the close. GraphDB then compiles the rule set in every session |
| To remove it | Delete it in the Workbench, or call `get('graphdb').drop('fincomp_ac_reasoner')` |

## The times

`result.ms` holds `pass` (the whole pass), `warmup` (the time of `open`, in
the first result of a session only) and `total` (their sum). `result.warmup`
holds the phases of the warm-up. Each module reports its own phases of a
pass, because the engines do not work in the same phases.
`result.engine_ms` is the part of the pass that waited for the engine.

| Module | Phases of the warm-up | Phases of a pass | What the reasoning time is |
| --- | --- | --- | --- |
| `swrlapi` | `prepare`, `write`, `process` (the whole start, with the next three), `load`, `engine`, `first` | `prepare`, `write`, `parse`, `add`, `engine`, `import`, `reason`, `read`, `read_file`, `diff` | `reason`: the Drools run. `engine` is the creation of the engine of the pass, and is the largest part |
| `openllet`, `hermit` | `prepare`, `write`, `process`, `load`, `first` | `prepare`, `write`, `parse`, `add`, `consistency`, `reason`, `extract`, `remove`, `read`, `diff` | `consistency` plus `reason` plus `extract`. `extract` asks the questions, and the reasoner reasons there too: HermiT derives a data value only in an entailment test of `extract`. So the reasoning time also holds the reading of the answers |
| `owlready` | `prepare` | `prepare`, `load`, `reason`, `read`, `diff` | `reason`: the whole Pellet process, with the start of the JVM |
| `graphdb` | `prepare`, `open`, `clear`, `rules`, `load_ontology` | `prepare`, `clear`, `load_and_reason`, `read`, `diff` | `load_and_reason`: GraphDB infers while it loads, and reports no time apart. `rules` of the warm-up is large only when GraphDB compiles. `eval_reasoners.py` takes the pass less the pass of a load without rules as the reasoning time |

`records.PHASES` says what each phase means, and `records.phases` writes
that as `phases.json`. `records.REASONING` names the phases whose sum is the
reasoning time of an engine, and `records.summary` gives it per cell as
`reason_ms_median`. The engines do not split a pass in the same way, so the
reasoning times of two engines are not the same work. No number of the brief test is a measurement of the
audit: it reasons over 4 to 8 triples.

### The transfer of the data

The time of a pass outside the engine is the transfer: `prepare`, `write`,
`read` (`read_file` of the SWRLAPI) and `diff`. The transfer does not copy
the data into rdflib graphs, and it writes and reads the files itself.

| Phase | What it does |
| --- | --- |
| `prepare` | Reads the data into a `prepare.Data`: a set of triples, their N-Triples lines, and per session what the data uses. Then it types what the data uses. Over a `Data` that an earlier pass prepared, `Data.add` prepares the new triples when the caller adds them, outside the pass. The pass then only types the data again |
| `write` | Writes the lines that `prepare` made, in UTF-8 |
| `read`, `read_file` | Reads the answer of the bridge line by line (`prepare.parse_ntriples`). It keeps the term of each IRI and each literal that it read before |
| `diff` | Takes out what the data and the ontology hold, with sets |

| Point | What holds |
| --- | --- |
| The engine gets the same file | A line of `prepare.term_text` is the line that rdflib writes: the same escapes (backslash, quote, line feed, carriage return), a tab and a character outside ASCII as they are, the type of a literal as it is. The order of the lines is not fixed |
| The runner gets the same triples | A term that `parse_ntriples` reads is the term that rdflib reads: it is made by the same constructors. A text with a line that the reader does not know goes to the parser of rdflib as a whole |
| A blank node | It keeps its label in every file that is written. A label that N-Triples does not allow is written as `nt0x` and the hexadecimal form of its bytes. A blank node of a file that is read is a new blank node, as with rdflib |
| An IRI that rdflib refuses | A space or one of `<>"{}\|^` and the backquote in an IRI is written as `\uXXXX`. rdflib raises an error for such an IRI |
| What is outside the transfer | The Java bridges, their phases and `engine_ms`. The sums of the records (`prepare.digest`) come from the serializer of rdflib |
| GraphDB | `load` sends the lines that `prepare` made, and `change_text` writes the changes with `prepare.ntriples`. Neither uses the serializer of rdflib. The join of the lines is inside `load_and_reason`, and the write of the changes inside `change`. The read of the answer uses the parser of rdflib |
| owlready2 | The file of a pass holds the ontology and the rules, written by `prepare.ntriples`, and the lines of the data that `prepare` made |
| The records of `eval_reasoners.py` | `ms_prepare`, `ms_write`, `ms_read`, `ms_read_file` and `ms_diff` of a record are the transfer. `python_ms` is `pass_ms` less `engine_ms`, so it holds the transfer. A pass of the tool gets a graph and not a `Data`, so each of its passes prepares the whole data |

## The record of a pass and the result files

`result.record(**protocol)` gives one pass as one flat dictionary. The keys
are in `base.FIELDS`. A caller adds what only it knows, for example `mode`,
`input` and `input_hash`. `records.py` writes the records to files and reads
them again.

```python
from reasoners import get, records

with records.Writer(folder) as out:
    result, record = records.run_pass('openllet', lambda: get('openllet').reason(data, ontology=files),
                                      mode='cold', input='my graph')
    out.write(record)
records.environment(folder)
records.phases(folder)
records.summarize(folder)
```

| File of the folder | What it holds |
| --- | --- |
| `records.jsonl` | One JSON line per pass. The writer flushes after each line. The first record of a session holds `warmup_ms` and one `warmup_ms_<phase>` per phase of the warm-up |
| `summary.csv` | One row per reasoner, profile, rule set, mode and input: the passes of the cell (`k`, `n`, `slow`), the count, the median, the minimum and the maximum of the measured passes, and the passes that did not finish |
| `environment.json` | The machine, the versions of Java, GraphDB and the libraries, the git commit, the number of changed files outside the result folders (`null` without git), the options of the evaluation run |
| `phases.json` | What each time of a record means, by engine |

| Group of fields | Fields |
| --- | --- |
| What ran | `schema_version`, `reasoner`, `engine_version`, `profile`, `owl2rl`, `unique_names`, `data_values`, `rule_set`, `rules_run`, `rules_skipped`, `rules_hash` |
| Where in the protocol | `mode`, `session`, `pass`, `measured`, `order`, `k`, `n`, `timeout_s`, `slow` (only from `eval_reasoners.py`, in the modes `warm` and `rules`: the first pass of the cell took more than 30 seconds, and `k` and `n` are then 1 and 3) |
| The input and the output | `input`, `ontology_hash`, `input_hash`, `triples_in`, `individuals`, `entailed`, `rule_triples`, `new_triples`, `rule_triples_hash`, `expected`, `expected_missing` (the last two only from `eval_reasoners.py`, for an input with the data of the rules) |
| The outcome | `status` (`ok`, `inconsistent`, `timeout`, `error`), `consistent`, `error` |
| The times | `warmup_ms`, `pass_ms`, `python_ms`, `engine_ms`, one `ms_<phase>` per phase, `tests`, `peak_heap_mb` |

`records.run_pass` turns a `ReasonerError` or a timeout into a record with
the status and the error text, so a pass that does not finish is a result.
`python tools/reasoners/smoke.py --out <folder>` writes the four files for the
brief test and reads them back.

## What the preparation changes

An OWL reasoner does not take a graph as it is. `prepare.py` makes these
changes to a copy, and `result.notes` reports each of them. "Each pass"
means that the change holds for the data of each pass. Over a `prepare.Data`,
the work is done once for a triple, and not once per pass.

| Change | When | Why | Which modules |
| --- | --- | --- | --- |
| Removes the rules that are not selected, are disabled, or that the engine cannot run | `open` | So that every engine gets the same rules, and none fails on a built-in | all |
| Leaves out `owl:imports` | `open`, each pass | No read from the network | all |
| Gives each blank node of the data an IRI, and turns it back in the result | each pass | An OWL reasoner applies a rule to named individuals only. GraphDB gives a blank node a new label | all |
| Declares the classes, properties and individuals that the data uses. It repeats a declaration of the ontology | each pass | An OWL reasoner ignores a triple whose property it does not know, and a bridge reads the data file alone | all but `graphdb` |
| Declares a property of the RDF namespace too, when a selected rule names it: `rdf:subject` and `rdf:object` of a reified relationship | each pass | Without the declaration, a parser of the OWL API drops these triples, and the 21 OntoGSN rules that read them match nothing in the SWRLAPI, Openllet and HermiT. No rule of the audit reads them | all but `graphdb` |
| States that the named individuals differ, on request | each pass | See `unique_names` | all but `graphdb` |
| Gives each body atom `p(?x, c)` with a literal `c` as `p(?x, ?v), {c}(?v)`, with a new variable `?v`. `hermit.py` makes this change, after `prepare.py` | `open` | HermiT 1.4.5.519 loses values when a constant is in the head of one rule and in the body of another (see "What each engine does and does not do") | `hermit` |

## How to add a reasoner

1. Write a module with a subclass of `Reasoner`. Set `name`, and implement
   `builtin`, `check` and `_pass`. For an engine that stays between passes,
   also implement `_install`, `_open`, `_alive` and `_close`. For an engine
   that starts again in each pass, set `stays = False`.
2. For a Java library, add `java/<name>/pom.xml`. A reasoner with the
   OWLReasoner interface of the OWL API needs no Java code: write a subclass
   of `_owlapi.OwlapiReasoner` with the class name of its factory.
3. Add the name to `_MODULES` in `__init__.py`.
4. Run `python tools/reasoners/smoke.py <name> --ontogsn --verbose`.
