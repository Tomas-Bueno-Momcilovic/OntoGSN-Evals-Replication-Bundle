"""Write the lists of the supplementary material of the paper, as LaTeX tables.

Reads the vendored OntoGSN (`vendor/ontogsn/`) and the generated list of the
audit (`docs/CQ-AUDIT.md`), and starts nothing. Each table is a `longtable`
for one column of text: `supplement.tex` of the paper switches to one column
before it includes the three files.

    python tools/tables_paper.py                 # into ../ontogsn_jws_paper/tables
    python tools/tables_paper.py -o <folder>

| File | Table | Source |
| --- | --- | --- |
| `supp_competency_questions.tex` | The reads of every part, in one table | The rows below |
| | The reads of OntoGSN-Main (GSN assurance practice) | `vendor/ontogsn/ontology/queries/registry.csv` |
| | The reads of the audit: its transitions, then its runner | Tables 1 and 3 of `docs/CQ-AUDIT.md` |
| | The reads of change management: the walk, the reads of the Augmentation, the change impact analysis | `registry.csv`, and `UPSTREAM_CHANGE` of `tools/gen_cq_audit.py` |
| | The reads of the Augmentation that no other part lists | `vendor/ontogsn/augmentation/queries/registry.csv` |
| `supp_operations.tex` | The writes of every part, in one table | The rows below |
| | The writes of OntoGSN-Main | `vendor/ontogsn/ontology/queries/registry.csv` |
| | The operations of the audit, each with all its queries | Table 4 of `docs/CQ-AUDIT.md` |
| | The writes of the change impact analysis | `registry.csv` |
| `supp_swrl_rules.tex` | The SWRL rules of OntoGSN-Main, by section of the standard | `vendor/ontogsn/ontology/ontogsn-main.ttl`, and the sections of `RULE_SECTIONS` |
| | The SWRL rules of the Augmentation, in the order of its registry | `vendor/ontogsn/augmentation/ontogsn-augmentation.ttl` |

Only a read (SELECT or ASK) counts as a competency question. A write records
an operation, so the writes have a file and a section of their own. In both
tables, a heading line names the part that the rows below it come from. The
queries of the domain (`process/domain/`) and the
rules of the change impact analysis (`RL-CM-`) are in no table.

Run `python tools/gen_cq_audit.py` first when a query or the process changed:
this tool reads the tables of `docs/CQ-AUDIT.md` and does not make them. The
counts that the paper states are in `EXPECT`. The tool stops when a source
gives another count, so a table never differs from the text of the paper
without a notice.
"""
import argparse
import csv
import re
import sys
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF, RDFS
from rdflib.collection import Collection

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_cq_audit  # noqa: E402

VENDOR = ROOT / "vendor" / "ontogsn"
MAIN_TTL = VENDOR / "ontology" / "ontogsn-main.ttl"
AUG_TTL = VENDOR / "augmentation" / "ontogsn-augmentation.ttl"
MAIN_REGISTRY = VENDOR / "ontology" / "queries" / "registry.csv"
AUG_REGISTRY = VENDOR / "augmentation" / "queries" / "registry.csv"
HUB_REGISTRY = ROOT / "registry.csv"
CQ_AUDIT = ROOT / "docs" / "CQ-AUDIT.md"
PAPER = ROOT.parent / "ontogsn_jws_paper" / "tables"

SWRL = Namespace("http://www.w3.org/2003/11/swrl#")
#: The prefixes of the terms in a rule. The prefix of the ontology of a table is left out.
PREFIXES = {"https://w3id.org/OntoGSN/ontology#": "gsn",
            "https://w3id.org/OntoGSN/augmentation#": "gsnaug",
            "http://www.w3.org/ns/prov#": "prov",
            "http://purl.org/dc/terms/": "dcterms",
            "http://schema.org/": "schema",
            "http://www.w3.org/ns/shacl#": "sh",
            "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf",
            "http://www.w3.org/2000/01/rdf-schema#": "rdfs",
            "http://www.w3.org/2002/07/owl#": "owl",
            "http://www.w3.org/2003/11/swrlb#": "swrlb",
            "http://swrl.stanford.edu/ontologies/built-ins/3.3/swrlx.owl#": "swrlx"}
#: The sections of the standard, in the order of the paper.
SECTIONS = ["Core GSN", "Argument Pattern Extension", "Modular Extension",
            "Confidence Argument Extension", "Dialectic Extension"]
#: The section of each SWRL rule of OntoGSN-Main, by the label of the rule. OntoGSN-Main states no
#: section. The source is `development/design/ontogsn-design-sections.ttl`
#: of OntoGSN_fortiss at 4ef8ade, and the hub does not vendor that file. A rule without an entry
#: stops the tool.
RULE_SECTIONS = {
    "Core GSN": (
        "Assumption False Propagation", "Assumption Invalidation", "Context Inheritance",
        "Context Relation Creation", "Context Scope", "Context Scope Inheritance",
        "Contextual Relation", "Contradictory Goal Truth", "Evidential Relation", "Goal Top Flag",
        "Inferential Relation", "Inferential Relation (Goal)", "Mixed Support Invalidation",
        "Relation False Propagation", "Solution Propagation (False)",
        "Solution Propagation (True)", "Support Closure", "Support Cycle Invalidation",
        "Support Cycle Relationship Invalidation", "Support Relation Creation",
    ),
    "Argument Pattern Extension": (
        "Final Pattern Invalidation", "Template Undeveloped Invalidation (A)",
        "Template Undeveloped Invalidation (B)",
    ),
    "Modular Extension": (
        "Away Goal Invalidation", "Context Consistency", "Context Contract Invalidation",
        "Contract Activation", "Contract Relation Invalidation", "Contract Support Invalidation",
        "Contract Violation Relation", "Cross-Module Away Context", "Cross-Module Away Support",
        "Cross-Module Support", "Duplicate Identifier Invalidation", "Module Context Closure",
        "Module Context Cycle Invalidation", "Module Context Cycle Relationship Invalidation",
        "Module Context Propagation", "Module Membership", "Module Support Propagation",
        "Nested Module Membership", "Public Context Propagation", "Public Contract Invalidation",
        "Substitution Invalidation",
    ),
    "Confidence Argument Extension": (
        "Confidence Relation Creation", "Duplicate ACP Identifier Invalidation",
        "Goal Confidence Relation", "Goal-Strategy Confidence", "Solution Confidence Relation",
        "Strategy Confidence Relation",
    ),
    "Dialectic Extension": (
        "Challenge Chain Invalidation", "Challenge Closure", "Challenge Cycle Invalidation",
        "Challenge Cycle Relationship Invalidation", "Challenge Defeat", "Challenge Doubt",
        "Challenge Relation Creation", "Context Doubt Propagation", "Defeated Invalidation",
        "Defeater Declaration", "Goal Top Flag (Challenge)", "Support Doubt Propagation",
        "Undeveloped Defeat",
    ),
}
SECTION_OF = {label: section for section, labels in RULE_SECTIONS.items() for label in labels}
#: What the paper states: the tool stops at another count.
EXPECT = {"main reads": 34, "main writes": 16, "audit reads": 59, "audit reads main": 29,
          "operations": 82, "operations main": 36, "audit writes": 125, "main rules": 63, "aug rules": 19,
          "change reads": 24, "change writes": 15, "other reads": 3}


def expect(name, found):
    if found != EXPECT[name]:
        raise SystemExit(f"{name}: the source has {found}, and the paper states {EXPECT[name]}")


# LaTeX

SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
           "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
           "<": r"\textless{}", ">": r"\textgreater{}", "\u2014": "---", "\u2013": "--"}


def tex(text):
    """Plain text as LaTeX."""
    return "".join(SPECIAL.get(c, c) for c in text)


def mono(text):
    """An identifier in the fixed-width font. A line can break after an underscore."""
    return r"\texttt{" + tex(text).replace(r"\_", r"\_\allowbreak ") + "}"


def prose(text):
    """A cell of a registry or of the Markdown list as LaTeX: code in backticks,
    emphasis in stars, and quotation marks in pairs."""
    parts = re.split(r"(`[^`]*`)", text.strip())
    out = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            out.append(mono(part[1:-1]))
            continue
        part = tex(part)
        part = re.sub(r"\*([^*]+)\*", r"\\emph{\1}", part)
        part = re.sub(r'"([^"]*)"', r"``\1''", part)
        out.append(part)
    return "".join(out)


def longtable(columns, head, caption, label, rows, cells=None, stretch=None):
    """A `longtable` in small type. A row is a list of cells, or a string for
    a line across all columns (the name of a group).

    `cells` gives one LaTeX declaration for each column, such as a larger
    type, or an empty string. The declaration holds for the cells of the
    column and not for its heading. `stretch` is the factor of the space
    between two rows."""
    n = len(head)
    cells = cells or ("",) * n
    spec = "@{}" + "".join(r">{\raggedright\arraybackslash%s}p{%.2f\linewidth}" % (c, w)
                           for c, w in zip(cells, columns)) + "@{}"
    heading = " & ".join((r"\footnotesize" if c else "") + r"\textbf{%s}" % h
                         for c, h in zip(cells, head)) + r" \\"
    lines = [r"\begingroup", r"\footnotesize", r"\setlength{\tabcolsep}{4pt}"]
    if stretch:
        lines.append(r"\renewcommand{\arraystretch}{%s}" % stretch)
    lines += [r"\begin{longtable}{%s}" % spec,
             r"\caption{%s}\label{%s}\\" % (caption, label),
             r"\toprule", heading, r"\midrule", r"\endfirsthead",
             r"\toprule", heading, r"\midrule", r"\endhead",
             r"\bottomrule", r"\endfoot"]
    first = True
    for row in rows:
        if isinstance(row, str):
            if not first:
                lines.append(r"\addlinespace[0.5em]")
            lines.append(r"\multicolumn{%d}{@{}l}{\textit{%s}} \\*" % (n, row))
        else:
            lines.append(" & ".join(row) + r" \\")
        first = False
    lines += [r"\end{longtable}", r"\endgroup", ""]
    return "\n".join(lines)


# Competency questions and operations

def registry(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def markdown_table(text, title):
    """The rows of the table under the heading `title` of a Markdown file, as lists of cells."""
    start = text.index(title)
    rows = []
    for line in text[start:].splitlines()[1:]:
        if line.startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif rows:
            break
    return rows[2:]   # without the head and its rule


def ontology_name(cell):
    return {"OntoGSN": "Main", "Augmentation": "Augmentation"}[cell]


def group(title, rows):
    """The heading line of a part with the number of its rows, then the rows."""
    return [f"{title} ({len(rows)})"] + rows


def change_ids(kind):
    """The queries of the change impact analysis (`process/impact/cia/`) of one kind, `RQ` or `WQ`,
    in the order of the registry."""
    return [r["id"] for r in registry(HUB_REGISTRY)
            if r["id"].startswith(kind + "-CM-") and r["file"].startswith("process/impact/cia/")]


def competency_questions():
    """Only a read (SELECT or ASK) is a competency question: it answers a question over the case.
    One table holds the reads of every part, under one heading line for each part."""
    audit = gen_cq_audit.Audit()

    def row(i):
        return [mono(i), prose(audit.question(i)), ontology_name(audit.onto(i))]

    reads = sorted(r["id"] for r in registry(MAIN_REGISTRY) if r["id"].startswith("RQ-"))
    expect("main reads", len(reads))
    rows = group("GSN assurance practice: the catalog of OntoGSN-Main", [row(i) for i in reads])

    text = CQ_AUDIT.read_text(encoding="utf-8")
    table = markdown_table(text, "### Table 1: the reads")
    expect("audit reads", len(table))
    expect("audit reads main", sum(r[3] == "OntoGSN" for r in table))
    runner = {r[0] for r in markdown_table(text, "### Table 3: the reads of the runner")}
    cells = [[prose(r[0]), prose(r[1]), ontology_name(r[3])] for r in table]
    rows += group("Within an audit cycle: the transitions of the RSC audit",
                  [c for r, c in zip(table, cells) if r[0] not in runner])
    rows += group("Within an audit cycle: the runner of the RSC audit",
                  [c for r, c in zip(table, cells) if r[0] in runner])

    walk = sorted(r["id"] for r in registry(HUB_REGISTRY)
                  if r["id"].startswith("RQ-CM-") and r["file"].startswith("process/impact/RQ-"))
    upstream = list(gen_cq_audit.UPSTREAM_CHANGE)
    analysis = change_ids("RQ")
    expect("change reads", len(walk) + len(upstream) + len(analysis))
    rows += group("Between audit cycles: the walk from a changed artefact", [row(i) for i in walk])
    rows += group("Between audit cycles: the change-impact reads of OntoGSN-Augmentation",
                  [row(i) for i in upstream])
    rows += group("Between audit cycles: the change impact analysis", [row(i) for i in analysis])

    listed = {r[0].strip("`") for r in table} | set(upstream)
    other = sorted(r["id"] for r in registry(AUG_REGISTRY)
                   if r["id"].startswith("RQ-") and r["id"] not in listed)
    expect("other reads", len(other))
    rows += group("Other reads of the catalog of OntoGSN-Augmentation", [row(i) for i in other])

    return longtable((0.32, 0.52, 0.12), ("Query", "Competency question", "Ontology"),
                     "The competency questions, by the part of the evaluation that they come from, with one "
                     "SPARQL read for each question. The reads of the RSC audit are in the order of its "
                     "process. The last column names the ontology that the query needs: OntoGSN-Main alone, "
                     "or the Augmentation. A query that two parts use is in both parts.",
                     "tab:supp-cq", rows)


def operations():
    """A write (INSERT, DELETE or CONSTRUCT) records an operation, and is no competency question.
    One table holds the writes of every part, under one heading line for each part."""
    audit = gen_cq_audit.Audit()

    def row(i):
        return [prose(audit.question(i)), mono(i), ontology_name(audit.onto(i))]

    writes = sorted(r["id"] for r in registry(MAIN_REGISTRY) if r["id"].startswith("WQ-"))
    expect("main writes", len(writes))
    rows = group("GSN assurance practice: the catalog of OntoGSN-Main", [row(i) for i in writes])

    table = markdown_table(CQ_AUDIT.read_text(encoding="utf-8"), "### Table 4: the operations")
    expect("operations", len(table))
    expect("operations main", sum(r[4] == "OntoGSN" for r in table))
    queries = [re.findall(r"`([^`]+)`", r[0]) for r in table]
    expect("audit writes", sum(len(q) for q in queries))
    rows += group("Within an audit cycle: the activities of the RSC audit",
                  [[prose(r[1]), r" \newline ".join(mono(q) for q in found), ontology_name(r[4])]
                   for r, found in zip(table, queries)])

    analysis = change_ids("WQ")
    expect("change writes", len(analysis))
    rows += group("Between audit cycles: the change impact analysis", [row(i) for i in analysis])

    return longtable((0.45, 0.39, 0.12), ("Operation", "Query", "Ontology"),
                     "The operations, by the part of the evaluation that they come from. The operations of "
                     "the RSC audit are what its activities record in the AC, in the order of its process. "
                     "Several queries can record one operation. The last column names the ontology that "
                     "the queries need: OntoGSN-Main alone, or the Augmentation.",
                     "tab:supp-operations", rows)


# SWRL rules

def term(g, node, home):
    """A class, a property, a built-in or an individual with its prefix. The
    prefix `home` of the ontology of the table is left out."""
    iri = str(node)
    for base, prefix in PREFIXES.items():
        if iri.startswith(base):
            name = iri[len(base):]
            return name if prefix == home else f"{prefix}:{name}"
    raise SystemExit(f"a term without a prefix in PREFIXES: {iri}")


def argument(g, node, home):
    if node is None:
        return "?"
    if isinstance(node, Literal):
        return str(node).lower() if isinstance(node.value, bool) else f'"{node}"'
    if (node, RDF.type, SWRL.Variable) in g:
        return "?" + re.split(r"[#/:]", str(node))[-1].lower()
    return term(g, node, home)


def atom(g, node, home):
    def args(*nodes):
        return "(" + ", ".join(argument(g, n, home) for n in nodes) + ")"
    cls = g.value(node, SWRL.classPredicate)
    if cls is not None:
        return term(g, cls, home) + args(g.value(node, SWRL.argument1))
    prop = g.value(node, SWRL.propertyPredicate)
    if prop is not None:
        return term(g, prop, home) + args(g.value(node, SWRL.argument1), g.value(node, SWRL.argument2))
    builtin = g.value(node, SWRL.builtin)
    if builtin is not None:
        return term(g, builtin, home) + args(*Collection(g, g.value(node, SWRL.arguments)))
    for kind, name in ((SWRL.DifferentIndividualsAtom, "differentFrom"), (SWRL.SameIndividualAtom, "sameAs")):
        if (node, RDF.type, kind) in g:
            return name + args(g.value(node, SWRL.argument1), g.value(node, SWRL.argument2))
    raise SystemExit(f"an atom of an unknown kind: {list(g.predicate_objects(node))}")


def rules(path, home):
    """The rules of a Turtle file: label, section (`RULE_SECTIONS`), body and head as lists of atoms."""
    g = Graph()
    g.parse(path, format="turtle")
    out = []
    for imp in g.subjects(RDF.type, SWRL.Imp):
        label = g.value(imp, RDFS.label)
        section = SECTION_OF.get(str(label))
        out.append({"label": str(label) if label else "", "section": str(section) if section else "",
                    "body": [atom(g, a, home) for a in Collection(g, g.value(imp, SWRL.body))],
                    "head": [atom(g, a, home) for a in Collection(g, g.value(imp, SWRL.head))]})
    return out


def atoms(found):
    """The atoms of a body or a head in the fixed-width font, joined by the sign of a conjunction.
    An atom stays on one line: a line breaks only after the sign."""
    return r"~$\wedge$ ".join(r"\mbox{\texttt{" + tex(a) + "}}" for a in found)


def rule_row(rule):
    return [tex(rule["label"]), atoms(rule["body"]), atoms(rule["head"])]


def swrl_rules():
    main = rules(MAIN_TTL, "gsn")
    expect("main rules", len(main))
    unknown = sorted(r["label"] for r in main if r["section"] not in SECTIONS)
    if unknown:
        raise SystemExit(f"rules without a section in RULE_SECTIONS: {unknown}")
    rows = []
    for section in SECTIONS:
        found = sorted((r for r in main if r["section"] == section), key=lambda r: r["label"])
        if found:
            rows.append(f"{section} ({len(found)})")
            rows += [rule_row(r) for r in found]
    widths, head = (0.19, 0.47, 0.30), ("Rule", "If", "Then")
    # The fixed-width font is smaller than the text font of the same size, so the atoms
    # get the next size. A long name of a rule continues with an indent.
    look = {"cells": (r"\hangindent=1em\hangafter=1", r"\small", r"\small"), "stretch": 1.5}
    out = [longtable(widths, head,
                     "The 63 SWRL rules of OntoGSN-Main 1.5.0, by section of the GSN standard. A name with "
                     "a question mark is a variable. Terms without a prefix are in the namespace "
                     r"\texttt{gsn:}.", "tab:supp-rules-main", rows, **look)]

    aug = rules(AUG_TTL, "gsnaug")
    expect("aug rules", len(aug))
    order = {r["text"]: int(r["order"]) for r in registry(AUG_REGISTRY) if r["id"].startswith("RL-")}
    missing = [r["label"] for r in aug if r["label"] not in order]
    if missing:
        raise SystemExit(f"rules of the Augmentation that its registry does not name: {missing}")
    rows = [rule_row(r) for r in sorted(aug, key=lambda r: order[r["label"]])]
    out.append(longtable(widths, head,
                         "The 19 SWRL rules of OntoGSN-Augmentation 0.8.0, in the order of its registry. "
                         r"Terms without a prefix are in the namespace \texttt{gsnaug:}.",
                         "tab:supp-rules-aug", rows, **look))
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-o", "--out-dir", type=Path, default=PAPER,
                    help=f"the folder of the tables (default: {PAPER})")
    out = ap.parse_args().out_dir
    out.mkdir(parents=True, exist_ok=True)
    note = "% Generated by fincomp_ac/tools/tables_paper.py. Do not edit: run the tool again.\n"
    for name, make in (("supp_competency_questions.tex", competency_questions),
                       ("supp_operations.tex", operations),
                       ("supp_swrl_rules.tex", swrl_rules)):
        path = out / name
        path.write_text(note + make(), encoding="utf-8", newline="\n")
        print(path)


if __name__ == "__main__":
    main()
