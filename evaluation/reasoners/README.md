# The pre-check of the reasoners, and Quant1

This folder holds the results of two steps of `docs/EVALS.md`: the pre-check
of the reasoners, and the first quantitative evaluation, the GSN operations.
The tool is `tools/eval_reasoners.py`. `tools/reasoners/README.md`, "The
evaluation", holds the rules of the measurement.

Each call writes one result folder.

| Result folder | What it holds |
| --- | --- |
| `20261213T200011Z-expect/` | Pre-check: each rule alone, one pass |
| `20261213T201808Z-vote/` | Pre-check: the vote |
| `20261213T202013Z-agree/` | Pre-check: the agreement over six states of `n5` |
| `20261213T231632Z-run/` | Quant1: each rule alone and all rules in one pass, over the rule data |
| `20261219T185851Z-run/` | Quant1: the rules of the audit over the worlds |
| `20261219T180932Z-catalog/` | Quant1: the reads and the writes of the catalog |

`docs/EVALS.md`, sections 4.1 and 4.4, holds the results.

| Step | Call of `tools/eval_reasoners.py` | Result folder |
| --- | --- | --- |
| Pre-check: each rule alone, one pass, against its expected triples | `expect` | `<UTC time>-expect/` |
| Pre-check: the vote of the SWRL engines on each derived triple | `agree --vote` | `<UTC time>-vote/` |
| Pre-check: the agreement of each engine with the reference | `agree` | `<UTC time>-agree/` |
| Quant1: each rule alone and all rules in one pass, over the rule data | `run --mode rules` | `<UTC time>-run/` |
| Quant1: the 18 rules of the audit as one set, over the worlds | `run --mode warm` | `<UTC time>-run/` |

The brief test of the pre-check, `python tools/reasoners/smoke.py --ontogsn`,
writes no result folder. It prints the rules that each reasoner takes.

`report <folder>` prints the tables of a result folder, and `status <folder>`
lists the cells that are done and left. Both only read.

The input graphs are in `tools/reasoners/.cache/inputs/`, and git does not
track them. `python tools/eval_reasoners.py inputs` makes them, with the
manifest `inputs.json`. An evaluation run copies the manifest into its result
folder.

The input of a world is the graph at the end of its play in Quant2.
`inputs` takes it from the newest result folder under `evaluation/audit/`
that holds it, and plays no world for it. A world that the audit evaluation
did not play yet has no input. After its play, `python
tools/eval_reasoners.py inputs --only-worlds` adds it. The six states of
the agreement come from one play of the world `n5` by `inputs` itself,
because the pre-check runs before Quant2.

## The reads and the writes of the catalog

`python tools/eval_catalog.py run` measures the 68 reads and the 16 writes
of the catalog of OntoGSN over the graph at the end of the play of each
world. It takes each graph from the newest result folder of Quant2 that
holds it, and it plays no world. It writes a folder `<UTC time>-catalog/`
with one record per query and world (`records.jsonl`, `catalog.csv`), the
graphs that it took (`inputs.json`), the values file and the environment.
`python tools/eval_catalog.py report <folder>` prints the tables.

| Point | Rule |
| --- | --- |
| Passes | 2 passes do not count, and 5 passes count. The time of a cell is the median |
| Read | The passes run over one store. The read sees the graph together with the triples of the two ontologies that hold no blank node, because some reads walk the classes |
| Write | Each pass starts from a new store with the same graph. The time is that of the write alone |
| Values | A query with parameters takes its values from `catalog-values.json` in this folder: a pick, which is a read over the graph of the world, or a fixed term |

The verb `proof` of the same tool is Qual1. It plays the world `n10`, and it
writes `docs/CQ-GSN.md` and `docs/cq-gsn-proof.json`. It compares the answer
of each read with the answer that `docs/cq-gsn-expected.csv` states. A read
that is expected to give no row runs again with `docs/cq-gsn-addendum.ttl`,
which holds one example for each such read. `run` does not read the
addendum, so no time of Quant1 holds its triples.
