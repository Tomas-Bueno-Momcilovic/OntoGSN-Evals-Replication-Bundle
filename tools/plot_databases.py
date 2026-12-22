"""Plot the database pre-check: the time of a play and of one query, by world.

Reads `cells.jsonl` and `timings/` of one or more result folders of
`tools/eval_databases.py` and starts nothing. A later folder adds the cells
that the folders before it lack, for example a world that ran on one store
alone. Two charts:

* `time-by-world-size.svg`: the time of the queries and the rules of one
  play (`queries_ms` + `rules_ms` of a cell), against the triples of the run
  at the end of the play. A world that ran on one store only has a dashed
  line.
* `query-time-by-world-size.svg`: the time of one query or rule. A sample is
  the time of one query file, or of one rule, in one action, divided by its
  runs (the `log` of `timings/<world>-<store>-r<n>.json`). The dot is the
  median of the samples, and the bar goes from the shortest to the longest.

    python tools/plot_databases.py                      # the newest run folder
    python tools/plot_databases.py <folder> [<folder> ...] [-o <out folder>]

The charts go to `docs/` unless `-o` names another folder. A store with no
play in the folders has no line. The folders must hold the plays of two
stores or more: a run of one store alone, as the second call of the
pre-check, needs the folder of the first call beside it.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker

from plot_reasoners import GRID, INK2, SURF, setup

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evaluation" / "databases"
DOCS = ROOT / "docs"

STORES = [("rdflib", "rdflib", "#2a78d6"),
          ("graphdb", "GraphDB", "#eb6834"),
          ("oxigraph", "Oxigraph", "#1a9e72")]
#: The charts say "run" for a play and "size" for the size of a world, as the
#: page of the OntoGSN website that shows them.
XLABEL = "Size: triples in the graph at the end of the run"


def newest_run():
    runs = sorted(p.parent for p in RESULTS.glob("*-run/cells.jsonl"))
    if not runs:
        sys.exit(f"no run folder under {RESULTS}")
    return runs[-1]


def read(folders):
    """{(world, store): (cell, timing path)} of the plays that ended. A later
    folder adds a cell only where the folders before it have none."""
    cells = {}
    for folder in folders:
        with open(folder / "cells.jsonl", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                c = json.loads(line)
                key = (c["world"], c["store"])
                if c["status"] == "ok" and key not in cells:
                    timing = folder / "timings" / f"{c['world']}-{c['store']}-r{c['repeat']}.json"
                    cells[key] = (c, timing)
    return cells


def worlds_of(cells):
    """The worlds in the order of their triples."""
    size = {}
    for (world, _), (c, _) in cells.items():
        size[world] = max(size.get(world, 0), c["triples"])
    return sorted(size, key=size.get), size


def samples(timing):
    """The time of one query file or one rule in one action, divided by its runs."""
    with open(timing, encoding="utf-8") as f:
        log = json.load(f)["log"]
    out = []
    for entry in log:
        for part in ("queries", "rules"):
            for q in (entry.get(part) or {}).values():
                if isinstance(q, dict) and q.get("runs"):
                    out.append(q["ms"] / q["runs"])
    return out


def style(ax, title):
    ax.set_facecolor(SURF)
    ax.grid(True, axis="y", which="major", color=GRID, lw=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.set_title(title, loc="left", fontweight="bold", fontsize=13, pad=34)


def legend(ax):
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=len(STORES), frameon=False,
              handlelength=2.2, borderaxespad=0.3)


#: Where the label of a point goes, by the rank of its time in its world (0 is
#: the longest): offset in points, and the alignment. So labels alternate sides.
LABEL = [((-8, 6), "right"), ((9, -3), "left"), ((-9, -3), "right")]


def time_of(cell):
    return (cell["queries_ms"] + cell["rules_ms"]) / 1000


def plot_play(cells, out):
    worlds, size = worlds_of(cells)
    # The stores that ran: without GraphDB, the lines of rdflib and Oxigraph.
    ran = {s for _, s in cells}
    shared = [w for w in worlds if all((w, s) in cells for s in ran)]
    alone = [w for w in worlds if w not in shared]
    # A world that ran on one store only sits off the scale, right of the others.
    top = max(size[w] for w in shared)
    xpos = {w: size[w] for w in shared}
    xpos.update({w: top * (1.15 + 0.15 * i) for i, w in enumerate(alone)})
    fig, ax = plt.subplots(figsize=(9.5, 6.6), facecolor=SURF)
    for store, name, col in STORES:
        mine = [(xpos[w], time_of(cells[(w, store)][0]), w) for w in worlds if (w, store) in cells]
        if not mine:
            continue
        line = [m for m in mine if m[2] in shared]
        rest = [m for m in mine if m[2] in alone]
        ax.plot([m[0] for m in line], [m[1] for m in line], color=col, lw=2, marker="o", ms=7,
                mec=SURF, mew=1.5, zorder=3, label=name)
        if rest:
            ax.plot([line[-1][0]] + [m[0] for m in rest], [line[-1][1]] + [m[1] for m in rest],
                    color=col, lw=2, ls=(0, (3, 2)), marker="o", ms=7, mec=SURF, mew=1.5, zorder=3,
                    markevery=list(range(1, len(rest) + 1)))
        for x, y, w in mine:
            rank = sorted((time_of(cells[(w, s)][0]) for s, _, _ in STORES if (w, s) in cells), reverse=True)
            offset, ha = LABEL[min(rank.index(y), len(LABEL) - 1)]
            text = f"{y:,.0f} s" if y >= 10 else f"{y:.1f} s"
            if w in alone:
                text += f"\n{w}, {name} only\n{size[w]:,} triples"
                ax.annotate(text, (x, y), xytext=(0, 9), textcoords="offset points", ha="center",
                            va="bottom", fontsize=9, color="#1c1c1c")
            else:
                ax.annotate(text, (x, y), xytext=offset, textcoords="offset points", ha=ha, fontsize=9,
                            color="#1c1c1c")
    ax.set_xlim(0, max(xpos.values()) * 1.08)
    ax.set_ylim(0, max(drawn.get_ydata().max() for drawn in ax.get_lines()) * 1.08)
    ax.set_xticks([xpos[w] for w in shared])
    ax.set_xticklabels([f"{size[w]:,}\n{w}" for w in shared], fontsize=8.5)
    for label, w in zip(ax.get_xticklabels(), shared):
        if w != shared[0] and size[w] - size[shared[shared.index(w) - 1]] < top * 0.08:
            label.set_y(-0.045)
    ax.set_xlabel(XLABEL + (". A size that only one database ran is off the scale" if alone else ""))
    ax.set_ylabel("Time of the queries and the rules (s)")
    style(ax, "Database time of one run, by size")
    legend(ax)
    fig.tight_layout()
    fig.savefig(out, facecolor=SURF, metadata={"Date": None})
    plt.close(fig)


def plot_query(cells, out):
    worlds, size = worlds_of(cells)
    fig, ax = plt.subplots(figsize=(11, 6.6), facecolor=SURF)
    width = 0.27
    for i, (store, name, col) in enumerate(STORES):
        xs, meds = [], []
        for j, w in enumerate(worlds):
            if (w, store) not in cells:
                continue
            s = samples(cells[(w, store)][1])
            lo, med, hi = max(min(s), 0.005), statistics.median(s), max(s)
            x = j + (i - 1) * width
            ax.vlines(x, lo, hi, color=col, lw=2, zorder=2)
            ax.hlines([lo, hi], x - 0.04, x + 0.04, color=col, lw=2, zorder=2)
            for v, va, dy in ((hi, "bottom", 4), (lo, "top", -4)):
                label = "<0.01" if v <= 0.005 else fmt(v)
                ax.annotate(label, (x, v), xytext=(0, dy), textcoords="offset points", ha="center", va=va,
                            fontsize=8.5, color="#1c1c1c")
            ax.annotate(fmt(med), (x, med), xytext=(6, 2), textcoords="offset points", fontsize=8.5,
                        color="#1c1c1c")
            xs.append(x)
            meds.append(med)
        if not xs:
            continue
        ax.plot(xs, meds, color=col, lw=2, marker="o", ms=7, mec=SURF, mew=1.5, zorder=3, label=name)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}" if v < 1 else f"{v:,.0f}"))
    ax.set_xticks(range(len(worlds)))
    ax.set_xticklabels([f"{size[w]:,}\n{w}" for w in worlds], fontsize=8.5)
    ax.tick_params(axis="x", length=0)
    ax.set_xlabel(XLABEL + " (not to scale)")
    ax.set_ylabel("Time of one query (ms, logarithmic scale)")
    style(ax, "Time of one query, by size")
    legend(ax)
    ax.text(1, 1.0, "Dot: the median. Bar: from the shortest query to the longest.", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=9, color=INK2)
    fig.tight_layout()
    fig.savefig(out, facecolor=SURF, metadata={"Date": None})
    plt.close(fig)


def fmt(v):
    if v >= 100:
        return f"{v:,.0f}"
    if v >= 10:
        return f"{v:.0f}"
    if v >= 1:
        return f"{v:.1f}"
    return f"{v:.2f}"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("folders", nargs="*", help="result folders of tools/eval_databases.py (default: the newest)")
    p.add_argument("-o", "--out", help="the folder of the charts (default: docs/)")
    a = p.parse_args(argv)
    folders = [Path(f) if Path(f).is_dir() else RESULTS / f for f in a.folders] or [newest_run()]
    out = Path(a.out) if a.out else DOCS
    setup()
    plt.rcParams["svg.hashsalt"] = "plot_databases"
    plt.rcParams["svg.fonttype"] = "none"
    cells = read(folders)
    ran = sorted({s for _, s in cells})
    if len(ran) < 2:
        sys.exit("The folders %s hold plays of %s only, and the charts compare the stores. Name the folder of a "
                 "run on more than one store too: python tools/plot_databases.py <folder> [<folder> ...]"
                 % (", ".join(f.name for f in folders), " and ".join(ran) or "no store"))
    plot_play(cells, out / "time-by-world-size.svg")
    plot_query(cells, out / "query-time-by-world-size.svg")
    print(f"wrote {out / 'time-by-world-size.svg'} and {out / 'query-time-by-world-size.svg'}")


if __name__ == "__main__":
    main()
