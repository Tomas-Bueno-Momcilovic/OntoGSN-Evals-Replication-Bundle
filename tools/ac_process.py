#!/usr/bin/env python3
"""
ac_process.py -- the software auditing process over the template.

    python tools/ac_process.py                 report: the steps of the process,
                                               their queries and their coverage

`--root PATH` redirects every path (selftest support). The same verb is
`python hub.py process`.
"""

from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from ac import process                             # noqa: E402


def report(root):
    """The spec's steps with their queries."""
    return process.view(root)


def _print_report(rec):
    if not rec:
        print('no process spec under process/')
        return
    print('%s: %s' % (rec['name'], rec.get('template', '')))
    for st in rec['steps']:
        what = st['about'] or st['question']
        queries = ', '.join(st.get('queries') or ([st['query']] if st.get('query') else [])) or 'no query'
        print(('  [%s] %s' if st['kind'] == 'activity' else '  (%s) %s') % (st['step'], queries))
        if what:
            print('        %s' % what)
        if st.get('ontogsn'):
            print('        OntoGSN: %s%s' % (st['ontogsn'], ': ' + st['missing'] if st.get('missing') else ''))


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument('--root', help='the hub tree (default: this one)')
    ap.add_argument('name', nargs='?', help='the process spec (default: the only one)')
    args = ap.parse_args()
    root = os.path.abspath(args.root or os.path.dirname(HERE))
    try:
        rec = process.view(root, args.name)
    except process.ProcessError as exc:
        print('process refused: %s' % exc, file=sys.stderr)
        return 2
    _print_report(rec)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
