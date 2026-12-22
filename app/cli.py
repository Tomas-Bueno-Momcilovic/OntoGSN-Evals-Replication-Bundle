#!/usr/bin/env python3
"""app/cli.py: the command line of the hub, started by ./hub.py at the hub
root.

    python hub.py process [NAME]
    python hub.py --root PATH run new|load|play|status|replay|report ...

`--root PATH` (before the subcommand) redirects every path: the root of a
world (`tools/gen_world.py`), of a selftest, or of the example of the
OntoGSN Workbench. This repository holds no case at its own root, so the
verb `run` needs `--root`.

The builder of the assurance case, with the verbs `worklist`, `instantiate`,
`connect` and `audit`, is in the OntoGSN Workbench (`tools/builder/`). It
also writes a snapshot of a run as the files of a case.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    # Refusals go to stderr and they carry the same prose as the rest: an
    # em-dash or a tick mangled into an escape makes a refusal look like a bug.
    sys.stderr.reconfigure(encoding="utf-8")

#: The hub's own tree. This file sits in <hub>/app/.
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tools"))
from app import hublib  # noqa: E402


def cmd_process(root: Path, args) -> int:
    """The software auditing process: a report of its steps, their queries
    and how far OntoGSN covers each. A read."""
    import ac_process
    from ac import process as _proc
    try:
        rec = _proc.view(str(root), args.name or None)
    except _proc.ProcessError as exc:
        print("process refused: %s" % exc, file=sys.stderr)
        return 2
    ac_process._print_report(rec)
    return 0


def _pairs(pairs):
    out = {}
    for pair in pairs or []:
        name, sep, value = pair.partition("=")
        if not sep or not name:
            raise ValueError("a value is name=value, not %r" % pair)
        out[name] = value
    return out


def _uploads(values):
    """Evidence files named by path (upload=PATH[,PATH...]): read and passed
    on by their file name, which becomes the label."""
    import base64
    from ac import runner
    paths = runner.labels_of(values.get("upload"))
    files = []
    for path in paths:
        with open(path, "rb") as fh:
            files.append({"name": os.path.basename(path), "data": base64.b64encode(fh.read()).decode("ascii")})
    if paths:
        values["upload"] = "\n".join(f["name"] for f in files)
    return files


def _print_run(status) -> None:
    print("run %s (%s): %d triples, %d steps logged" % (status["name"], status["spec"], status["triples"],
                                                       len(status["log"])))
    print("  audit %s, namespace %s" % (status.get("audit") or "(not started)", status["namespace"]))
    rules = status.get("rules") or {}
    print("  rules as %s: %s" % (rules.get("engine", "sparql").upper(), ", ".join(rules.get("select") or []) or "none"))
    last = next((e for e in reversed(status["log"]) if e.get("do") == "run"), None)
    if last and last.get("rules"):
        # All rules run after every box: name the ones that changed the graph.
        fired = last["rules"]
        changed = ["%s +%d -%d %.0fms" % (k, v.get("added") or 0, v.get("removed") or 0, v["ms"])
                   for k, v in fired.items() if v.get("added") or v.get("removed")]
        print("  last box %s, rules %.0fms: %s" % (last["step"], sum(v["ms"] for v in fired.values()),
                                                 ", ".join(changed) or "no change"))
    if not status["tasks"]:
        print("  no open task")
    for t in status["tasks"]:
        keys = "/".join(str(v) for v in t["keys"].values())
        if t["kind"] == "choice":
            print("  %-5s choose at %s  %s" % (t["id"], t["step"], keys))
            for o in t["options"]:
                print("          -> %-34s %s" % (o["to"], o.get("guard") or o.get("path") or ""))
        else:
            fields = ", ".join(f["name"] + ("*" if f["required"] else "")
                               + ("=" + str(f["default"]) if "default" in f else "")
                               + (" (made: %s)" % f["value"] if f.get("auto") else "")
                               for f in t.get("form") or [])
            print("  %-5s %s  %s%s%s" % (t["id"], t["step"], keys, "  [" + fields + "]" if fields else "",
                                         "  (may run again)" if t.get("repeat") else ""))


def cmd_run(root: Path, args) -> int:
    """A run of the auditing process (tools/ac/runner.py): data entry into the
    run's own domain, the boxes, the choices between arrows. A run is a
    working copy of one audit cycle, outside the case."""
    from ac import runner
    try:
        if args.action == "list":
            for name in runner.list_runs(str(root)):
                print(name)
            return 0
        if args.action == "new":
            run = runner.Run.create(str(root), args.run, namespace=args.namespace, rules=args.rules,
                                    store=args.store)
        elif args.action == "replay":
            run = runner.Run.load(str(root), args.run)
            import shutil
            import tempfile
            other = tempfile.mkdtemp(prefix="hubreplay-")
            try:
                again = runner.replay(str(root), args.run, run.state["log"], namespace=run.namespace,
                                      rules=args.rules or run.engine, folder=os.path.join(other, args.run),
                                      store=args.store or run.state.get("database"))
            finally:
                shutil.rmtree(other, ignore_errors=True)
            same = [(t["step"], t["keys"], t["state"]) for t in run.state["tasks"]] == \
                   [(t["step"], t["keys"], t["state"]) for t in again.state["tasks"]]
            print("replayed %d steps: %s, %d triples against %d" % (len(run.state["log"]),
                  "the same tasks" if same else "OTHER TASKS", len(again.graph), len(run.graph)))
            # The replay's times go to a file of their own: the run's log
            # keeps the times it was recorded with.
            path = runner.save_timings(run, again)
            print("the times of its queries: %s" % os.path.relpath(path, str(root)))
            return 0 if same and len(again.graph) == len(run.graph) else 1
        elif args.action == "report":
            from ac import timing
            run = runner.Run.load(str(root), args.run)
            if args.timings:
                with open(args.timings, encoding="utf-8") as fh:
                    kept = json.load(fh)
                print("the replay of %s, %s" % (kept.get("replayed"), args.timings))
                rep = run.timing(kept["log"], kept.get("rules"), kept.get("machine"))
            else:
                rep = run.timing()
                for name in runner.list_timings(run):
                    print("also measured: %s (--timings)" % name)
            print(timing.text(rep, top=args.top))
            return 0
        else:
            run = runner.Run.load(str(root), args.run)
            if args.action == "enter":
                values = _pairs(args.values)
                run.enter(args.what, values, files=_uploads(values))
            elif args.action == "do":
                run.do(args.task, _pairs(args.values))
            elif args.action == "choose":
                run.choose(args.task, args.arrow)
            elif args.action == "close":
                run.close(args.task)
            elif args.action == "load":
                from ac import loader
                entries = loader.load(run, args.spec)
                print("entered %d facts from the domain ontologies" % len(entries))
            elif args.action == "play":
                from ac import play
                phases = play.Play(run, args.spec).play(
                    snapshots=not args.no_snapshots,
                    progress=(lambda n, t: print("  %4d  %s %s" % (n, t["step"], "/".join(
                        str(v) for v in t["keys"].values())), flush=True)) if args.verbose else None)
                print("played to the end: %d snapshots (%s)" % (len(phases), ", ".join(phases)))
        _print_run(run.status())
        return 0
    except (runner.RunError, ValueError, OSError) as exc:
        print("run refused: %s" % exc, file=sys.stderr)
        return 2


def main() -> int:
    ap = argparse.ArgumentParser(description="the command line of the hub")
    ap.add_argument("--root", default=None, metavar="PATH",
                    help="the root of a case, before the verb: a world of tools/gen_world.py, for example")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("process", help="the software auditing process (process/): report "
                                       "its steps, their queries and their coverage")
    p.add_argument("name", nargs="?", help="the process spec (default: the only one)")

    p = sub.add_parser("run", help="a run of the auditing process (assurance/runs/): enter the domain, "
                                   "run the boxes, choose between arrows")
    rs = p.add_subparsers(dest="action", required=True)
    rs.add_parser("list", help="the runs")
    q = rs.add_parser("new", help="start a run: one audit cycle")
    q.add_argument("run", nargs="?", help="its name, the cycle (default: the year)")
    q.add_argument("--namespace", help="the namespace of its domain entries "
                                       "(default: https://w3id.org/OntoGSN/example/audit-domain/<run>#)")
    q.add_argument("--rules", choices=("sparql", "swrl"),
                   help="the engine of the OntoGSN rules the run applies after each box: the SPARQL "
                        "twins or the SWRL twins (default: rules.engine of process/rsc-audit.json)")
    q.add_argument("--store", help="the store that holds the run's graph while the run works: rdflib, "
                                   "oxigraph or graphdb, and after a + the options of tools/ac/stores.py "
                                   "(default: process.database of hub.json)")
    q = rs.add_parser("status", help="the open tasks of a run")
    q.add_argument("run")
    q = rs.add_parser("replay", help="replay a run from its log, in a throwaway folder, and compare; the times "
                                     "of the replay's queries go to <run>/timings/")
    q.add_argument("run")
    q.add_argument("--rules", choices=("sparql", "swrl"),
                   help="the engine of the rules in the replay (default: the run's)")
    q.add_argument("--store", help="the store of the replay: rdflib, oxigraph or graphdb (default: the run's)")
    q = rs.add_parser("report", help="what the queries of a run cost: per kind, box, arrow, query file, "
                                     "rule and phase, with the count, total, median and maximum in ms")
    q.add_argument("run")
    q.add_argument("--timings", help="a file under <run>/timings/ that a replay wrote (default: the run's own log)")
    q.add_argument("--top", type=int, default=15, help="rows per table (default: 15)")
    q = rs.add_parser("enter", help="simulated data entry into the run's domain")
    q.add_argument("run")
    q.add_argument("what", help="software, requirement, control, person, procedure or store")
    q.add_argument("values", nargs="*", help="name=value ...; the label takes one label per line or "
                                             "between commas, and the identifiers are made")
    q = rs.add_parser("do", help="run the box of an open task")
    q.add_argument("run")
    q.add_argument("task")
    q.add_argument("values", nargs="*", help="name=value ...")
    q = rs.add_parser("choose", help="settle a choice: the arrow, its target box, or happy")
    q.add_argument("run")
    q.add_argument("task")
    q.add_argument("arrow")
    q = rs.add_parser("close", help="close an open task without running it (again)")
    q.add_argument("run")
    q.add_argument("task")
    q = rs.add_parser("load", help="enter the facts of existing domain ontologies, through the data entry "
                                   "(process/load.json under the root)")
    q.add_argument("run")
    q.add_argument("--spec", help="the load spec (default: process/load.json under the root)")
    q = rs.add_parser("play", help="act out a recorded audit cycle over the run, phase by phase, with a "
                                   "snapshot of the case after each (process/play.json under the root)")
    q.add_argument("run")
    q.add_argument("--spec", help="the play spec (default: process/play.json under the root)")
    q.add_argument("--no-snapshots", action="store_true", help="keep no snapshot")
    q.add_argument("--verbose", action="store_true", help="print each task as it is acted on")

    args = ap.parse_args()
    root = Path(args.root).resolve() if args.root else hublib.ROOT
    if not args.root and args.cmd != "process" and not (Path(hublib.ROOT) / "assurance").is_dir():
        # This repository holds no case at its own root, and a verb must not
        # start one there by accident.
        print("no case at the root of this repository: name the root of a case before the verb, "
              "for example", file=sys.stderr)
        print("    python hub.py --root <the folder of a world> %s" % args.cmd, file=sys.stderr)
        return 2
    return {"process": cmd_process, "run": cmd_run}[args.cmd](root, args)


if __name__ == "__main__":
    raise SystemExit(main())
