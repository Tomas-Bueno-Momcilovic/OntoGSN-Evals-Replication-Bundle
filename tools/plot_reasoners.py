"""Plot the time of a pass against the sample size k for each reasoner.

Reads `summary.csv` of a result folder of the mode `rules` of
`tools/eval_reasoners.py` and starts no reasoner. The left panel shows the
inputs with all rules on one graph (`rules-k<N>`), the right panel each rule
over its own data (`rule-<id>-k<N>`): one dot per rule, a line through the
medians. A second image keeps only the rules that every reasoner finished at
every k, once with all reasoners and once without HermiT, and adds up their
times. Both axes are log scales. The load-only line `graphdb-load` is left
out.

    python tools/plot_reasoners.py                 # the newest run folder
    python tools/plot_reasoners.py <folder> [-o <out folder>]

The images `time-vs-k.png` and `time-vs-k-common.png` go to the result folder
unless `-o` names another folder.

A folder of the mode `warm` must be named. It gets one image per rule set:
the time of a pass against the triples of the input. The image of the rule
set `A`, or of the only rule set, is `time-vs-triples.png`. Each other one
has the rule set in its name (`time-vs-triples-B.png`).
"""
import argparse
import csv
import random
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evaluation" / "reasoners"

LINES = [("sparql", "SPARQL", "#2a78d6", "o"),
         ("openllet", "Openllet", "#eb6834", "s"),
         ("swrlapi", "Drools", "#1baf7a", "^"),
         ("hermit", "HermiT", "#eda100", "D"),
         ("graphdb", "GraphDB", "#e87ba4", "v")]
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e6e5e0", "#fcfcfb"
K = re.compile(r"-k(\d+)$")


def newest_run():
    runs = sorted(p.parent for p in RESULTS.glob("*-run/summary.csv")
                  if any(K.search(r["input"]) for r in read(p.parent)))
    if not runs:
        sys.exit(f"no run folder with k inputs under {RESULTS}")
    return runs[-1]


def read(folder):
    with open(folder / "summary.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load(folder):
    """The rows with a k input."""
    return [r for r in read(folder) if K.search(r["input"])]


def k_of(r):
    return int(K.search(r["input"]).group(1))


def seconds(r):
    return float(r["pass_ms_median"]) / 1000


def style(ax, ks):
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks(ks)
    ax.set_xlim(ks[0] * 0.6, ks[-1] * 2.5)
    ax.set_facecolor(SURF)
    ax.grid(True, which="major", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel("Sample size k (matches per rule)")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def end_labels(ax, items):
    """Name each line at its last point, moved apart so that no two overlap.
    items: (name, x, y). Call it after the y limits are set."""
    import math
    lo, hi = (math.log10(v) for v in ax.get_ylim())
    gap = (hi - lo) * 0.05
    placed = []
    for name, x, y in sorted(items, key=lambda i: i[2]):
        ly = math.log10(y)
        if placed and ly < placed[-1][3] + gap:
            ly = placed[-1][3] + gap
        placed.append((name, x, y, ly))
    for name, x, y, ly in placed:
        ax.annotate(name, (x, y), xytext=(x * 1.15, 10 ** ly), textcoords="data",
                    va="center", color=INK2, fontsize=9, annotation_clip=False)


def setup():
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK,
                         "xtick.color": INK2, "ytick.color": INK2, "text.color": INK})


def rule_cells(rows):
    """{(line, k): {rule id: row}} for the inputs of one rule each."""
    cells = {}
    for r in rows:
        m = re.match(r"rule-(.+)-k\d+$", r["input"])
        if m:
            cells.setdefault((r["reasoner"], k_of(r)), {})[m.group(1)] = r
    return cells


def common_rules(cells, lines, ks):
    """The rules that each of the lines finished with status ok at every k."""
    sets = [{rule for rule, r in cells.get((line, k), {}).items() if r["statuses"] == "ok"}
            for line in lines for k in ks]
    return set.intersection(*sets) if sets else set()


def plot_common(folder, out):
    """Two panels: the total time over the rules that every line finished at
    every k, first with all lines, then without HermiT."""
    rows = load(folder)
    ks = sorted({k_of(r) for r in rows})
    cells = rule_cells(rows)
    setup()
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.6), facecolor=SURF)
    panels = [list(LINES), [line for line in LINES if line[0] != "hermit"]]
    for ax, lines in zip(axes, panels):
        rules = common_rules(cells, [line[0] for line in lines], ks)
        ys_all, ends = [], []
        for key, name, col, mk in lines:
            ys = [sum(seconds(cells[(key, k)][rule]) for rule in rules) for k in ks]
            ys_all.extend(ys)
            ends.append((name, ks[-1], ys[-1]))
            ax.plot(ks, ys, color=col, lw=2, marker=mk, ms=8, mec=SURF, mew=1.5, zorder=3)
        style(ax, ks)
        tri = {k: sum(int(cells[("graphdb", k)][rule]["triples_in"]) for rule in rules) for k in ks}
        ax.set_xticklabels([f"{k}\n{tri[k]:,} triples" for k in ks])
        if ys_all:
            ax.set_ylim(min(ys_all) / 1.6, max(ys_all) * 1.6)
        end_labels(ax, ends)
        ax.set_ylabel("Sum of the median pass times (s, log)")
        who = "all five reasoners" if len(lines) == len(LINES) else "all but HermiT"
        ax.set_title(f"{len(rules)} rules that {who} finished at every k", loc="left",
                     fontweight="bold")
    notes = ["Each rule runs alone over its own data. A point adds up the median pass time of "
             "each shared rule, so a fixed cost per pass counts once per rule.",
             "The triples under each k are the sum over the rules of that panel. "
             f"Run {folder.name}. The load-only line graphdb-load is left out."]
    fig.text(0.01, 0.005, "\n".join(notes), fontsize=8, color=INK2, va="bottom")
    fig.tight_layout(rect=(0, 0.03 + 0.02 * len(notes), 1, 1))
    fig.savefig(out, dpi=150, facecolor=SURF)
    return out


def plot(folder, out):
    rows = load(folder)
    ks = sorted({k_of(r) for r in rows})
    setup()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 5.6), facecolor=SURF)
    rnd = random.Random(1)

    fails, triples, left, ends = {}, {}, [], []
    for key, name, col, mk in LINES:
        pts = []
        for r in rows:
            if r["reasoner"] != key or not r["input"].startswith("rules-"):
                continue
            triples[k_of(r)] = int(r["triples_in"])
            if r["statuses"] == "ok":
                pts.append((k_of(r), seconds(r)))
            else:
                fails.setdefault(r["statuses"], []).append(f"{name} k={k_of(r)}")
        if not pts:
            continue
        xs, ys = zip(*sorted(pts))
        left.extend(ys)
        a1.plot(xs, ys, color=col, lw=2, marker=mk, ms=8, mec=SURF, mew=1.5, zorder=3)
        ends.append((name, xs[-1], ys[-1]))

    lost = []
    for key, name, col, mk in LINES:
        med = []
        for k in ks:
            cell = [r for r in rows if r["reasoner"] == key
                    and r["input"].startswith("rule-") and k_of(r) == k]
            ok = [seconds(r) for r in cell if r["statuses"] == "ok"]
            bad = Counter(r["statuses"] for r in cell if r["statuses"] not in ("ok", "skipped"))
            if bad:
                lost.append(f"{name} k={k} lost {sum(bad.values())} rules ("
                            + ", ".join(f"{n} {s}" for s, n in sorted(bad.items())) + ")")
            if not ok:
                continue
            xs = [k * 10 ** rnd.uniform(-0.07, 0.07) for _ in ok]
            a2.scatter(xs, ok, s=10, color=col, alpha=0.35, lw=0, zorder=2)
            med.append((k, statistics.median(ok)))
        if med:
            xs, ys = zip(*med)
            a2.plot(xs, ys, color=col, lw=2, marker=mk, ms=8, mec=SURF, mew=1.5, label=name, zorder=3)

    for ax in (a1, a2):
        style(ax, ks)
    a1.set_xticklabels([f"{k}\n{triples[k]:,} triples" if k in triples else str(k) for k in ks])
    a2.set_xticklabels([str(k) for k in ks])
    if left:
        a1.set_ylim(min(left) / 1.6, max(left) * 1.6)
    end_labels(a1, ends)
    a1.set_ylabel("Median time of a pass (s, log)")
    a2.set_ylabel("Median time of a pass (s, log)")
    a1.set_title("All rules on one graph", loc="left", fontweight="bold")
    a2.set_title("Each rule alone: dots are rules, line is the median", loc="left",
                 fontweight="bold")
    a2.legend(frameon=False, loc="upper left")

    notes = []
    if fails:
        notes.append("Missing points, left: " + "; ".join(
            f"{s}: {', '.join(v)}" for s, v in sorted(fails.items())) + ".")
    right = "Right: only cells with status ok."
    if lost:
        right += " " + "; ".join(lost) + ", so the median there covers the rest."
    notes.append(right)
    notes.append(f"Run {folder.name}. The load-only line graphdb-load is left out.")
    fig.text(0.01, 0.005, "\n".join(notes), fontsize=8, color=INK2, va="bottom", wrap=True)
    fig.tight_layout(rect=(0, 0.03 + 0.02 * len(notes), 1, 1))
    fig.savefig(out, dpi=150, facecolor=SURF)
    return out


def size_sets(folder):
    """The rule sets of the lines with rules in a folder of the mode `warm`."""
    return sorted({r["rule_set"] for r in read(folder) if r["mode"] == "warm" and r["rule_set"]})


def plot_sizes(folder, out, rule_set):
    """One panel for a run of the mode `warm`: the time of a pass of one
    rule set against the triples of the input, one line per reasoner. A
    marker is a played world."""
    rows = [r for r in read(folder) if r["mode"] == "warm" and r["statuses"] == "ok"
            and r["rule_set"] == rule_set]
    setup()
    fig, ax = plt.subplots(figsize=(8.5, 5.6), facecolor=SURF)
    ends, ys_all = [], []
    for key, name, col, mk in LINES:
        pts = sorted((int(r["triples_in"]), seconds(r)) for r in rows if r["reasoner"] == key)
        if not pts:
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        ys_all.extend(ys)
        ax.plot(xs, ys, color=col, lw=2, marker=mk, ms=8, mec=SURF, mew=1.5, zorder=3, label=name)
        ends.append((name, xs[-1], ys[-1]))
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_facecolor(SURF)
    ax.grid(True, which="major", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.margins(x=0.15)
    if ys_all:
        ax.set_ylim(min(ys_all) / 1.6, max(ys_all) * 1.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_xlabel("Triples of the input (log)")
    ax.set_ylabel("Median time of a warm pass (s, log)")
    ax.set_title("The rules of the audit in one pass, across the world sizes", loc="left", fontweight="bold")
    end_labels(ax, ends)
    ax.legend(frameon=False, loc="upper left")
    rules = sorted({r["rules_run"] for r in rows})
    notes = [f"A marker is a played world. Rule set {rule_set}: {' or '.join(rules)} rules. Run {folder.name}. "
             "The load-only line graphdb-load is left out."]
    fig.text(0.01, 0.005, "\n".join(notes), fontsize=8, color=INK2, va="bottom")
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(out, dpi=150, facecolor=SURF)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", nargs="?", type=Path, help="a result folder (default: the newest run)")
    ap.add_argument("-o", "--out-dir", type=Path, help="the folder of the images (default: <folder>)")
    a = ap.parse_args()
    folder = (a.folder or newest_run()).resolve()
    out = a.out_dir or folder
    if any(r["mode"] == "warm" for r in read(folder)):
        sets = size_sets(folder)
        for rule_set in sets:
            plain = rule_set == "A" or len(sets) == 1
            print(plot_sizes(folder, out / ("time-vs-triples.png" if plain else f"time-vs-triples-{rule_set}.png"),
                             rule_set))
        return
    print(plot(folder, out / "time-vs-k.png"))
    print(plot_common(folder, out / "time-vs-k-common.png"))


if __name__ == "__main__":
    main()
