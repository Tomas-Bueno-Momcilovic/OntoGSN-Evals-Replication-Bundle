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
of GraphDB, so a run without them is shorter. Section 5 says what `--graphdb` needs. On Linux and
macOS, turn off the sleep of the machine first.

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
| 3. Run each evaluation | Also a quiet machine with 16 GB of memory. GraphDB 10.5.0 is necessary only for the lines of GraphDB. The bundle cannot ship it: with `--graphdb`, the tool downloads it from Ontotext (section 5) |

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

### Each number and its command

`docs/EVALS.md`, section 4, holds the numbers of the evaluations. This table names, for each part of
that section, the result folder and the command that made it. `<folder>` is the path of the result
folder. The commands are those of `state.json`, and the log of a call is `<call>.log` beside it.

| Section, and its numbers | Call | Result folder or record | Command |
| --- | --- | --- | --- |
| 4.1, the rules that each reasoner takes in one set | `5a` | The log | `python tools/reasoners/smoke.py --ontogsn --verbose` |
| 4.1, each rule alone | `5b` | `reasoners/20261213T200011Z-expect` | `python tools/eval_reasoners.py expect` |
| 4.1, the vote | `5c` | `vote.csv` of `reasoners/20261213T201808Z-vote`, and the log | `python tools/eval_reasoners.py agree --vote --only-together` |
| 4.1, the rule triples over six states of `n5` | `5d` | `agreement.csv` of `reasoners/20261213T202013Z-agree`, and the log | `python tools/eval_reasoners.py agree` |
| 4.2, the same graph in each store | `6a` | The log | `python tools/eval_databases.py check` |
| 4.2, the time of a play, `n1` to `n10` | `6b` | `databases/20261213T203544Z-run` | `python tools/eval_databases.py run --out <folder>` |
| 4.2, the time of a play, `n20` | `6c` | `databases/20261213T222420Z-run` | `python tools/eval_databases.py run --stores oxigraph --worlds n20 --out <folder>` |
| 4.3, Qual1 | `3a` | `docs/cq-gsn-proof.json` | `python tools/eval_catalog.py proof` |
| 4.3, Qual2 | `3c` | `docs/cq-audit-proof.json` | `python tools/gen_cq_audit.py --proof` |
| 4.3, Qual3 | `3e` | `docs/cq-cia-proof.json` | `python tools/gen_cq_cia.py --proof` |
| 4.4, each rule alone, and all rules in one pass | `8a` | `reasoners/20261213T231632Z-run` | `python tools/eval_reasoners.py run --mode rules --profiles rules --lines sparql,openllet,swrlapi,graphdb,graphdb-load --out <folder>` |
| 4.4, the same for HermiT | `10d` | The same folder | `python tools/eval_reasoners.py run --resume <folder> --lines hermit` |
| 4.4, the rule sets `A` and `B` over the worlds | `10c` | `reasoners/20261219T185851Z-run` | `python tools/eval_reasoners.py run --mode warm --lines swrlapi,openllet,graphdb,graphdb-load,sparql --profiles rules --rule-sets A,B --inputs world-n1,world-n5,world-n10,world-n20,world-worst --out <folder>` |
| 4.4, the rule set `B` for HermiT | `10e` | The same folder | `python tools/eval_reasoners.py run --resume <folder> --lines hermit` |
| 4.4, the reads and the writes of the catalog | `8b` | `reasoners/20261219T180932Z-catalog` | `python tools/eval_catalog.py run --out <folder>` |
| 4.5, `n1` to `n20` | `7a` | `audit/20261213T222733Z-run` | `python tools/eval_audit.py run --out <folder>` |
| 4.5, `worst` | `7d` | `audit/20261214T055735Z-run` | `python tools/eval_audit.py run --worlds worst --repeat 1 --limit 2400 --out <folder>` |
| 4.6, the times and the impact | `9h` | `cia/20261219T194113Z-run` | `python tools/eval_cia.py run --out <folder>` |
| 4.6, the rules that carry a change | `9i` | `cia/20261220T025737Z-run` | `python tools/eval_cia.py run --versions sparql --repeat 1 --counts --out <folder>` |
| 4.7, the cells that did not end | `8a`, `10c` to `10e`, `9h` | The folders of these calls | The commands of these calls |

### The figures and the tables of the paper

Two tools make the figures of the evaluations and the tables of the supplement. Each one takes a few
seconds, and it starts no evaluation. Give each one a folder with `-o`: without it, the tool writes
into a folder beside the bundle.

```bash
python tools/plot_paper.py -o <folder>
python tools/tables_paper.py -o <folder>
```

| File | Where the paper shows it | What it reads |
| --- | --- | --- |
| `fincomp_eval_time_by_size.png` | The article | The rule set `A` over the worlds, both folders of Quant2, and the three series of Quant3 |
| `fincomp_eval1_rules_by_k.png`, `fincomp_eval1_common_rules_by_k.png` | The supplement | Quant1: the rules over the rule data |
| `fincomp_eval3_cia_by_changes.png` | The supplement | The three series of Quant3, over the world `n10` |
| `supp_competency_questions.tex`, `supp_operations.tex`, `supp_swrl_rules.tex` | The supplement | `vendor/ontogsn/`, `registry.csv` and `docs/CQ-AUDIT.md` |

`tools/plot_paper.py` also draws figures that the paper does not show.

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
differs between the shipped passes too, and the comparison leaves it out for these cells.

## 5. Level 3: run each evaluation

`docs/EVALS.md`, section 3, holds the commands of each step in their order, with the time of each
one. `python tools/eval_all.py run --new` starts steps 1 to 10 in a run of its own. Without
`--new`, the tool goes on in the newest run that did not end. `python replicate.py all`
gives the option itself. On the machine of the evaluation runs,
these calls took about 34 hours without HermiT. The play of `worst` in step 7 took 12.5 hours of
them, and step 9 took 12 hours. The two calls of HermiT took 6.4 hours more.

The tools record the commit of the repository in each result folder, and `eval_all.py` makes a
commit of its own in step 4. So run level 3 in a clone of the bundle.

### The lines of GraphDB

Level 3 runs the lines of GraphDB only with the option `--graphdb`:

```bash
python replicate.py all --graphdb --accept-graphdb-license
```

The evaluation runs used the free edition of GraphDB 10.5.0. GraphDB is software of Ontotext, and
the bundle does not ship it.

| Topic | What the tool does, and what you do |
| --- | --- |
| The download | If a GraphDB answers at `http://127.0.0.1:7200`, the tool takes it. If none answers, the tool downloads the server of GraphDB 10.5.0 into `.graphdb/`, about 270 MB, and compares the SHA-256 of the archive. The archive comes from the Maven repository of Ontotext: `GRAPHDB_ARCHIVE` of `replicate.py` holds the address |
| The license | The free edition needs no license file. The use of GraphDB is the acceptance of the license agreement of Ontotext. After the download, the agreement is in `.graphdb/graphdb-10.5.0/doc/ONTOTEXT_LICENSE_AGREEMENT.txt`. Read it. The option `--accept-graphdb-license` says that you accept it, and the tool starts no server without it. `python replicate.py install --graphdb` only downloads the server, so that you can read the agreement first |
| Java | The server runs on the JDK that the tools use: Java 11 or newer. You install no second JDK |
| The repositories | The tools create their repositories in GraphDB themselves. You set up nothing |
| The start and the end | The tool starts the server before the calls of level 3, and the output of the server goes to `.graphdb/server.log`. Step 9 runs with GraphDB closed. So the tool ends the server before step 9, and at the end of level 3. On Windows, it ends the server by force |
| The memory | The server gets no heap option. It starts with 1 GB, and Java sets the limit: a quarter of the memory of the machine. GraphDB Desktop had the same two values in the evaluation runs |
| Your own GraphDB | Start it before the command. The tool does not end a GraphDB that it did not start. The run then stops before step 9: close GraphDB, and give the same command again |

The evaluation runs used GraphDB Desktop 10.5.0, which brings Java 17.0.9. The server of the
archive is the same version of GraphDB, and it runs on the JDK of the machine. An exact value does
not depend on that difference. A time can.

## 6. The limits of this version

| Limit | Detail |
| --- | --- |
| 78 cells of Quant3 do not end | Under the version `swrl` with the rule setting `all`, the SWRLAPI fills its heap of 8 GB in each of the 39 cells over `n20`, and Openllet has a `StackOverflowError` in each of the 39 cells over `worst`. Each `sparql` cell ends. These cells are results. A call that holds one ends with the exit code 1 |
| The calls ran at four commits | `state.json` names the commit of each call. Between these commits, only `tools/eval_all.py`, `tools/eval_audit.py`, documents, the records of the three proofs and two manifests of inputs changed. The folder of the play of `worst` names the commit of its first start, and the play went on at a later commit |
| Two logs differ from their first form | In `7c.log` and `7d.log`, `<hub>` stands for the folder of the repository and `<home>` for the home folder of the user. `PACKAGE.json` names both files |
| The proof of Qual1 can differ in one number | The read `RQ-GSN-goals_resting_on_artefact` takes the first artefact in use by its ID, and a play gives each artefact a random ID. The count of its rows is 4 in most runs, and it was 1 in one run of `python replicate.py n1`. Level 2 then prints `FAILED` for Qual1, and a second run passes. The pick is `artefact_in_use` in `evaluation/reasoners/catalog-values.json` |
| The hash of the input of a world can differ | The call `10c` takes the graphs that the plays of `n1` to `n20` leave in step 7, and each play gives random IDs. After new plays, `input_hash` differs in the 36 cells of `10c` over these four worlds. `python replicate.py compare` then prints `differ` for each one, and it ends with the exit code 1. On the second machine, each other exact value of these cells was the same |
| The server of GraphDB is tested on Windows only | Level 3 used the server that the tool downloads on a second machine with Windows. The calls of steps 5, 6 and 8 that use GraphDB passed there. No test ran on Linux or macOS |
| The test on a second machine leaves out three calls | Levels 1 and 2 passed on a second machine with Windows. Level 3 ran there from the bundle, without the play of `worst` (`7d`) and the two calls of HermiT (`10d` and `10e`). The calls `9f`, `9g` and `9h` ended with the exit code 1, as in the evaluation runs. Of 3920 cells, 3883 have the same exact values. The other 37 are the 36 cells of `10c` and one cell of the read `RQ-GSN-goals_resting_on_artefact` over `n20`, and the rows above explain both. No call ran on Linux or macOS |

## 7. Citation and license

`CITATION.cff` holds the citation of the bundle. Zenodo holds the archive of version 1.0.0, with the DOI
[10.5281/zenodo.25764647](https://doi.org/10.5281/zenodo.25764647).

`LICENSE` holds the license of the bundle: the Apache License, Version 2.0. The copy of OntoGSN in
`vendor/ontogsn/` keeps its own license, Creative Commons Attribution 4.0 International, in
`vendor/ontogsn/LICENSE`. The README there names the revision of the copy.
