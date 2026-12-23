# The runs of all evaluations

This folder holds the runs of `tools/eval_all.py`: one command that starts
each call of steps 1 to 10 of `docs/EVALS.md`, section 3, in its order.
`docs/EVALS.md`, section 3.14, says what the tool does.

A run writes one folder, `<UTC time>-run/`. The folder holds one run:
`20261213T193516Z-run/`, with 39 calls in five starts. `docs/EVALS.md`,
section 2, names the result folder of each evaluation.

| File | Content |
| --- | --- |
| `state.json` | Per call: the status, the start, the end, the seconds, the exit code, the command, the result folder, and the commit with the number of changed files at its start. `starts` holds each start of the run with its arguments |
| `<id>.log` | The output of the call with that id. The first line holds the time and the command, and the last line the exit code |

| Status of a call | Meaning |
| --- | --- |
| `ok` | The exit code is 0 |
| `bad` | The exit code is not 0. The log holds the cause |
| `skipped` | The call did not start: the result folder that it reads is not there, its input is not there, or an option leaves it out |
| `started` | The call has no end: it runs now, or a break ended it |

The results of an evaluation are not in this folder. Each call writes its
result folder under `evaluation/audit/`, `evaluation/cia/`,
`evaluation/databases/` or `evaluation/reasoners/`, and `state.json` names it.
The two trials of the mixed cell of Quant3 write beside the repository, in
`../cia-probe-<UTC time>-n20` and `../cia-probe-<UTC time>-worst`.
