# The pre-check of the databases

This folder holds the results of the pre-check of the databases: the same
plays of the auditing process on rdflib, Oxigraph and GraphDB, with the times
of the queries. The question is which database the evaluations use.
`docs/EVALS.md`, "Pre-checks", holds the design.

An evaluation run writes one result folder, `<UTC time>-run/`.

| Result folder | What it holds |
| --- | --- |
| `20261213T203544Z-run/` | One play of `n1`, `n5` and `n10` on each store |
| `20261213T222420Z-run/` | One play of `n20` on Oxigraph |

`docs/EVALS.md`, section 4.2, holds the results.

The tool is `tools/eval_databases.py`, and the stores are in
`tools/ac/stores.py`.

## Before an evaluation run

1. Start GraphDB. It must answer at http://127.0.0.1:7200, or at the address
   that `hub.json` names under `stores.graphdb`.
2. Make sure that pyoxigraph is installed: `pip install pyoxigraph`.
3. Close other heavy programs. The evaluation run measures times.
4. Do not edit the code under `tools/` while the evaluation run goes.

## The commands

| Command | What it does |
| --- | --- |
| `python tools/eval_databases.py worlds` | Writes the worlds under `worlds/`, tests their reads, and writes `worlds/worlds.json`. The world `worst` takes a few minutes, and each other world a few seconds |
| `python tools/eval_databases.py check` | Plays the world `n1` once per store and says whether every store ends with the same graph. It writes no result. It takes about 2 minutes |
| `python tools/eval_databases.py run` | Plays each world on each store, and writes a result folder |
| `python tools/eval_databases.py report <folder>` | Prints the tables of a result folder. It starts no store |
| `python tools/eval_databases.py clean` | Deletes the GraphDB repositories that a stopped evaluation run left behind |

`run` takes `--stores`, `--worlds`, `--repeat`, `--limit` (minutes for one
play), `--out` and `--verbose`. The first store of `--stores` is the
reference of the graphs. A store takes options after a `+`:

| Store | What it runs |
| --- | --- |
| `rdflib` | rdflib 7.6.0 as the runner uses it: the greedy join order, and each query as written |
| `rdflib+plain` | rdflib with its own join order. Use it on the small worlds to measure what the greedy order gives |
| `rdflib+split` | rdflib with a write of a box as two CONSTRUCT reads and one change of the data |
| `oxigraph` | Oxigraph in memory, through pyoxigraph. Each query as written |
| `graphdb` | GraphDB over HTTP, in a repository that the store creates and deletes. Each query as written |
| `oxigraph+split`, `graphdb+split` | A write of a box as two CONSTRUCT reads and one change of the data, as `rdflib+split` |
| `oxigraph+stage` | A write of a box with its INSERT template in a staging graph, and a move of the staged triples into the graph of the audit run. It is an option. `hub.json` names `oxigraph`, because the staged copies stay in the memory of Oxigraph and slow the later queries. The pre-check does not run it: rdflib and GraphDB have no staged form, so the stores would not run the same form of a write |

The store `rdflib` needs rdflib 7.3.0 or newer, and refuses an older one:
an older rdflib writes while it still evaluates the WHERE clause, and gives
another graph. `rdflib+split` is right on every version.

## The dataset

Each world is the scope of one domain ontology under the criteria of the
world. The docstring of `tools/gen_world.py` defines both words, and its
`WORLDS` holds the sizes of each criteria. `worlds` writes the domain ontology to
`worlds/domain/`, with the criteria of each world, and each world to
`worlds/<world>/`.

| World | Call of `tools/gen_world.py` | Software products, controls, combinations | Issues | In an evaluation run by default |
| --- | --- | --- | ---: | --- |
| `n1` | `--world n1 --seed 1` | 1, 1, 1 | 3 | Yes |
| `n5` | `--world n5 --seed 1` | 5, 5, 5 | 5 | Yes |
| `n10` | `--world n10 --seed 1` | 10, 10, 10 | 15 | Yes |
| `n20` | `--world n20 --seed 1` | 20, 20, 20 | 30 | No |
| `worst` | `--world worst --seed 1` | 20, 20, 400 | 50 | No |

The same seed gives the same domain ontology and the same worlds. So git
tracks `worlds/worlds.json` and not the worlds. An evaluation run refuses a
world whose files are not the ones of the manifest.

One rule gives each other count of a world: one regulation with 2
requirements for each control, one mechanism for each evidence type and one
for each software product, one owner and one developer for each software
product, 2 compliance officers and 2 auditors, and one script for each
software product. Each world has questions with answers and findings with
resolutions, by its size: 4 and 1 in `n1`, 6 and 2 in `n5`, 12 and 4 in
`n10`, 24 and 8 in `n20`, and 36 and 12 in `worst`. From `n5` on, a world
also has findings that a role refuses to resolve, and evidence files that
no person can produce: 2 and 1 in `n5`, 3 and 1 in `n10`, 6 and 2 in `n20`,
and 9 and 2 in `worst`. A play of such a world takes the two fail ends of
the process. `n1` has one control, and a control that fails for missing
evidence gets no compliance check. So `n1` holds neither. Each world has the three
kinds of issue, and each world is a part of the next one. `python
tools/gen_world.py --check` tests these rules.

The world `worst` has the size of the biggest recorded RSC audit:
20 software products, 20 controls on every product, 3 evidence files for
each control claim and 50 issues. 16 of the 50 issues are claim issues.
Each of them adds one evidence file, which the play delivers in the second
round. So the world has 1,216 evidence files, and 16 control claims have 4.
`docs/FINDINGS.md`, "The data", holds its size and its time. Only Quant2 plays it, and
only when a call names it (`python tools/eval_audit.py run --worlds worst`).
The pre-check of the databases does not play it. Like each other world, it is an RSC audit:
it has the load and play reads of `world/process/` and the process of the hub.

## What a cell is

A cell is one play of one world on one store. The tool starts an audit run of the
runner in a temporary folder, loads the domain facts of the world, and plays
the cycle to its end, without snapshots. The rules run as SPARQL.

| Point | What holds |
| --- | --- |
| The time of a query | The time that the engine of the store worked: the query, the decoding of the result, and the change of the data. For GraphDB it includes the HTTP request |
| The time of the runner | The time of the actions less the queries and the rules. It includes the work that tells the runner what a write changed |
| The clock of the actions | Fixed: each action that writes a time gets the next minute after 2025-06-01T08:00:00+00:00. Two plays of one world write the same times |
| The graphs | The graph of the audit run and its domain at the end, as sorted N-Triples. A random part of a name (`STRUUID()`) counts as the word UUID |
| The same graph | Each cell is compared with the first cell of the reference store for its world. A graph that differs is written to `graphs/`, with the reference's |
| The loader and the play | They read the ontologies of the world with rdflib in every cell. They are the actor, not the database |
| The start | Each store starts empty. rdflib parses the Turtle files for every store, so every store starts from the same terms |

## The files of a result folder

| File | What it holds |
| --- | --- |
| `environment.json` | The machine, the versions, the commit, whether a file outside the result folders is changed (`dirty`, `null` without git), the arguments, the start and the end |
| `worlds.json` | The manifest rows of the worlds that the evaluation run used |
| `cells.jsonl` | One record per cell: the status, the form of the queries, the counts, the hashes of the graphs, whether the graph is the same, and the totals per kind of query |
| `queries.csv` | Per cell and query file: the kind, the executions, the rows, the triples added and removed, and the total, the median and the maximum in milliseconds. The columns of the triples are empty for a box update: a measured play does not read what a write changed |
| `rules.csv` | Per cell and rule: the executions, the triples, and the total, the median and the maximum in milliseconds. The columns of the triples are empty, for the same reason |
| `timings/` | Per cell, the times of every action, in the form of `<run>/timings/` |
| `graphs/` | Only when a graph differs from the reference |

A median and a maximum are per action: a file that runs three times in one
action counts as one sample of their sum.
