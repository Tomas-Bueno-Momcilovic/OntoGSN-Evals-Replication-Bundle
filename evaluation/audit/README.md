# Quant2: the software audit

This folder holds the results of the second quantitative evaluation: plays of
the worlds under the two versions of the audit process. `docs/EVALS.md`,
"Quantitative Evaluation 2", holds the design. The tool is
`tools/eval_audit.py`, and its description holds the rules of the measurement.

An evaluation run writes one result folder, `<UTC time>-run/`.

| Result folder | What it holds |
| --- | --- |
| `20261213T222733Z-run/` | The plays of `n1`, `n5`, `n10` and `n20`: 3 plays for each version |
| `20261214T055735Z-run/` | The play of `worst`: 1 play for each version |

`docs/EVALS.md`, section 4.5, holds the results.

## The versions

| Version | The activities and the inputs | The 18 rules of the audit |
| --- | --- | --- |
| `sparql` | SPARQL | SPARQL, in the store |
| `swrl` | SPARQL | SWRL rules of OntoGSN, in Openllet and in the SWRLAPI with Drools, with the guards of the runner |

The guards are the inferred layer, the guarded rules and the pointer to the
current report. `docs/FINDINGS.md`, "The SWRL version of a play", says what
each one does and why.

## What a cell is

A cell is one world under one version, with 3 plays. The world `worst` has 1
play, in an evaluation run of its own.

| Point | What holds |
| --- | --- |
| A play | The tool starts an audit run in a temporary folder, loads the domain facts of the world, and plays the cycle to its end, without snapshots |
| The rules | After every activity, all 18 rules run under both versions: in rounds under `sparql`, and in the passes of the reasoners under `swrl` |
| The times | The time of each action as a whole, of its queries and of its rules, with the number of triples of the graph after the action |
| The comparison of the graph | The store compares the graph once per round of the rules. So a cell does not hold what each rule derived |
| The clock of the actions | Fixed. Two plays of one world write the same times into the graph |
| The same graph | The graph at the end is compared with the first play of the world under `sparql`. A random part of a name counts as the same |
| A play that does not end | It is a result too: its cell has the status and the error |
| A pause | Every 30 minutes of a play, the tool writes a checkpoint between two actions. `pause` ends the play after its action under way, with a checkpoint. The next `run --out` goes on from it. Each start after a checkpoint is a new segment: the reasoners warm up again, and the first actions start cold. The cell records its segments and the time of its checkpoints, which is in no action and not in the play time |

## The commands

| Command | What it does |
| --- | --- |
| `python tools/eval_audit.py run` | Plays `n1`, `n5`, `n10` and `n20` under both versions, and writes a result folder |
| `python tools/eval_audit.py run --worlds worst --repeat 1 --limit 2400` | Plays `worst` once under each version, with a limit of 2400 minutes for one play |
| `python tools/eval_audit.py run --out <folder>` | Goes on in a result folder: the cells that it lacks, and a play from its checkpoint |
| `python tools/eval_audit.py pause` | Ends the play in the newest result folder after its action under way, with a checkpoint. A break with Ctrl+C also ends the Java reasoners, and the play loses what it did after its last checkpoint |
| `python tools/eval_audit.py report <folder>` | Prints the tables of a result folder. It starts nothing |
| `python tools/plot_audit.py <folder> [<folder> ...]` | Draws the time against the triples. With both folders, the image holds each world |

Before an evaluation run: close other heavy programs, and do not edit the code
under `tools/` while it goes. No GraphDB is needed.

## The files of a result folder

| File | What it holds |
| --- | --- |
| `environment.json` | The machine, the versions of the software, the commit and the options |
| `worlds.json` | The manifest rows of the worlds that the evaluation run used |
| `cells.jsonl` | One record per play of a cell, written when the play ends |
| `boxes.csv` | Per play and activity: the actions, and the times of the action, its queries and its rules |
| `timings/` | Per play, the times of every action and the size of the graph after it |
| `graphs/` | Only when a graph differs from the reference |
| `ends/` | Per world, the graph at the end of its first play under `sparql`, with its domain: `<world>.nt.gz`. Quant1 and Quant3 take their inputs from it |
| `partial/` | Per play that did not end, its last checkpoint. Git ignores it, and the tool removes it when the cell has its record |
