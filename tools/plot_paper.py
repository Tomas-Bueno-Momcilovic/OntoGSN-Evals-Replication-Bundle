"""Draw the figures of the evaluations for the paper, from the result folders that the constants name.

Reads the result folders below and starts nothing. Each figure has the width
of the paper (`cas-dc`: text 6.84 in, column 3.31 in), a white background,
and no footnote: the caption of the paper carries the notes. Each figure goes
out as a PNG (300 dpi). The figures fit one column, with the panels one above
the other. Two figures have the width of the text, with their panels in one
row. `fincomp_eval_time_by_size` has three panels: the short evaluation of
the paper shows it in place of three figures of one column.
`fincomp_eval3_cia_by_changes` has two panels, for the supplement of the
paper, which is one column of text.

    python tools/plot_paper.py                 # into ../ontogsn_jws_paper/figures
    python tools/plot_paper.py -o <folder>
    python tools/plot_paper.py --only eval3    # only the figures with "eval3" in their name

| File | What it shows | Run |
| --- | --- | --- |
| `fincomp_eval1_rules_by_k` | All rules in one pass, and each rule alone, against k | `RUN_RULES` |
| `fincomp_eval1_common_rules_by_k` | The sum over the rules that every line finished at every k | `RUN_RULES` |
| `fincomp_eval1_audit_rules_by_size` | The 18 rules of the audit in one pass, against the triples of the input | `RUN_SIZES` |
| `fincomp_eval1_audit_rules_hermit_by_size` | The same for the 14 of these rules that HermiT runs, with HermiT | `RUN_SIZES` |
| `fincomp_eval2_audit_by_size` | The time of the play, and the share of its rules, its queries and the rest, per version | `RUN_AUDIT` |
| `fincomp_eval2_audit_rules_by_size` | The time of the rules in a play, per version | `RUN_AUDIT` |
| `fincomp_eval3_cia_by_size` | The time of an analysis of a change, and the share of its rules, per version, against the triples at the start | `RUN_CIA` |
| `fincomp_eval3_cia_by_changes` | The time of an analysis and the items of the next cycle, against the number of changes, in one world | `RUN_CIA` |
| `fincomp_eval_time_by_size` | The time against the triples in one row: the 18 rules of the audit, the play, and an analysis of a change, on one shared time axis. The key names the share of the rules per version | `RUN_SIZES`, `RUN_AUDIT`, `RUN_CIA` |

Each graph of a figure with panels is also a figure of its own, with the
width of one column: the name of the figure with `_a` or `_b`
(`fincomp_eval1_rules_by_k_a`). The three graphs of
`fincomp_eval_time_by_size` are `fincomp_eval1_audit_rules_by_size`,
`fincomp_eval2_audit_by_size_a` and `fincomp_eval3_cia_by_size_a`.

`RUN_AUDIT` names two folders: the plays of `n1` to `n20`, with 3 plays of
each version, and the play of `worst`, with 1 play of each version.

`RUN_CIA` is the run of the change impact analysis. The figures show the
cells that run all rules: with the rules of the analysis alone, the impact
is not complete. A point is the median over the scenarios, each the median
of its passes. Where the axis is the size, each analysis has one change. The
mixed scenario is in no figure, because it has no cell with one change over
a world larger than `n1`.

A figure whose constant names no folder is left out, and the tool says so.
The load-only line `graphdb-load` is left out.
"""
import argparse
import json
import math
import random
import statistics
from pathlib import Path

import matplotlib
from matplotlib.colors import to_rgb
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter, NullLocator
from matplotlib.transforms import blended_transform_factory

import plot_audit
from plot_reasoners import LINES, K, common_rules, k_of, read, rule_cells, seconds

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evaluation"
# The result folders of the figures.
# Quant1, the mode rules: each rule alone, and all rules in one pass.
RUN_RULES = RESULTS / "reasoners" / "20261213T231632Z-run"
# Quant1, the mode warm: the rules of the audit, by world size (the rule sets A and B).
RUN_SIZES = RESULTS / "reasoners" / "20261219T185851Z-run"
# Quant2: the plays of n1 to n20, and the play of worst.
RUN_AUDIT = (RESULTS / "audit" / "20261213T222733Z-run", RESULTS / "audit" / "20261214T055735Z-run")
# Quant3: the three series.
RUN_CIA = RESULTS / "cia" / "20261219T194113Z-run"
CIA_WORLD = "n10"   # the world of the figure by changes: the largest one in which both versions end
PAPER = ROOT.parent / "ontogsn_jws_paper" / "figures"

TEXT_W, COL_W = 6.84, 3.31
INK, INK2, INK3 = "#0b0b0b", "#52514e", "#8a8984"
GRID, BAND, BG = "#e9e8e3", "#f4f3ef", "#ffffff"
MS = 5.5        # marker size in points
LW = 1.5        # line width in points
RING = 0.9      # width of the white ring of a marker in points
DODGE = 0.06  # distance between two engines at one k, in decades


def setup():
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 8, "axes.labelsize": 8, "legend.fontsize": 8,
        "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
        "axes.edgecolor": INK3, "axes.labelcolor": INK, "axes.linewidth": 0.6,
        "axes.labelpad": 4, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
        "xtick.major.width": 0.6, "ytick.major.width": 0.6,
        "xtick.minor.width": 0.4, "ytick.minor.width": 0.4,
        "xtick.major.size": 3, "ytick.major.size": 3,
        "xtick.minor.size": 1.6, "ytick.minor.size": 1.6,
        "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round",
        "savefig.facecolor": BG,
        "figure.facecolor": BG, "axes.facecolor": BG})


def number(v, _pos=None):
    """A tick of a log axis as a plain number: 0.001, 0.1, 1, 10, 1,000."""
    if v >= 1:
        return f"{v:,.0f}"
    return f"{v:.{max(0, -int(round(math.log10(v))))}f}"


def thousands(v, _pos=None):
    """A tick of an axis of triples in few characters: 500, 1k, 10k, 100k."""
    return f"{v / 1000:g}k" if v >= 1000 else f"{v:g}"


def style(ax, xlabel=None, ylabel=None):
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.grid(True, which="major", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.set_major_locator(LogLocator(base=10))
    ax.yaxis.set_major_formatter(FuncFormatter(number))
    ax.yaxis.set_minor_formatter(NullFormatter())
    if xlabel:
        ax.set_xlabel(xlabel)
    if ylabel:
        ax.set_ylabel(ylabel)


def title(ax, tag, text, note=None):
    """The title of a panel: the tag in bold, the text, and a note in gray.
    A graph in a figure of its own has no tag."""
    last = None
    for part, col, weight in ((tag, INK, "bold"), (text, INK, "normal"), (note, INK2, "normal")):
        if not part:
            continue
        if last is None:
            last = ax.text(0, 1.04, part, transform=ax.transAxes, weight=weight, ha="left", va="bottom",
                           color=col)
        else:
            last = ax.annotate(part, xy=(1, 0), xycoords=last, xytext=(3, 0),
                               textcoords="offset points", ha="left", va="bottom", color=col)


def draw(ax, xs, ys, col, mk):
    """The line of one engine, with a white ring around each marker."""
    ax.plot(xs, ys, color=col, lw=LW, marker=mk, ms=MS, mec=BG, mew=RING, zorder=3)


def handle(col, mk, label, hollow=False, line=True):
    return Line2D([], [], color=col if line else "none", lw=LW, marker=mk, ms=MS,
                  mfc=BG if hollow else col, mec=col if hollow else BG,
                  mew=1.1 if hollow else RING, label=label)


def legend(ax, handles, up=1.17, length=2.1, gap=1.4, ncol=None):
    """One row of names above the panel `ax`, from its left edge. Call it
    after `tight_layout`, so that the row does not make the panel narrow."""
    return ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0, up),
                     ncol=ncol or len(handles), labelspacing=0.45,
                     frameon=False, borderpad=0, borderaxespad=0, handlelength=length,
                     handletextpad=0.5, columnspacing=gap)


def save(fig, out, name):
    p = out / f"{name}.png"
    fig.savefig(p, dpi=300, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    return p


class Lacking(Exception):
    """The result folder holds no data of a figure."""


def graph(panel, height=2.6, **key):
    """The function of a figure of one column with one graph. `panel` draws
    the graph and returns the handles of its row of names, and `key` goes to
    `legend`."""
    def draw_figure(out, name):
        fig, ax = plt.subplots(figsize=(COL_W, height))
        handles = panel(ax)
        fig.tight_layout()
        if handles:
            if ax.get_legend():
                ax.add_artist(ax.get_legend())   # a second key replaces the first one otherwise
            legend(ax, handles, **key)
        return save(fig, out, name)
    return draw_figure


# Quant1: rules in isolation

def alone_rows():
    """The rows of each rule alone, from `RUN_RULES`."""
    return [r for r in read(RUN_RULES) if r["input"].startswith("rule-") and K.search(r["input"])]


def compact(n):
    """A number of triples in few characters: 401, 4.0k, 40k, 401k."""
    if n < 1000:
        return f"{n}"
    return f"{n / 1000:.1f}k" if n < 10000 else f"{n / 1000:.0f}k"


def ks_ticks(ax, ks, triples=None):
    """The ticks of an axis of k. With `triples`, a second row in gray gives
    the triples of the input, and each row has its name on the left."""
    ax.set_xticks(ks)
    ax.set_xticklabels([f"{k:,}" for k in ks])
    ax.xaxis.set_minor_locator(NullLocator())
    ax.set_xlim(ks[0] * 0.5, ks[-1] * 2)
    if not triples:
        return
    rows = blended_transform_factory(ax.transData, ax.transAxes)
    for k in ks:
        ax.text(k, -0.125, compact(triples[k]), transform=rows, ha="center", va="top",
                fontsize=7.5, color=INK3)
    ax.text(-0.02, -0.045, "k", transform=ax.transAxes, ha="right", va="top",
            fontsize=7.5, color=INK2, style="italic")
    ax.text(-0.02, -0.125, "triples", transform=ax.transAxes, ha="right", va="top",
            fontsize=7.5, color=INK3)
    ax.xaxis.labelpad = 14


def panel_rules_together(ax, tag=None):
    """All rules in one pass. A cell that did not finish is a cross in the
    band on the top edge."""
    together = [r for r in read(RUN_RULES) if r["input"].startswith("rules-")]
    ks = sorted({k_of(r) for r in alone_rows()})
    triples = {k_of(r): int(r["triples_in"]) for r in together}
    ys_all = []
    for key, name, col, mk in LINES:
        cells = sorted((r for r in together if r["reasoner"] == key), key=k_of)
        ok = [(k_of(r), seconds(r)) for r in cells if r["statuses"] == "ok"]
        if ok:
            xs, ys = zip(*ok)
            ys_all.extend(ys)
            draw(ax, xs, ys, col, mk)
    lo, hi = min(ys_all) / 2, max(ys_all) * 12
    ax.set_ylim(lo, hi)
    fails = {}
    for key, name, col, mk in LINES:
        cells = sorted((r for r in together if r["reasoner"] == key), key=k_of)
        bad = next((r for r in cells if r["statuses"] not in ("ok", "skipped")), None)
        if bad:
            fails.setdefault(k_of(bad), []).append(col)
    ax.axhspan(hi / 3.6, hi, color=BAND, lw=0, zorder=0)
    for k, cols in fails.items():
        for j, col in enumerate(cols):
            x = k * 10 ** (0.11 * (j - (len(cols) - 1) / 2))
            ax.plot([x], [hi / 1.9], ls="", marker="X", ms=MS + 0.5, color=col, mec=BG,
                    mew=0.6, zorder=4)
    ax.text(0.025, hi / 1.9, "did not finish", transform=ax.get_yaxis_transform(),
            va="center", ha="left", fontsize=7, color=INK2)
    style(ax, "Matches per rule, and triples of the input", "Time of a pass (s)")
    ks_ticks(ax, ks, triples)
    title(ax, tag, "All rules in one pass")
    return [handle(c, m, n) for _, n, c, m in LINES]


def panel_rules_alone(ax, tag=None):
    """Each rule alone. A dot is one rule, the line joins the medians. The
    engines stand side by side at each k."""
    alone = alone_rows()
    ks = sorted({k_of(r) for r in alone})
    rng = random.Random(1)
    for j, (key, name, col, mk) in enumerate(LINES):
        shift = 10 ** (DODGE * (j - (len(LINES) - 1) / 2))
        med = []
        for k in ks:
            ok = [seconds(r) for r in alone if r["reasoner"] == key and k_of(r) == k
                  and r["statuses"] == "ok"]
            if not ok:
                continue
            xs = [k * shift * 10 ** rng.uniform(-0.022, 0.022) for _ in ok]
            ax.scatter(xs, ok, s=2.5, color=col, alpha=0.4, lw=0, zorder=2)
            med.append((k * shift, statistics.median(ok)))
        xs, ys = zip(*med)
        draw(ax, xs, ys, col, mk)
    style(ax, "Matches of each rule (k)", "Time of a pass (s)")
    ks_ticks(ax, ks)
    title(ax, tag, "Each rule alone", "dots: rules, line: median")
    return [handle(c, m, n) for _, n, c, m in LINES]


def fig_rules_by_k(out, name):
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(COL_W, 5.2))
    handles = panel_rules_together(a1, "(a)")
    panel_rules_alone(a2, "(b)")
    fig.tight_layout(h_pad=1.6)
    legend(a1, handles, ncol=3)
    return save(fig, out, name)


def panel_common_rules(lines):
    """The panel of the sum over the rules that each of `lines` finished at
    every k."""
    def panel(ax, tag=None):
        alone = alone_rows()
        ks = sorted({k_of(r) for r in alone})
        cells = rule_cells(alone)
        rules = common_rules(cells, [l[0] for l in lines], ks)
        for key, name, col, mk in lines:
            ys = [sum(seconds(cells[(key, k)][rule]) for rule in rules) for k in ks]
            draw(ax, ks, ys, col, mk)
        tri = {k: sum(int(cells[("graphdb", k)][rule]["triples_in"]) for rule in rules) for k in ks}
        style(ax, "Matches of each rule, and triples of all inputs", "Sum of the times of a pass (s)")
        ks_ticks(ax, ks, tri)
        who = "all five engines" if len(lines) == len(LINES) else "all engines but HermiT"
        title(ax, tag, f"The {len(rules)} rules that {who} finish")
        return [handle(c, m, n) for _, n, c, m in lines]
    return panel


WITHOUT_HERMIT = [l for l in LINES if l[0] != "hermit"]


def fig_common_rules_by_k(out, name):
    fig, axes = plt.subplots(2, 1, figsize=(COL_W, 5.0))
    for ax, tag, lines in zip(axes, ("(a)", "(b)"), (LINES, WITHOUT_HERMIT)):
        panel_common_rules(lines)(ax, tag)
    fig.tight_layout(h_pad=1.6)
    legend(axes[0], [handle(c, m, n) for _, n, c, m in LINES], ncol=3)
    return save(fig, out, name)


def size_rows(rule_set):
    """The cells of `RUN_SIZES` that ended, of one rule set: `A` is the 18
    rules of the audit, `B` the 14 of them that HermiT runs."""
    rows = [r for r in read(RUN_SIZES) if r["mode"] == "warm" and r["statuses"] == "ok"
            and r["rule_set"] == rule_set]
    if not rows:
        raise Lacking(f"{RUN_SIZES.name} holds no cell of the rule set {rule_set}")
    return rows


def fig_audit_rules_by_size(rule_set):
    def draw_figure(out, name):
        rows = size_rows(rule_set)
        fig, ax = plt.subplots(figsize=(COL_W, 2.6))
        shown = [l for l in LINES if any(r["reasoner"] == l[0] for r in rows)]
        for key, _, col, mk in shown:
            pts = sorted((int(r["triples_in"]), seconds(r)) for r in rows if r["reasoner"] == key)
            draw(ax, [p[0] for p in pts], [p[1] for p in pts], col, mk)
        style(ax, "Triples of the input", "Time of a pass (s)")
        ax.xaxis.set_major_formatter(FuncFormatter(thousands))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.margins(x=0.06)
        fig.tight_layout()
        legend(ax, [handle(c, m, n) for _, n, c, m in shown], up=1.04, length=1.7, gap=0.8)
        return save(fig, out, name)
    return draw_figure


# Quant2: full audit

#: The parts of a play from the bottom of a bar: the field, the name, and
#: how much of the color of the version the part keeps.
#: The names of the versions in the paper. The caption says that the other
#: steps of the audit use SPARQL in both versions.
AUDIT_NAMES = {"sparql": "Audit with SPARQL rules", "swrl": "Audit with guarded SWRL rules"}
PARTS = [("rules_ms", "Rules", 1.0), ("queries_ms", "Queries", 0.5), ("runner_ms", "Rest", 0.2)]


def tint(col, keep):
    """The color `col` mixed with white: `keep` is 1 for the color itself."""
    return tuple(1 - (1 - c) * keep for c in to_rgb(col))


def plays():
    """(the median of a field of the plays of a world under a version, the
    worlds from the smallest to the largest), from `RUN_AUDIT`."""
    cells = plot_audit.read(*RUN_AUDIT)

    def median(world, key, field):
        return statistics.median(c[field] for c in cells[(world, key)])

    return median, sorted({w for w, _ in cells}, key=lambda w: median(w, plot_audit.VERSIONS[0][0], "triples"))


def audit_names():
    return [handle(c, m, AUDIT_NAMES[k]) for k, _, c, m in plot_audit.VERSIONS]


def panel_play_time(field, per, ylabel, words):
    """The panel of one time of a play against the triples at the end, per
    version: `field` of a cell, divided by `per`."""
    def panel(ax, tag=None):
        median, worlds = plays()
        for key, name, col, mk in plot_audit.VERSIONS:
            draw(ax, [median(w, key, "triples") for w in worlds],
                 [median(w, key, field) / per for w in worlds], col, mk)
        style(ax, "Triples at the end", ylabel)
        ax.xaxis.set_major_formatter(FuncFormatter(thousands))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.margins(x=0.08)
        title(ax, tag, words)
        return audit_names()
    return panel


panel_play = panel_play_time("play_s", 1, "Time of a play (s)", "Whole play")
panel_play_rules = panel_play_time("rules_ms", 1000, "Time of the rules (s)", "The rules of a play")


def shares(ax, tag, worlds, parts, values, xlabel):
    """The share of each part of a time, one bar per version and world. The
    rules are at the bottom of a bar, with their share as a number.
    `values(world, version)` gives the parts, or None for a version that did
    not end in the world. The first version gives the triples of a world."""
    versions = plot_audit.VERSIONS
    width, gap = 0.37, 0.03
    for i, w in enumerate(worlds):
        for j, (key, name, col, mk) in enumerate(versions):
            found = values(w, key)
            x, bottom = i + (j - 0.5) * (width + gap), 0
            if found is None:
                ax.text(x, 3, "did not\nend", ha="center", va="bottom", fontsize=6, color=INK2)
                continue
            for (field, _, keep), v in zip(parts, found):
                share = 100 * v / sum(found)
                ax.bar(x, share, width, bottom=bottom, color=tint(col, keep), ec=BG, lw=0.9, zorder=3)
                if field == "rules_ms":
                    inside = share >= 12
                    ax.text(x, share / 2 if inside else share + 2.5, f"{share:.0f}%",
                            ha="center", va="center" if inside else "bottom", fontsize=6.5,
                            color=BG if inside else INK, zorder=5)
                bottom += share
    ax.tick_params(axis="x", length=0)
    ax.set_xlim(-0.6, len(worlds) - 0.4)
    ax.set_ylim(0, 100)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.grid(True, axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Share of the time (%)")
    title(ax, tag, "Parts")
    swatches = [Line2D([], [], ls="", marker="s", ms=6, mfc=tint(INK2, keep), mec="none", label=name)
                for _, name, keep in parts]
    ax.legend(handles=swatches, loc="lower right", bbox_to_anchor=(1, 1.03), ncol=len(parts),
              frameon=False, borderpad=0, borderaxespad=0, handletextpad=0.1, columnspacing=0.8)


def panel_play_parts(ax, tag=None):
    median, worlds = plays()
    shares(ax, tag, worlds, PARTS, lambda w, key: [median(w, key, field) for field, _, _ in PARTS],
           "Triples at the end")
    ax.set_xticks(range(len(worlds)))
    ax.set_xticklabels([compact(round(median(w, plot_audit.VERSIONS[0][0], "triples"))) for w in worlds])
    return audit_names()


def fig_audit_by_size(out, name):
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(COL_W, 4.5), height_ratios=(1.2, 1))
    handles = panel_play(a1, "(a)")
    panel_play_parts(a2, "(b)")
    fig.tight_layout(h_pad=1.4)
    legend(a1, handles, ncol=1)
    return save(fig, out, name)


# Quant3: change impact analysis
CIA_NAMES = {"sparql": "Analysis with SPARQL rules", "swrl": "Analysis with SWRL rules"}
CIA_PARTS = [("rules_ms", "Rules", 1.0), ("rest_ms", "Rest", 0.3)]


def cia_cells():
    """The cells of `RUN_CIA` that ended, as flat rows: the cells of one
    scenario that run all rules."""
    rows = []
    with open(RUN_CIA / "cells.jsonl", encoding="utf-8") as fh:
        for line in fh:
            c = json.loads(line)
            if c["status"] != "ok" or c["setting"] != "all" or c["scenario"] == "mixed":
                continue
            wall, rules = c["analysis"]["wall_ms"], c["analysis"]["rules_ms"]
            rows.append({"world": c["world"], "version": c["version"], "scenario": c["scenario"],
                         "changes": c.get("changes", 1), "triples": c["triples_start"], "wall_ms": wall,
                         "rules_ms": rules, "rest_ms": max(0.0, wall - rules),
                         "items": c["next_cycle"]["items"]})
    return rows


def per_scenario(rows, field):
    """The median of the passes of each scenario in `rows`."""
    found = {}
    for r in rows:
        found.setdefault(r["scenario"], []).append(r[field])
    return [statistics.median(values) for values in found.values()]


def analyses():
    """(the median of a field over the scenarios with one change, for a world
    and a version, or None, and the worlds from the smallest to the largest),
    from `RUN_CIA`."""
    rows = [r for r in cia_cells() if r["changes"] == 1]

    def median(world, key, field):
        found = per_scenario([r for r in rows if r["world"] == world and r["version"] == key], field)
        return statistics.median(found) if found else None

    return median, sorted({r["world"] for r in rows},
                          key=lambda w: median(w, plot_audit.VERSIONS[0][0], "triples"))


def cia_names():
    return [handle(c, m, CIA_NAMES[k]) for k, _, c, m in plot_audit.VERSIONS]


def panel_analysis(ax, tag=None):
    """The whole analysis, per version."""
    median, worlds = analyses()
    for key, name, col, mk in plot_audit.VERSIONS:
        pts = [(median(w, key, "triples"), median(w, key, "wall_ms")) for w in worlds]
        pts = [(x, y / 1000) for x, y in pts if y is not None]
        draw(ax, [x for x, _ in pts], [y for _, y in pts], col, mk)
    style(ax, "Triples at the start", "Time of an analysis (s)")
    ax.xaxis.set_major_formatter(FuncFormatter(thousands))
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.margins(x=0.08)
    title(ax, tag, "Whole analysis")
    return cia_names()


def panel_analysis_parts(ax, tag=None):
    """The share of the rules. A world in which no cell of a version ended
    has no bar of that version."""
    median, worlds = analyses()

    def values(world, key):
        found = [median(world, key, field) for field, _, _ in CIA_PARTS]
        return None if found[0] is None else found

    shares(ax, tag, worlds, CIA_PARTS, values, "Triples at the start")
    ax.set_xticks(range(len(worlds)))
    ax.set_xticklabels([compact(round(median(w, plot_audit.VERSIONS[0][0], "triples"))) for w in worlds])
    return cia_names()


def fig_cia_by_size(out, name):
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(COL_W, 4.5), height_ratios=(1.2, 1))
    handles = panel_analysis(a1, "(a)")
    panel_analysis_parts(a2, "(b)")
    fig.tight_layout(h_pad=1.4)
    legend(a1, handles, ncol=1)
    return save(fig, out, name)


def changes():
    """(the values of a field over the scenarios of `CIA_WORLD`, for a version
    and a number of changes, the numbers of changes)."""
    rows = [r for r in cia_cells() if r["world"] == CIA_WORLD]
    if not rows:
        raise Lacking(f"{RUN_CIA.name} holds no cell of the world {CIA_WORLD}")

    def values(key, n, field):
        return per_scenario([r for r in rows if r["version"] == key and r["changes"] == n], field)

    return values, sorted({r["changes"] for r in rows})


def changes_ticks(ax, levels):
    """The ticks of both axes of a panel by changes. The values span few
    decades, so each decade has two ticks."""
    ax.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 3)))
    ax.set_xticks(levels)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _pos=None: f"{v:g}"))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.margins(x=0.08)


def panel_changes_time(ax, tag=None):
    """The time of an analysis. The band holds the six scenarios."""
    values, levels = changes()
    for key, name, col, mk in plot_audit.VERSIONS:
        found = [(n, values(key, n, "wall_ms")) for n in levels]
        found = [(n, [v / 1000 for v in vs]) for n, vs in found if vs]
        xs = [n for n, _ in found]
        ax.fill_between(xs, [min(vs) for _, vs in found], [max(vs) for _, vs in found],
                        color=tint(col, 0.18), lw=0, zorder=2)
        draw(ax, xs, [statistics.median(vs) for _, vs in found], col, mk)
    style(ax, "Changes before one analysis", "Time of an analysis (s)")
    title(ax, tag, "Time")
    changes_ticks(ax, levels)
    return cia_names()


def panel_changes_items(ax, tag=None):
    """What the changes leave for the next audit cycle, under the first version."""
    values, levels = changes()
    key = plot_audit.VERSIONS[0][0]
    found = [(n, values(key, n, "items")) for n in levels]
    ax.fill_between(levels, [min(vs) for _, vs in found], [max(vs) for _, vs in found],
                    color=tint(INK2, 0.18), lw=0, zorder=2)
    draw(ax, levels, [statistics.median(vs) for _, vs in found], INK, "o")
    style(ax, "Changes before one analysis", "Items for the next cycle")
    title(ax, tag, "Impact")
    changes_ticks(ax, levels)


def fig_cia_by_changes(out, name):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(TEXT_W, 2.5))
    handles = panel_changes_time(a1, "(a)")
    panel_changes_items(a2, "(b)")
    fig.tight_layout(w_pad=2.0)
    legend(a1, handles)
    return save(fig, out, name)


# Quant1, Quant2 and Quant3: the time against the size of the graph, in one row

#: The names of the two versions in a panel of `fig_time_by_size`, the upper line first.
SIZE_NAMES = {"audit": [("swrl", "Guarded SWRL rules"), ("sparql", "SPARQL rules")],
              "cia": [("swrl", "SWRL rules"), ("sparql", "SPARQL rules")]}


def share_words(shares):
    """The smallest and the largest share of the rules as words: "2 to 3% of the time"."""
    lo, hi = round(min(shares)), round(max(shares))
    return f"{lo}% of the time" if lo == hi else f"{lo} to {hi}% of the time"


def triples_ticks(ax, ticks):
    ax.set_xticks(ticks)
    ax.xaxis.set_major_formatter(FuncFormatter(thousands))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.margins(x=0.08)


def key(ax, handles, notes=False, top=False):
    """The names of the lines inside a panel, in its lower right corner, on
    a white ground that covers the grid. With `top`, the names are in the
    upper right corner. With `notes`, every second row is a note in gray
    under the name before it."""
    leg = ax.legend(handles=handles, loc="upper right" if top else "lower right",
                    bbox_to_anchor=(1, 0.98 if top else 0.02), frameon=True,
                    facecolor=BG, edgecolor="none", framealpha=1, fancybox=False,
                    borderpad=0.15, borderaxespad=0, handlelength=1.7, handletextpad=0.5,
                    labelspacing=0.3, fontsize=7.5)
    if notes:
        for text in leg.get_texts()[1::2]:
            text.set_color(INK2)
            text.set_fontsize(7)
    return leg


def versions_panel(ax, points, shares, names, top=False):
    """The whole time of the two versions against the triples. `points` is
    {version: [(triples, seconds, world)]}, and `shares` {version: the share
    of the rules per world}. The caller sets the limits of the time axis,
    which the panels share. `top` goes to `key`."""
    marks = {key_: (col, mk) for key_, _, col, mk in plot_audit.VERSIONS}
    handles = []
    for version, name in names:
        col, mk = marks[version]
        pts = points[version]
        draw(ax, [x for x, _, _ in pts], [y for _, y, _ in pts], col, mk)
        handles.append(handle(col, mk, name))
        handles.append(Line2D([], [], ls="", label=share_words(shares[version])))
    style(ax)
    key(ax, handles, notes=True, top=top)
    return [y for pts in points.values() for _, y, _ in pts]


def fig_time_by_size(out, name):
    """One row across both columns: the 18 rules of the audit in one pass, a
    whole play, and one analysis of a change, each against the triples of
    its graph. The share of the rules in the time is a note in the key. The
    panels share the time axis: only the first one names it, so the panels
    stand close together, and a time reads the same in each of them."""
    rows = size_rows("A")
    fig, (a1, a2, a3) = plt.subplots(1, 3, figsize=(TEXT_W, 2.35), sharey=True)

    # (a) The 18 rules of the audit in one pass, per engine.
    shown = [l for l in LINES if any(r["reasoner"] == l[0] for r in rows)]
    for name_, _, col, mk in shown:
        pts = sorted((int(r["triples_in"]), seconds(r)) for r in rows if r["reasoner"] == name_)
        draw(a1, [p[0] for p in pts], [p[1] for p in pts], col, mk)
    times = [seconds(r) for r in rows if any(r["reasoner"] == l[0] for l in shown)]
    style(a1, "Triples of the input", "Time (s)")
    triples_ticks(a1, [2000, 10000, 100000])
    key(a1, [handle(c, m, n) for _, n, c, m in shown], top=True)
    title(a1, "(a)", "The 18 rules of the audit")

    # (b) A whole play, per version.
    cells = plot_audit.read(*RUN_AUDIT)

    def play(world, version, field):
        return statistics.median(c[field] for c in cells[(world, version)])

    worlds = sorted({w for w, _ in cells}, key=lambda w: play(w, "sparql", "triples"))
    points, shares = {}, {}
    for version, _ in SIZE_NAMES["audit"]:
        points[version] = [(play(w, version, "triples"), play(w, version, "play_s"), w) for w in worlds]
        parts = [[play(w, version, field) for field, _, _ in PARTS] for w in worlds]
        shares[version] = [100 * p[0] / sum(p) for p in parts]
    times += versions_panel(a2, points, shares, SIZE_NAMES["audit"])
    a2.set_xlabel("Triples at the end of the audit")
    triples_ticks(a2, [2000, 10000, 100000])
    title(a2, "(b)", "A whole audit")

    # (c) One analysis of a change, per version. A world in which no cell of a
    # version ended has no point of that version.
    analysis, worlds = analyses()
    points, shares = {}, {}
    for version, _ in SIZE_NAMES["cia"]:
        ended = [w for w in worlds if analysis(w, version, "wall_ms") is not None]
        points[version] = [(analysis(w, version, "triples"), analysis(w, version, "wall_ms") / 1000, w)
                           for w in ended]
        shares[version] = [100 * analysis(w, version, "rules_ms")
                           / (analysis(w, version, "rules_ms") + analysis(w, version, "rest_ms"))
                           for w in ended]
    times += versions_panel(a3, points, shares, SIZE_NAMES["cia"], top=True)
    a3.set_xlabel("Triples at the start of the analysis")
    triples_ticks(a3, [2000, 10000, 100000])
    title(a3, "(c)", "One change impact analysis")

    a1.set_ylim(min(times) * 0.7, max(times) * 1.6)
    for ax in (a2, a3):
        ax.tick_params(axis="y", which="both", length=0)
    fig.tight_layout(w_pad=0.9)
    return save(fig, out, name)


#: Each figure: its name, the constants that it reads, and its function.
FIGURES = [
    ("fincomp_eval1_rules_by_k", ("RUN_RULES",), fig_rules_by_k),
    ("fincomp_eval1_rules_by_k_a", ("RUN_RULES",), graph(panel_rules_together, ncol=3)),
    ("fincomp_eval1_rules_by_k_b", ("RUN_RULES",), graph(panel_rules_alone, ncol=3)),
    ("fincomp_eval1_common_rules_by_k", ("RUN_RULES",), fig_common_rules_by_k),
    ("fincomp_eval1_common_rules_by_k_a", ("RUN_RULES",), graph(panel_common_rules(LINES), ncol=3)),
    ("fincomp_eval1_common_rules_by_k_b", ("RUN_RULES",), graph(panel_common_rules(WITHOUT_HERMIT), ncol=2)),
    ("fincomp_eval1_audit_rules_by_size", ("RUN_SIZES",), fig_audit_rules_by_size("A")),
    ("fincomp_eval1_audit_rules_hermit_by_size", ("RUN_SIZES",), fig_audit_rules_by_size("B")),
    ("fincomp_eval2_audit_by_size", ("RUN_AUDIT",), fig_audit_by_size),
    ("fincomp_eval2_audit_by_size_a", ("RUN_AUDIT",), graph(panel_play, ncol=1)),
    ("fincomp_eval2_audit_by_size_b", ("RUN_AUDIT",), graph(panel_play_parts, height=2.2, ncol=1)),
    ("fincomp_eval2_audit_rules_by_size", ("RUN_AUDIT",), graph(panel_play_rules, ncol=1)),
    ("fincomp_eval3_cia_by_size", ("RUN_CIA",), fig_cia_by_size),
    ("fincomp_eval3_cia_by_size_a", ("RUN_CIA",), graph(panel_analysis, ncol=1)),
    ("fincomp_eval3_cia_by_size_b", ("RUN_CIA",), graph(panel_analysis_parts, height=2.2, ncol=1)),
    ("fincomp_eval3_cia_by_changes", ("RUN_CIA",), fig_cia_by_changes),
    ("fincomp_eval3_cia_by_changes_a", ("RUN_CIA",), graph(panel_changes_time, ncol=1)),
    ("fincomp_eval3_cia_by_changes_b", ("RUN_CIA",), graph(panel_changes_items)),
    ("fincomp_eval_time_by_size", ("RUN_SIZES", "RUN_AUDIT", "RUN_CIA"), fig_time_by_size),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-o", "--out-dir", type=Path, default=PAPER,
                    help=f"the folder of the figures (default: {PAPER})")
    ap.add_argument("--only", default="", help="draw only the figures with this text in their name")
    args = ap.parse_args()
    constants = ("RUN_RULES", "RUN_SIZES", "RUN_AUDIT", "RUN_CIA")
    if all(globals()[name] is None for name in constants):
        raise SystemExit("name the result folders at the top of tools/plot_paper.py first: " + ", ".join(constants))
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    setup()
    for name, needs, draw_figure in FIGURES:
        if args.only not in name:
            continue
        unset = [need for need in needs if globals()[need] is None]
        if unset:
            print(f"left out: {name}, because {', '.join(unset)} names no folder")
            continue
        try:
            print(draw_figure(out, name))
        except Lacking as lacking:
            print(f"left out: {name}, because {lacking}")


if __name__ == "__main__":
    main()
