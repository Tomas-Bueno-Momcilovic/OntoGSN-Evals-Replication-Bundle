"""Plot the time of a play against the size of the graph, per version.

Reads `cells.jsonl` of one or more result folders of `tools/eval_audit.py`
and starts nothing. Four panels with the same axes: the whole play, its queries, its
rules, and the work of the runner. A point is the median of the plays of
one world that ended, at the number of triples at the end of the play. A
line joins the worlds. Both axes are log scales.

    python tools/plot_audit.py                 # the newest run folder
    python tools/plot_audit.py <folder> [<folder> ...] [-o <out folder>]

Name the folder of the play of `worst` beside the folder of the other
plays, and the image holds each world. The image `time-vs-triples.png` goes
to the first result folder unless `-o` names another folder.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from plot_reasoners import GRID, INK2, SURF, end_labels, setup

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evaluation" / "audit"

VERSIONS = [("sparql", "SPARQL only", "#2a78d6", "o"),
            ("swrl", "SPARQL + SWRL + guards", "#eb6834", "s")]
PANELS = [("play_s", 1, "The whole play"),
          ("queries_ms", 1000, "The queries"),
          ("rules_ms", 1000, "The rules"),
          ("runner_ms", 1000, "The runner")]


def newest_run():
    runs = sorted(p.parent for p in RESULTS.glob("*-run/cells.jsonl"))
    if not runs:
        sys.exit(f"no run folder under {RESULTS}")
    return runs[-1]


def read(*folders):
    """{(world, version): the cells that ended}, from one or more result folders."""
    cells = {}
    for folder in folders:
        with open(folder / "cells.jsonl", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    c = json.loads(line)
                    if c["status"] == "ok":
                        cells.setdefault((c["world"], c["version"]), []).append(c)
    return cells


def plot(folders, out):
    cells = read(*folders)
    setup()
    fig, axes = plt.subplots(1, len(PANELS), figsize=(16, 5.2), facecolor=SURF, sharex=True, sharey=True)
    plays = set()
    for ax, (field, per, title) in zip(axes, PANELS):
        ends = []
        for key, name, col, mk in VERSIONS:
            pts = []
            for (world, version), found in cells.items():
                if version != key:
                    continue
                plays.add(len(found))
                pts.append((statistics.median(c["triples"] for c in found),
                            statistics.median(c[field] / per for c in found)))
            if pts:
                xs, ys = zip(*sorted(pts))
                ax.plot(xs, ys, color=col, lw=2, marker=mk, ms=8, mec=SURF, mew=1.5, zorder=3, label=name)
                ends.append((key, xs[-1], ys[-1]))
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_facecolor(SURF)
        ax.grid(True, which="major", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.set_xlabel("Triples at the end of the play (log)")
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_title(title, loc="left", fontweight="bold")
        ax.margins(x=0.12)
        end_labels(ax, ends)
    axes[0].set_ylabel("Time (s, log)")
    axes[0].legend(frameon=False, loc="upper left")
    count = "/".join(str(n) for n in sorted(plays))
    notes = [f"A point is the median of {count} plays of one world. A line joins the worlds.",
             "The time of the runner is the time of the actions that is neither a query nor a rule: "
             "the store compares the graph once per round of the rules, and the runner does its own steps. "
             f"Run {', '.join(folder.name for folder in folders)}."]
    fig.text(0.01, 0.005, "\n".join(notes), fontsize=8, color=INK2, va="bottom")
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(out, dpi=150, facecolor=SURF)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folders", nargs="*", type=Path, metavar="folder",
                    help="the result folders (default: the newest run)")
    ap.add_argument("-o", "--out-dir", type=Path, help="the folder of the image (default: the first folder)")
    a = ap.parse_args()
    folders = [folder.resolve() for folder in a.folders or [newest_run()]]
    out = a.out_dir or folders[0]
    print(plot(folders, out / "time-vs-triples.png"))


if __name__ == "__main__":
    main()
