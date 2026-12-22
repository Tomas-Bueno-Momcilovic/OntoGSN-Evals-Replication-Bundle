"""What the queries of a run cost, from its log (tools/ac/runner.py).

Each action of a run logs the time of its queries per file (`queries`: kind,
runs, rows, added, removed, ms), the time of the OntoGSN rules after a box
(`rules`) and the time of the whole action (`ms`). In a play that is
measured, a write of a box and a rule have no `added` and no `removed`. A snapshot logs the time
of its writes (`ms`). An action that is saved on its own, from the page or
the command line, logs the time of that write (`write_ms`). report() sums
them:

* per kind of query: box update, arrow read, instantiation, fan-out read,
  domain read, key read, data entry, and the rules under the run's engine;
* per box, per arrow, per query file and per rule;
* per phase, the actions between two snapshots;
* in total, with the runner's own work (matching items, opening tasks, the
  forms) as the difference between the actions and their queries.

Each group gives the count, the total, the median and the maximum, in
milliseconds. A median and a maximum are per action: a file that runs three
times in one action counts as one sample of their sum.

What the log does not hold: the evidence mechanisms, which run in
the builder of the OntoGSN Workbench (`connect --fetch`), outside the run
(`--times` prints their times).
"""

from __future__ import annotations

import statistics

#: The kinds of query, in the order a report lists them. `runner` is a read
#: of the runner's own: the template argument and the lanes, once per run.
#: `stated` tells the runner what a write of a box states, under swrl.
KINDS = ('box', 'arrow', 'instantiation', 'fanout', 'domain', 'entry', 'stated', 'runner')
#: The triples that a query or a rule added and removed. A play that is
#: measured does not count them for a write of a box or for a rule
#: (`Run.counts` of tools/ac/runner.py): then a report holds None for them.
COUNTS = ('added', 'removed')


def _stats(samples):
    samples = list(samples)
    if not samples:
        return {'count': 0, 'total': 0.0, 'median': 0.0, 'max': 0.0}
    return {'count': len(samples), 'total': round(sum(samples), 1),
            'median': round(statistics.median(samples), 1), 'max': round(max(samples), 1)}


def _sorted(rows):
    return sorted(rows, key=lambda r: -r['total'])


def report(log, flow=None, engine=None, machine=None):
    """The sums of the times in a log. `flow` (runner.Flow) names the boxes
    and arrows; `engine` and `machine` say how the times were taken."""
    files = {}
    kinds = {}
    boxes = {}
    entries = {}
    rules = {}
    phases = []
    phase = {'actions': 0, 'queries': [], 'rules': [], 'action': [], 'writes': 0.0}
    totals = {'actions': 0, 'timed': 0, 'queries': 0.0, 'rules': 0.0, 'action': 0.0, 'writes': 0.0}

    def close(name):
        if phase['actions'] or phase['writes']:
            phases.append(dict(name=name, actions=phase['actions'], queries=round(sum(phase['queries']), 1),
                               rules=round(sum(phase['rules']), 1), action=round(sum(phase['action']), 1),
                               writes=round(phase['writes'], 1)))

    for e in log:
        if e.get('do') == 'snapshot':
            phase['writes'] += e.get('ms') or 0.0
            totals['writes'] += e.get('ms') or 0.0
            close(e.get('label'))
            phase = {'actions': 0, 'queries': [], 'rules': [], 'action': [], 'writes': 0.0}
            continue
        totals['actions'] += 1
        phase['actions'] += 1
        phase['writes'] += e.get('write_ms') or 0.0
        totals['writes'] += e.get('write_ms') or 0.0
        if 'ms' not in e:
            continue
        totals['timed'] += 1
        queries = e.get('queries') or {}
        fired = e.get('rules') or {}
        q_ms = sum(s['ms'] for s in queries.values())
        r_ms = sum(s['ms'] for s in fired.values())
        totals['queries'] += q_ms
        totals['rules'] += r_ms
        totals['action'] += e['ms']
        phase['queries'].append(q_ms)
        phase['rules'].append(r_ms)
        phase['action'].append(e['ms'])
        per_kind = {}
        for name, s in queries.items():
            f = files.setdefault(name, {'kind': s.get('kind'), 'runs': 0, 'rows': 0, 'samples': []})
            for k in ('runs', 'rows'):
                f[k] += s.get(k) or 0
            # A write of a measured play has no count of its triples.
            for k in COUNTS:
                if k in s:
                    f[k] = f.get(k, 0) + s[k]
            f['samples'].append(s['ms'])
            per_kind[s.get('kind')] = per_kind.get(s.get('kind'), 0.0) + s['ms']
        if fired:
            per_kind['rules'] = r_ms
        for kind, ms in per_kind.items():
            kinds.setdefault(kind, []).append(ms)
        for rid, s in fired.items():
            r = rules.setdefault(rid, {'runs': 0, 'samples': []})
            r['runs'] += s.get('runs') or 0
            for k in COUNTS:
                if k in s:
                    r[k] = r.get(k, 0) + s[k]
            r['samples'].append(s['ms'])
        if e.get('do') == 'run':
            b = boxes.setdefault(e.get('step'), {'queries': [], 'action': []})
            b['queries'].append(q_ms + r_ms)
            b['action'].append(e['ms'])
        elif e.get('do') == 'enter':
            b = entries.setdefault(e.get('what'), {'queries': [], 'action': []})
            b['queries'].append(q_ms)
            b['action'].append(e['ms'])
    close(None)

    arrows_of = {}
    for arrows in ((flow.out if flow is not None else {}) or {}).values():
        for a in arrows:
            if a.get('query'):
                arrows_of.setdefault(a['query'], []).append(a['step'])

    def activity(step):
        return ((flow.boxes.get(step) or {}).get('activity') if flow is not None else None)

    rule_label = 'rules (%s)' % (engine or 'sparql')
    out = {
        'engine': engine, 'machine': machine,
        'totals': dict({k: round(v, 1) if isinstance(v, float) else v for k, v in totals.items()},
                       overhead=round(totals['action'] - totals['queries'] - totals['rules'], 1)),
        'kinds': [dict(_stats(kinds[k]), name=rule_label if k == 'rules' else k)
                  for k in KINDS + ('rules',) if k in kinds],
        'boxes': _sorted([dict(_stats(b['queries']), name=step, box=activity(step),
                               action=round(sum(b['action']), 1)) for step, b in boxes.items()]),
        'entries': _sorted([dict(_stats(b['queries']), name=what, action=round(sum(b['action']), 1))
                            for what, b in entries.items()]),
        'arrows': _sorted([dict(_stats(f['samples']), name=', '.join(arrows_of.get(name) or [name]), file=name,
                                runs=f['runs'], rows=f['rows'])
                           for name, f in files.items() if f['kind'] == 'arrow']),
        'files': _sorted([dict(_stats(f['samples']), name=name, kind=f['kind'], runs=f['runs'], rows=f['rows'],
                               added=f.get('added'), removed=f.get('removed')) for name, f in files.items()]),
        'rules': _sorted([dict(_stats(r['samples']), name=rid, runs=r['runs'], added=r.get('added'),
                               removed=r.get('removed')) for rid, r in rules.items()]),
        'phases': phases,
    }
    return out


def text(rep, top=15):
    """The report as plain text, for the CLI."""
    lines = []
    t = rep['totals']
    if not t['timed']:
        return 'no query times: the log of the run holds none (%d actions)' % t['actions']
    m = rep.get('machine') or {}
    if m:
        lines.append('taken on %s, Python %s, rdflib %s' % (m.get('system'), m.get('python'), m.get('rdflib')))
    lines.append('%d actions, %d timed: actions %.0f ms = queries %.0f + rules %.0f (%s) + runner %.0f; '
                 'writes of the run %.0f ms' % (t['actions'], t['timed'], t['action'], t['queries'], t['rules'],
                                                rep.get('engine') or 'sparql', t['overhead'], t['writes']))

    def table(title, rows, extra=()):
        if not rows:
            return
        lines.append('')
        lines.append(title)
        head = '  %-48s %6s %10s %9s %9s' % ('', 'count', 'total', 'median', 'max')
        lines.append(head + ''.join(' %9s' % k for k in extra))
        for r in rows[:top]:
            lines.append('  %-48s %6d %10.1f %9.1f %9.1f' % (str(r['name'])[:48], r['count'], r['total'],
                                                            r['median'], r['max'])
                         + ''.join(' %9s' % ('' if r.get(k) is None else r[k]) for k in extra))
        if len(rows) > top:
            lines.append('  ... %d more' % (len(rows) - top))

    table('per kind of query (ms per action)', rep['kinds'])
    table('per box (queries and rules, ms per run of the box)', rep['boxes'], ('action',))
    table('per data entry', rep['entries'], ('action',))
    table('per arrow read', rep['arrows'], ('runs', 'rows'))
    table('per query file', rep['files'], ('kind', 'runs', 'rows'))
    table('per rule', rep['rules'], ('runs', 'added', 'removed'))
    if rep['phases']:
        lines.append('')
        lines.append('per phase (ms)')
        lines.append('  %-48s %7s %10s %9s %10s %9s' % ('', 'actions', 'queries', 'rules', 'action', 'writes'))
        for p in rep['phases']:
            lines.append('  %-48s %7d %10.1f %9.1f %10.1f %9.1f' % (p['name'] or '(after the last snapshot)',
                                                                  p['actions'], p['queries'], p['rules'],
                                                                  p['action'], p['writes']))
    return '\n'.join(lines)
