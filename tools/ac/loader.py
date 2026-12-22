"""The loader: the facts of existing domain ontologies, entered into a run
through the runner's own data entry (tools/ac/runner.py, Run.enter).

A run keeps a domain of its own, filled by data entry. When the facts exist
already, in domain ontologies of the organization, the loader enters them,
as a person entering the data would: the runner and the process queries
stay independent of those ontologies, and the run's log replays without
them.

A load spec (JSON, by default process/load.json under the root) lists reads,
in order. Each read names

* `from`: the ontology it reads, a folder of Turtle files under the root,
  or one file;
* `query`: a SELECT, beside the spec, whose columns are the fields of the
  entry by name (`software_label`, `software`, ...); a column named like the
  kind gives the identifier, as the CLI and a replay may;
* `enter`: the kind of data entry its rows become, if any; a column
  `source`, the IRI of the fact a row comes from, is kept with the entry
  (dom:source), so that a run's case can be joined with the ontology again;
* `per` and `bind`: run once per row of an earlier read, with its columns
  bound (`{"variable": "column"}`). Two ontologies meet this way, never in a
  query: the loader carries a value from one read to the next.

Rows that give the same identifier for an entry whose spec lists a field
(`"list": true`, the requirements of a control) are one entry, with the
values of that field one per line. Each entry is logged like any other.
"""

from __future__ import annotations

import glob
import json
import os

from ac import runner

IRI_PREFIXES = ('http://', 'https://', 'urn:')


def _graph(root, source, cache):
    if source not in cache:
        import rdflib
        path = os.path.join(root, source)
        files = sorted(glob.glob(os.path.join(path, '**', '*.ttl'), recursive=True)) \
            if os.path.isdir(path) else [path]
        if not files or not all(os.path.isfile(f) for f in files):
            raise runner.RunError('the load reads %s, which holds no Turtle file' % source)
        graph = rdflib.Graph()
        for f in files:
            graph.parse(f)
        cache[source] = graph
    return cache[source]


def _term(value):
    import rdflib
    text = str(value)
    return rdflib.URIRef(text) if text.startswith(IRI_PREFIXES) else rdflib.Literal(text)


def _select(graph, text, bindings=None):
    res = graph.query(text, initBindings=bindings or {})
    return [{str(v): str(r[i]) for i, v in enumerate(res.vars) if r[i] is not None} for r in res]


def default_spec(root):
    return os.path.join(root, 'process', 'load.json')


def plan(run, spec_path=None):
    """The entries the spec makes, in order, as (kind, values), without
    entering any. Each read's rows are kept by its name for later reads."""
    spec_path = spec_path or default_spec(run.root)
    try:
        with open(spec_path, encoding='utf-8') as fh:
            spec = json.load(fh)
    except (OSError, ValueError) as exc:
        raise runner.RunError('no load spec at %s (%s)' % (spec_path, exc))
    base = os.path.dirname(spec_path)
    graphs, results, entries = {}, {}, []
    for read in spec.get('reads') or []:
        graph = _graph(run.root, read['from'], graphs)
        with open(os.path.join(base, read['query']), encoding='utf-8') as fh:
            text = fh.read()
        if read.get('per'):
            rows = []
            for earlier in results.get(read['per'], []):
                bound = {var: _term(earlier[col]) for var, col in (read.get('bind') or {}).items() if col in earlier}
                rows += _select(graph, text, bound)
        else:
            rows = _select(graph, text)
        results[read.get('name') or read['query']] = rows
        if read.get('enter'):
            entries += _entries(run, read['enter'], rows)
    return entries


def _entries(run, what, rows):
    """The rows as entries of one kind: only the entry's own fields, each
    entry once, rows of one identifier joined on a listed field."""
    entry = run.entry(what)
    kind = entry.get('kind') or what
    fields = {f['name']: f for f in entry.get('fields') or []}
    # `source`: the IRI of the fact the entry comes from (dom:source).
    allowed = {kind, entry.get('label'), 'link', 'source'} | set(fields)
    listed = [n for n, f in fields.items() if f.get('list')]
    out, at = [], {}
    for row in rows:
        values = {k: v for k, v in row.items() if k in allowed and v not in (None, '')}
        key = values.get(kind) or values.get(entry.get('label'))
        if listed and key in at:
            known = out[at[key]][1]
            for name in listed:
                items = known.get(name, '').split('\n') if known.get(name) else []
                if values.get(name) and values[name] not in items:
                    items.append(values[name])
                known[name] = '\n'.join(items)
            continue
        if (what, values) in out:
            continue
        if listed:
            at[key] = len(out)
        out.append((what, values))
    return out


def load(run, spec_path=None):
    """Enter what the spec reads, entry by entry. Returns the entries. The
    run is written once, after the last entry, not after each one. If an
    entry fails, the run's files keep the run as it was before the load."""
    entries = plan(run, spec_path)
    with run.saving_at_snapshots():
        for what, values in entries:
            run.enter(what, values)
    return entries
