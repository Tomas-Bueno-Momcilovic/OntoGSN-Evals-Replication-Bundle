"""Plot the time of the change impact analysis against the size of the graph, per version and series.

Reads `cells.jsonl` and `inputs.json` of a result folder of `tools/eval_cia.py`
and starts nothing. One panel per rule setting, with the same axes: all
rules, and the rules of the analysis alone. A point is the time of the
analysis of one series over one world, at the number of triples at the start
of a cell: the median over the scenarios of the series, each the median of its
passes that ended (`series` of `tools/eval_cia.py`, as in its report). A line
joins the worlds of a series. Both axes are log scales.

    python tools/plot_cia.py                  # the newest run folder
    python tools/plot_cia.py <folder> [-o <out folder>]

The image `time-vs-triples.png` goes to the result folder unless `-o` names
another folder.
"""
import argparse
import statistics
import sys
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

import eval_cia as C  # noqa: E402
from plot_reasoners import GRID, INK2, SURF, setup  # noqa: E402

RESULTS = Path(C.RESULTS)

VERSIONS = [("sparql", "SPARQL only", "#2a78d6"),
            ("swrl", "SPARQL + SWRL", "#eb6834")]
#: The series of a line: (the name in a record, the name in the legend, the line, the marker).
LINES = [("per_product", "one change per product", "-", "o"),
         ("one", "one change", "--", "s"),
         ("mixed", "mixed", ":", "D")]
SETTINGS = {"all": "All rules", "analysis": "Rules of the analysis alone"}


def newest_run():
    runs = sorted(p.parent for p in RESULTS.glob("*-run/cells.jsonl"))
    if not runs:
        sys.exit(f"no run folder under {RESULTS}")
    return runs[-1]


def points(folder):
    """({(setting, series, version): [(triples, seconds, world)]}, the numbers
    of passes of the cells)."""
    rows = C.series(C._cells(folder), C.inputs_rows(folder))
    out, passes = {}, set()
    for row in rows:
        for version, by in row["cells"].items():
            passes.update(len(found) for found in by.values())
            each = C.per_scenario(row, version, C.analysis_ms)
            if each and row["triples"]:
                out.setdefault((row["setting"], row["series"], version), []).append(
                    (row["triples"], statistics.median(each) / 1000, row["world"]))
    return out, passes


def plot(folder, out):
    found, passes = points(folder)
    if not found:
        sys.exit(f"no cell of a series ended in {folder}")
    settings = [s for s in SETTINGS if any(key[0] == s for key in found)]
    settings += sorted({key[0] for key in found} - set(settings))
    setup()
    fig, axes = plt.subplots(1, len(settings), figsize=(7.5 * len(settings), 5.6), facecolor=SURF, sharex=True,
                             sharey=True, squeeze=False)
    for ax, setting in zip(axes[0], settings):
        for key, _name, col in VERSIONS:
            for series, _label, style, mk in LINES:
                pts = sorted((x, y) for x, y, _world in found.get((setting, series, key), []))
                if pts:
                    xs, ys = zip(*pts)
                    ax.plot(xs, ys, color=col, lw=2, ls=style, marker=mk, ms=8, mec=SURF, mew=1.5, zorder=3)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_facecolor(SURF)
        ax.grid(True, which="major", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.set_xlabel("Triples at the start of a cell (log)")
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_title(SETTINGS.get(setting, setting), loc="left", fontweight="bold")
        ax.margins(x=0.12)
    first = axes[0][0]
    first.set_ylabel("Time of the analysis (s, log)")
    shown = {(key[1], key[2]) for key in found}
    versions = [Line2D([], [], color=col, lw=2, label=name) for key, name, col in VERSIONS
                if any(v == key for _s, v in shown)]
    present = {s for s, _v in shown}
    lines = [Line2D([], [], color=INK2, lw=2, ls=style, marker=mk, ms=7, label=label)
             for series, label, style, mk in LINES if series in present]
    held = first.legend(handles=versions, frameon=False, loc="upper left")
    first.add_artist(held)
    first.legend(handles=lines, frameon=False, loc="lower right", fontsize=8)
    count = "/".join(str(n) for n in sorted(passes))
    notes = [f"A point is the median over the scenarios of a series, each the median of its "
             f"{count} {'pass' if count == '1' else 'passes'} that ended. A line joins the worlds. "
             "one change per product: n changes over a world of size n. mixed: n changes of all kinds together. "
             f"Run {Path(folder).name}."]
    text = "\n".join(textwrap.fill(note, int(16 * fig.get_figwidth())) for note in notes)
    fig.text(0.01, 0.005, text, fontsize=8, color=INK2, va="bottom")
    fig.tight_layout(rect=(0, 0.02 + 0.03 * (text.count("\n") + 1), 1, 1))
    fig.savefig(out, dpi=150, facecolor=SURF)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", nargs="?", type=Path, help="a result folder (default: the newest run)")
    ap.add_argument("-o", "--out-dir", type=Path, help="the folder of the image (default: <folder>)")
    a = ap.parse_args()
    folder = (a.folder or newest_run()).resolve()
    out = a.out_dir or folder
    out.mkdir(parents=True, exist_ok=True)
    print(plot(folder, out / "time-vs-triples.png"))


if __name__ == "__main__":
    main()
