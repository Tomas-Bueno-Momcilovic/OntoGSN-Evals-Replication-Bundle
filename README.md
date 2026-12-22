# OntoGSN evaluations: replication bundle

This bundle holds the evaluations of the OntoGSN framework: the tools, the inputs, and the results
of the evaluation runs. The evaluations cover three areas: GSN operations, software audits and
change impact analysis. `docs/EVALS.md` holds their design, and it names each step that this guide
uses.

The code and the documents call the runner of the audit process, with its CLI `hub.py`, "the hub".

One command installs what the bundle needs and runs the three levels of this guide, one after the
other. Give it from the root of a clone of the bundle:

```bash
python replicate.py all
```

The command needs Python, git and a network, and nobody at the machine. It makes a virtual
environment in `.venv/` with the Python packages. If the machine has no JDK 11 or newer, it gets
the JDK 18 of Eclipse Temurin into `.jdk/`. It writes each line also into `replicated/all.log`.
After a break, the same command goes on, and a level that passed does not run again.

| Command | What runs | Time on the machine of the evaluation runs |
| --- | --- | --- |
| `python replicate.py all --level 2` | The installation, level 1 and level 2 | About 45 minutes |
| `python replicate.py all --to 10c` | Also level 3 up to the call `10c`: each evaluation but the change impact analysis | About 11 hours |
| `python replicate.py all` | Also the change impact analysis | About 23 hours |

Level 3 leaves out the lines of GraphDB, the play of the world `worst` and the two calls of HermiT.
The options `--graphdb`, `--worst` and `--hermit` add them. The times are from a run with the lines
of GraphDB, so a run without them is shorter. On Linux and macOS, turn off the sleep of the machine
first.

## 1. What you can compare

A time depends on the machine. A derived triple does not. So the bundle has two kinds of result.

| Kind | Results | How to compare |
| --- | --- | --- |
| Exact | The rules that each reasoner runs and skips. The expected triples that a line misses. The hashes of the rule triples, of the inputs, of the worlds and of the impact of a change. The answers of the reads. Whether two stores, or the two versions of the audit, end with the same graph. The cells that do not end, with the error of the reasoner | Equal, value by value. `python replicate.py compare` does it |
| Similar | Each time in milliseconds, and the plots | The same order of the lines and the same shape of the curves. The numbers differ on another machine |

The evaluation runs are from one laptop: Windows 11, an Intel Core i7-1165G7 with 8 logical CPUs,
15.7 GB of memory, Python 3.12.2 and Java 18.0.2.1. No tool ran on Linux or macOS.

## 2. Requirements

| Level | What you need |
| --- | --- |
| 1. Read and check the results | Python 3.12, and the packages of `requirements-lock.txt`. A JDK is not necessary |
| 2. Run a reduced evaluation | Also a JDK 11 or newer, and a network for the first use: the reasoner modules get their Java libraries from Maven Central |
| 3. Run each evaluation | Also a quiet machine with 16 GB of memory. GraphDB 10.5.0 is necessary only for the lines of GraphDB. Download it from Ontotext: the bundle cannot ship it |

Install the packages from the root of the bundle:

```bash
pip install -r requirements-lock.txt
```

`requirements-lock.txt` holds the exact versions of the evaluation runs. `requirements.txt` holds
the floor of each package, for an installation with newer versions.

`evaluation/libraries.json` names each Java library of the evaluation runs, with its size and its
SHA-256. After the first use, the libraries are in `tools/reasoners/.cache/lib/`, and you can
compare them with that file.

## 3. Level 1: read and check the results

```bash
python replicate.py check
```

The command takes about 4 minutes. It unpacks the three archives of the inputs, and it runs the
self-tests, the checks of the three qualitative evaluations, the checks of the inputs against their
manifests, and the report of each result folder. It prints one line for each call.

If the machine has a JDK, the self-test of the runner also tests the rules under SWRL. For these
tests, it gets the Java libraries of two reasoner modules from Maven Central at the first use.
Without a JDK, the self-test leaves these tests out, and it passes.

To read the numbers of one evaluation, run its report from the root of the bundle. A report reads
a result folder and writes nothing.

| Evaluation | Result folder under `evaluation/` | Command |
| --- | --- | --- |
| Pre-check of the reasoners: each rule alone | `reasoners/20261213T200011Z-expect` | `python tools/eval_reasoners.py report <folder>` |
| Pre-check of the reasoners: the vote | `reasoners/20261213T201808Z-vote` | `python tools/eval_reasoners.py report <folder>` |
| Pre-check of the reasoners: the agreement | `reasoners/20261213T202013Z-agree` | `python tools/eval_reasoners.py report <folder>` |
| Pre-check of the databases | `databases/20261213T203544Z-run`, and `databases/20261213T222420Z-run` for `n20` on Oxigraph | `python tools/eval_databases.py report <folder>` |
| Quant1: the rules over the rule data | `reasoners/20261213T231632Z-run` | `python tools/eval_reasoners.py report <folder>` |
| Quant1: the reads and the writes | `reasoners/20261219T180932Z-catalog` | `python tools/eval_catalog.py report <folder>` |
| Quant1: the rules of the audit over the worlds | `reasoners/20261219T185851Z-run` | `python tools/eval_reasoners.py report <folder>` |
| Quant2: the plays of `n1` to `n20` | `audit/20261213T222733Z-run` | `python tools/eval_audit.py report <folder>` |
| Quant2: the play of `worst` | `audit/20261214T055735Z-run` | `python tools/eval_audit.py report <folder>` |
| Quant3: the three series | `cia/20261219T194113Z-run` | `python tools/eval_cia.py report <folder>` |
| Quant3: the diagnostic pass | `cia/20261220T025737Z-run` | `python tools/eval_cia.py report <folder>` |

All these folders are the results of one evaluation, which one command started:
`python tools/eval_all.py run`. `all/20261213T193516Z-run` holds its record: `state.json` names each
call with its command, its commit and its times, and each call has a log. Each result folder has an
`environment.json` with the machine, the versions and the options of its calls.

The qualitative evaluations are three documents, each with the record of its proof.

| Evaluation | Document | The record of the proof |
| --- | --- | --- |
| Qual1: GSN operations | `docs/CQ-GSN.md` | `docs/cq-gsn-proof.json` |
| Qual2: software audits | `docs/CQ-AUDIT.md` | `docs/cq-audit-proof.json` |
| Qual3: change impact analysis | `docs/CQ-CIA.md` | `docs/cq-cia-proof.json` |

## 4. Level 2: run a reduced evaluation

```bash
python replicate.py n1
```

The command takes about 40 minutes. It runs each evaluation in a small form and writes the results
into `replicated/`. Then it compares each exact value with the shipped results, and it prints the
cells that differ. Each part has one pass, so a time of `replicated/` is no measurement.

| Part | What it runs | Shipped results that it compares with |
| --- | --- | --- |
| `worlds` | The generator makes the domain ontology and the world `n1` a second time | The manifest `evaluation/databases/worlds/worlds.json` |
| `qual` | The proofs of Qual1, Qual2 and Qual3, which play the world `n10` | The three documents and the records of their proofs keep their bytes |
| `rules` | Each of the 82 rules alone over its data with one match, and all rules in one pass, on the lines `sparql`, `openllet`, `swrlapi` and `hermit` | The pre-check of the reasoners, and Quant1 over the rule data |
| `sizes` | The rules of the audit over the world `n1` | Quant1 over the worlds |
| `catalog` | Each read and each write of OntoGSN over the world `n1` | Quant1, the reads and the writes |
| `audit` | One play of the world `n1` under each version of the audit | Quant2 |
| `cia` | Each scenario of the change impact analysis over the world `n1` | Quant3 |
| `databases` | One play of the world `n1` on rdflib and on Oxigraph | The pre-check of the databases |

`python replicate.py n1 --only audit,cia` runs only some parts. `python replicate.py compare`
compares the folders of `replicated/` again.

One value is not exact in 10 cells of the part `rules`. Nine rules make a node with the built-in
`swrlx:makeOWLThing`, and the SWRLAPI gives such a node a random name in each pass
(`docs/FINDINGS.md`, "Defects of the engines"). So the hash of the rule triples of these rules
differs between the shipped passes too, and the comparison leaves it out for these cells. The part
`rules` also prints one cell without a shipped cell: HermiT with all rules in one pass.

## 5. Level 3: run each evaluation

`docs/EVALS.md`, section 3, holds the commands of each step in their order, with the time of each
one. `python tools/eval_all.py run --new` starts steps 1 to 10 in a run of its own. Without
`--new`, the tool goes on in the shipped run, which waits for HermiT. `python replicate.py all`
gives the option itself. On the machine of the evaluation runs,
these calls took about 34 hours without HermiT. The play of `worst` in step 7 took 12.5 hours of
them, and step 9 took 12 hours.

The tools record the commit of the repository in each result folder, and `eval_all.py` makes a
commit of its own in step 4. So run level 3 in a clone of the bundle.

## 6. The limits of this version

| Limit | Detail |
| --- | --- |
| HermiT is missing from two result folders | The lines of HermiT in `reasoners/20261213T231632Z-run` and in `reasoners/20261219T185851Z-run` did not run yet. The pre-check of the reasoners holds HermiT |
| `docs/EVALS.md` holds no results yet | Its section 4 is empty, and its section 2 describes the state before the evaluation runs. The numbers are in the result folders |
| 78 cells of Quant3 do not end | Under the version `swrl` with the rule setting `all`, the SWRLAPI fills its heap of 8 GB in each of the 39 cells over `n20`, and Openllet has a `StackOverflowError` in each of the 39 cells over `worst`. Each `sparql` cell ends. These cells are results. A call that holds one ends with the exit code 1 |
| The calls ran at four commits | `state.json` names the commit of each call. Between these commits, only `tools/eval_all.py`, `tools/eval_audit.py`, documents, the records of the three proofs and two manifests of inputs changed. The folder of the play of `worst` names the commit of its first start, and the play went on at a later commit |
| Two logs differ from their first form | In `7c.log` and `7d.log`, `<hub>` stands for the folder of the repository and `<home>` for the home folder of the user. `PACKAGE.json` names both files |
| The two tools of the paper stop | `tools/plot_paper.py` draws the figures of the paper, and `tools/tables_paper.py` writes the tables of its supplement. Until step 11 of `docs/EVALS.md`, the first one names no result folder, and the second one expects the counts of an earlier revision of OntoGSN. So each one ends with a message and the exit code 1. Give each one a folder with `-o`: without it, the tool writes into a folder beside the bundle. The plot tool of each evaluation (`tools/plot_reasoners.py`, `tools/plot_databases.py`, `tools/plot_audit.py`, `tools/plot_cia.py`) works |
| Level 3 is not tested from the bundle | Levels 1 and 2 pass in the bundle on the machine of the evaluation runs, and level 1 passes in a new clone there. The installation of `python replicate.py all` is tested on Windows only. No call ran on a second machine |

## 7. License

`LICENSE` holds the license of the bundle: Creative Commons Attribution 4.0 International, the
license of OntoGSN. `vendor/ontogsn/` holds a copy of OntoGSN, and its README names the revision.
