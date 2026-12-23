#!/usr/bin/env python3
"""
eval_all.py -- every call of the evaluations, one after the other, with one command.

    python tools/eval_all.py run                  run the calls, or go on in the run that did not end
    python tools/eval_all.py run --stop-graphdb   also end GraphDB Desktop by force before Quant3
    python tools/eval_all.py run --graphdb-pid F  before Quant3, end the GraphDB server of the process id in F
    python tools/eval_all.py run --no-graphdb     take the form without GraphDB of each call
    python tools/eval_all.py run --only 5,6       only the calls of steps 5 and 6
    python tools/eval_all.py run --skip hermit    all calls but those of HermiT, which stay for a later start
    python tools/eval_all.py run --only hermit    the two calls of HermiT, in the result folders of the run
    python tools/eval_all.py plan                 print the calls and their commands, and start nothing
    python tools/eval_all.py status               print where the newest run stands
    python tools/eval_all.py selftest             test the order, the stop and the resume, without a tool

`docs/EVALS.md`, section 3, holds the steps and their commands. This tool
starts the same commands in their order, so that a run of many hours needs
nobody at the machine. It measures nothing itself.

The order is that of the steps, with two differences. The calls of step 10
that use GraphDB run before step 9: steps 5, 6, 8 and 10 use GraphDB, and
step 9 runs with GraphDB Desktop closed, so GraphDB closes one time. The
two calls of HermiT run last: HermiT over the rule data, and HermiT over
the worlds. No other call reads their results, and they need no GraphDB.
Each one resumes the result folder of the other lines, so the lines of one
measurement are in one folder.

A run can take many nights. `--to`, `--only` and `--skip` leave calls for a
later start, and the same command without them goes on with what is left.
The name `hermit` stands for the two calls of HermiT. Before a call of
HermiT, the files under `tools/`, `process/`, `vendor/` and `world/` and
`hub.json` are those of the commit of step 4, apart from this tool,
`tools/eval_audit.py`, which no call of HermiT plays, and the Markdown files
under `tools/` and `process/`.

A run has a folder, `evaluation/all/<UTC time>-run/`:

    state.json   per call: the status, the times, the exit code, the result folder and the commit
    <id>.log     the output of the call with that id, with its command in the first line

What a call does when it ends:

| Exit code | Status | What comes next |
| --- | --- | --- |
| 0 | `ok` | The next call |
| Not 0, in steps 1 to 4, or the call that closes GraphDB | `bad` | The run stops. The same command starts that call again |
| 75, a pause of a play (`python tools/eval_audit.py pause`) | `started` | The run stops. The same command starts that call again, and the play goes on from its checkpoint |
| Not 0, in steps 5 to 10 | `bad` | The next call. The call stays as it is, unless `--redo` names it |
| No exit code: a break, or a restart of the machine | `started` | The same command starts that call again |

A call that reads the result folder of another call is `skipped` when that
folder is not there.

A call that starts again goes on in its result folder when its tool can do
that: `eval_audit.py run` and `eval_cia.py run` add the cells that the
folder lacks, and `eval_reasoners.py run` resumes the folder. The two short
calls `eval_databases.py run` and `eval_catalog.py run` take a new folder,
and the state names the folder that stays behind (`left`).

The tool makes two commits on the current branch, and it pushes nothing.
Step 4 commits what steps 2 and 3 wrote. After `eval_cia.py inputs`, a
second commit holds `evaluation/cia/inputs.json` alone, so that the
evaluation runs of step 9 record a working tree without a changed file.

Before the first call, the tool makes sure that the working tree is
clean, that a JDK is there and that GraphDB answers. It keeps Windows awake
while it runs, and it turns off the selection with the mouse in a console
window, because a selection holds the output and with it the run. When a
call ends, the tool ends each process that the call left behind. It does
not close an editor or a browser, and it does not hold back an update of
Windows.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (ROOT, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

#: Where the folders of the runs are. A path in it has the form of a result
#: folder, so a file in it is no changed file of an evaluation run.
RESULTS = os.path.join(ROOT, 'evaluation', 'all')
STATE = 'state.json'
#: The address of GraphDB, as `tools/ac/stores.py` and `tools/reasoners/graphdb.py` have it.
GRAPHDB = 'http://127.0.0.1:7200'
#: The program that `--stop-graphdb` ends.
GRAPHDB_PROGRAM = 'GraphDB Desktop.exe'
#: The programs that the step "set up the machine" closes. The tool warns, and does not close one.
LOAD = ('Code.exe', 'msedge.exe', 'chrome.exe', 'firefox.exe')
#: The statuses of a call that ended.
ENDED = ('ok', 'bad', 'skipped')

#: The lines and the stores of a call with GraphDB, and of its form without.
EXPECT = {True: None, False: 'swrlapi,openllet,hermit,sparql'}
VOTE = {True: None, False: 'swrlapi,openllet,hermit,sparql'}
AGREE = {True: None, False: 'swrlapi,openllet,owlready,hermit'}
SMOKE = {True: [], False: ['swrlapi', 'openllet', 'owlready', 'hermit']}
STORES = {True: None, False: 'rdflib,oxigraph'}
RULES = {True: 'sparql,openllet,swrlapi,graphdb,graphdb-load', False: 'sparql,openllet,swrlapi'}
WARM = {True: 'swrlapi,openllet,graphdb,graphdb-load,sparql', False: 'swrlapi,openllet,sparql'}
#: Names that stand for calls, for `--only`, `--skip`, `--from`, `--to` and `--redo`.
GROUPS = {'hermit': ('10d', '10e')}
#: What no file differs in between the commit of step 4 and a call of HermiT.
#: A call of HermiT plays no audit, so the audit evaluation is out too, and
#: so are the documents under tools/ and process/, which change no measurement.
#: A call of HermiT also loads neither the generator of docs/CQ-AUDIT.md, nor
#: the selftest of the process, nor the README of the vendored OntoGSN.
MEASURED = ('tools', 'process', 'vendor', 'world', 'hub.json', ':(exclude)tools/eval_all.py',
            ':(exclude)tools/eval_audit.py', ':(exclude,glob)tools/**/*.md',
            ':(exclude,glob)process/**/*.md', ':(exclude)tools/gen_cq_audit.py',
            ':(exclude)tools/selftest_process.py', ':(exclude)vendor/ontogsn/README.md')
#: The exit code of a call that paused: it goes on at the next start.
#: `PAUSED` of tools/eval_audit.py has the same number.
PAUSED = 75
WORLDS = ('n1', 'n5', 'n10', 'n20', 'worst')


def log(text=''):
    print(text, flush=True)


def utc():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def stamp():
    return time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())


def relative(path):
    return os.path.relpath(path, ROOT).replace(os.sep, '/')


class Call:
    """One call of the plan.

    `command(run)` gives the arguments after `python`, and `inner(run, say)`
    is a call of this tool itself: it returns an exit code. `folder` is the
    result folder of the call: (the folder under `evaluation/`, the word
    after the time), or a path with `{stamp}` from the root. With `keep`, a
    call that starts again goes on in its folder. `needs` names the calls
    whose result folder must hold a file: (the id, the file). `stop` ends
    the run when the call fails. `graphdb` says that the call uses GraphDB."""

    def __init__(self, id, what, time, command=None, inner=None, folder=None, keep=False, needs=(),
                 stop=False, graphdb=False):
        self.id, self.what, self.time = id, what, time
        self.command, self.inner, self.folder, self.keep = command, inner, folder, keep
        self.needs, self.stop, self.graphdb = tuple(needs), stop, graphdb

    @property
    def step(self):
        return self.id.rstrip('abcdefghijklmnopqrstuvwxyz')


class Run:
    """The folder of a run and its state. Without a folder, the run is dry:
    it names a result folder by the id of its call."""

    def __init__(self, folder=None, graphdb=True, worst=True, stop_graphdb=False, graphdb_pid=None):
        self.folder, self.graphdb, self.worst, self.stop_graphdb = folder, graphdb, worst, stop_graphdb
        #: The file with the process id of a GraphDB server that the caller started, or None.
        self.graphdb_pid = graphdb_pid
        self.state = {'calls': {}, 'starts': []}
        if folder and os.path.isfile(os.path.join(folder, STATE)):
            with open(os.path.join(folder, STATE), encoding='utf-8') as fh:
                self.state = json.load(fh)

    @property
    def stamp(self):
        return os.path.basename(self.folder)[:-len('-run')] if self.folder else '<time>'

    def save(self):
        os.makedirs(self.folder, exist_ok=True)
        path = os.path.join(self.folder, STATE)
        with open(path + '.new', 'w', encoding='utf-8', newline='\n') as fh:
            json.dump(self.state, fh, indent=1, ensure_ascii=False)
            fh.write('\n')
        os.replace(path + '.new', path)

    def entry(self, id):
        return self.state['calls'].get(id, {})

    def out(self, id):
        """The result folder of a call, from the root."""
        if self.folder is None:
            return '<folder of %s>' % id
        return self.entry(id).get('folder') or '<folder of %s>' % id

    def has(self, world, manifest):
        """Whether a manifest of inputs names a world. A dry run says yes."""
        if self.folder is None:
            return True
        try:
            with open(os.path.join(ROOT, manifest), encoding='utf-8') as fh:
                return ('"%s"' % world) in fh.read()
        except OSError:
            return False

    def open_calls(self, calls):
        """The calls without an end. While one is there, the run goes on."""
        return [c for c in calls if self.entry(c.id).get('status') not in ENDED]

    def due(self, calls, redo=()):
        """The calls that a start runs: each call that did not pass, apart
        from a failed call of steps 5 to 10 that `redo` does not name."""
        def passed(call):
            status = self.entry(call.id).get('status')
            return status == 'ok' or (status == 'bad' and not call.stop)
        return [c for c in calls if c.id in redo or not passed(c)]


#: The two manifests that say whether the play of `worst` gave an input.
REASONER_INPUTS = 'tools/reasoners/.cache/inputs/inputs.json'
CIA_INPUTS = 'evaluation/cia/inputs.json'


def _with(arguments, flag, value):
    return arguments + ([flag, value] if value else [])


def _rules(run):
    folder = run.out('8a')
    if os.path.isfile(os.path.join(ROOT, folder, 'environment.json')):
        return ['tools/eval_reasoners.py', 'run', '--resume', folder, '--lines', RULES[run.graphdb]]
    return ['tools/eval_reasoners.py', 'run', '--mode', 'rules', '--profiles', 'rules',
            '--lines', RULES[run.graphdb], '--out', folder]


def _warm(run):
    folder = run.out('10c')
    if os.path.isfile(os.path.join(ROOT, folder, 'environment.json')):
        return ['tools/eval_reasoners.py', 'run', '--resume', folder, '--lines', WARM[run.graphdb]]
    worlds = [w for w in WORLDS if w != 'worst' or run.has('world-worst', REASONER_INPUTS)]
    return ['tools/eval_reasoners.py', 'run', '--mode', 'warm', '--lines', WARM[run.graphdb],
            '--profiles', 'rules', '--rule-sets', 'A,B', '--inputs', ','.join('world-' + w for w in worlds),
            '--out', folder]


def _probe(world):
    def command(run):
        if world == 'worst' and not run.has('worst', CIA_INPUTS):
            return None
        return ['tools/eval_cia.py', 'run', '--worlds', world, '--scenarios', 'mixed', '--settings', 'all',
                '--repeat', '1', '--out', run.out('9f' if world == 'n20' else '9g')]
    return command


def _git(*command):
    return subprocess.run(('git', '-C', ROOT) + command, capture_output=True, encoding='utf-8', errors='replace')


def _commit(message, paths, key=None):
    """A call that commits what the calls before it wrote under `paths`. It
    fails when a changed file stays. With `key`, the state of the run keeps
    the commit under that name."""
    def inner(run, say):
        from reasoners import records
        added = _git('add', '-A', '--', *paths)
        if added.returncode:
            say(added.stderr.strip())
            return 1
        if _git('diff', '--cached', '--quiet').returncode == 0:
            say('no file changed, so no commit')
        else:
            done = _git('commit', '-m', message)
            say((done.stdout + done.stderr).strip())
            if done.returncode:
                return 1
        state = records.git_state(ROOT)
        say('the commit is %s, with %s changed files' % (state['commit'][:7], state['changed_files']))
        if key and state['changed_files'] == 0:
            run.state[key] = state['commit']
        return 0 if state['changed_files'] == 0 else 1
    return inner


def answers():
    """Whether GraphDB answers."""
    try:
        with urllib.request.urlopen(GRAPHDB + '/rest/info/version', timeout=5) as reply:
            return reply.status == 200
    except (OSError, urllib.error.URLError, ValueError):
        return False


def _gone(say):
    """Wait until GraphDB does not answer any more. Returns an exit code."""
    for _second in range(60):
        if not answers():
            say('GraphDB does not answer any more')
            return 0
        time.sleep(1)
    say('GraphDB still answers after 60 seconds')
    return 1


def _java_program(pid):
    """Whether the process with this id is a Java program."""
    try:
        if os.name == 'nt':
            out = subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid, '/FO', 'CSV', '/NH'], capture_output=True,
                                 encoding='utf-8', errors='replace', timeout=60).stdout
            name = out.strip().split('","')[0].strip('"')
        else:
            out = subprocess.run(['ps', '-p', str(pid), '-o', 'comm='], capture_output=True, encoding='utf-8',
                                 errors='replace', timeout=60).stdout
            name = os.path.basename(out.strip())
    except (OSError, subprocess.SubprocessError):
        return False
    return name.lower().startswith('java')


def end_server(path, say):
    """End the GraphDB server whose process id the file `path` holds: the
    server that `replicate.py` of the replication bundle started. Windows
    ends it by force, and GraphDB then does not close its repositories
    itself. Returns an exit code."""
    try:
        with open(path, encoding='utf-8') as fh:
            pid = int(fh.read().strip())
    except (OSError, ValueError):
        say('%s holds no process id' % path)
        return 1
    if not _java_program(pid):
        # The server ended before, and another program can have its id now.
        say('the process %d of %s is no Java program, so this call ends nothing' % (pid, path))
        os.remove(path)
        return 0 if not answers() else 1
    if os.name == 'nt':
        done = subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], capture_output=True, encoding='utf-8',
                              errors='replace')
        say((done.stdout + done.stderr).strip())
    else:
        os.kill(pid, signal.SIGTERM)
        say('the process %d got the signal to end' % pid)
    code = _gone(say)
    if code == 0:
        os.remove(path)
    return code


def _close_graphdb(run, say):
    """GraphDB is closed before Quant3. With `--graphdb-pid`, the call ends
    the server of that file. With `--stop-graphdb`, the call ends GraphDB
    Desktop by force: the program does not close on a request."""
    if not answers():
        say('GraphDB does not answer at %s' % GRAPHDB)
        return 0
    if run.graphdb_pid and os.path.isfile(run.graphdb_pid):
        return end_server(run.graphdb_pid, say)
    if not run.stop_graphdb:
        say('GraphDB answers at %s, and step 9 runs with GraphDB Desktop closed. Close it, and give the same '
            'command again. With --stop-graphdb, this call ends the program by force.' % GRAPHDB)
        return 1
    done = subprocess.run(['taskkill', '/F', '/T', '/IM', GRAPHDB_PROGRAM], capture_output=True, encoding='utf-8',
                          errors='replace')
    say((done.stdout + done.stderr).strip())
    return _gone(say)


def plan():
    """The calls in the order in which they run."""
    tool = 'tools/eval_'
    return [
        Call('1a', 'Step 1: the self-test of the process', 'seconds', stop=True,
             command=lambda run: ['tools/selftest_process.py']),
        Call('1b', 'Step 1: the self-test of the runner', 'minutes', stop=True,
             command=lambda run: ['tools/selftest_runner.py']),
        Call('2a', 'Step 2: the worlds', '5 min', stop=True,
             command=lambda run: [tool + 'databases.py', 'worlds']),
        Call('2b', 'Step 2: the inputs of the reasoners', '15 to 30 min', stop=True,
             command=lambda run: [tool + 'reasoners.py', 'inputs']),
        Call('2c', 'Step 2: the inputs of the reasoners, checked', 'seconds', stop=True,
             command=lambda run: [tool + 'reasoners.py', 'inputs', '--check']),
        Call('3a', 'Step 3: Qual1, the proof of the catalog', '5 min', stop=True,
             command=lambda run: [tool + 'catalog.py', 'proof']),
        Call('3b', 'Step 3: Qual1, the document is current', 'seconds', stop=True,
             command=lambda run: [tool + 'catalog.py', 'proof', '--check']),
        Call('3c', 'Step 3: Qual2, the proof of an audit cycle', '4 min', stop=True,
             command=lambda run: ['tools/gen_cq_audit.py', '--proof']),
        Call('3d', 'Step 3: Qual2, the document is current', 'seconds', stop=True,
             command=lambda run: ['tools/gen_cq_audit.py', '--check']),
        Call('3e', 'Step 3: Qual3, the proof of a change impact analysis', '7 min', stop=True,
             command=lambda run: ['tools/gen_cq_cia.py', '--proof']),
        Call('3f', 'Step 3: Qual3, the document is current', 'seconds', stop=True,
             command=lambda run: ['tools/gen_cq_cia.py', '--check']),
        Call('4', 'Step 4: the commit of the evaluation runs', 'seconds', stop=True,
             inner=_commit('Record the proofs and the manifests before the evaluation runs',
                           ['.', ':(exclude)evaluation/all'], key='commit')),
        Call('5a', 'Step 5: the brief test of the reasoners', '1 min', graphdb=True,
             command=lambda run: ['tools/reasoners/smoke.py'] + SMOKE[run.graphdb] + ['--ontogsn', '--verbose']),
        Call('5b', 'Step 5: each rule alone, one pass', '18 min', graphdb=True,
             command=lambda run: _with([tool + 'reasoners.py', 'expect'], '--lines', EXPECT[run.graphdb])),
        Call('5c', 'Step 5: the vote', '2 min', graphdb=True,
             command=lambda run: _with([tool + 'reasoners.py', 'agree', '--vote', '--only-together'],
                                       '--lines', VOTE[run.graphdb])),
        Call('5d', 'Step 5: the agreement', '4 min', graphdb=True,
             command=lambda run: _with([tool + 'reasoners.py', 'agree'], '--engines', AGREE[run.graphdb])),
        Call('6a', 'Step 6: the same graph in each store', '15 min', graphdb=True,
             command=lambda run: _with([tool + 'databases.py', 'check'], '--stores', STORES[run.graphdb])),
        Call('6b', 'Step 6: the plays on each store', '70 to 85 min', graphdb=True, folder=('databases', 'run'),
             command=lambda run: _with([tool + 'databases.py', 'run', '--out', run.out('6b')],
                                       '--stores', STORES[run.graphdb])),
        Call('6c', 'Step 6: the plays of n20 on Oxigraph', '6 min', folder=('databases', 'run'),
             command=lambda run: [tool + 'databases.py', 'run', '--stores', 'oxigraph', '--worlds', 'n20',
                                  '--out', run.out('6c')]),
        Call('7a', 'Step 7: Quant2, the plays of n1 to n20', '1.5 to 2 h', folder=('audit', 'run'), keep=True,
             command=lambda run: [tool + 'audit.py', 'run', '--out', run.out('7a')]),
        Call('7b', 'Step 7: Quant2, the report', 'seconds', needs=[('7a', 'cells.jsonl')],
             command=lambda run: [tool + 'audit.py', 'report', run.out('7a')]),
        Call('7c', 'Step 7: Quant2, the plot', 'seconds', needs=[('7a', 'cells.jsonl')],
             command=lambda run: ['tools/plot_audit.py', run.out('7a')]),
        Call('7d', 'Step 7: Quant2, the play of worst', '22.5 h', folder=('audit', 'run'), keep=True,
             command=lambda run: [tool + 'audit.py', 'run', '--worlds', 'worst', '--repeat', '1',
                                  '--limit', '2400', '--out', run.out('7d')] if run.worst else None),
        Call('8a', 'Step 8: Quant1, each rule alone and all rules in one pass', '5 h', graphdb=True,
             folder=('reasoners', 'run'), keep=True, command=_rules),
        Call('8b', 'Step 8: Quant1, the reads and the writes of the catalog', 'minutes',
             folder=('reasoners', 'catalog'),
             command=lambda run: [tool + 'catalog.py', 'run', '--out', run.out('8b')]),
        Call('10a', 'Step 10: Quant1, the worlds as inputs', 'minutes',
             command=lambda run: [tool + 'reasoners.py', 'inputs', '--only-worlds']),
        Call('10b', 'Step 10: Quant1, the inputs, checked', 'seconds',
             command=lambda run: [tool + 'reasoners.py', 'inputs', '--check']),
        Call('10c', 'Step 10: Quant1, the rules of the audit over the worlds, without HermiT', 'not known',
             graphdb=True, folder=('reasoners', 'run'), keep=True, command=_warm),
        Call('9a', 'Step 9: GraphDB is closed', 'seconds', stop=True, inner=_close_graphdb),
        Call('9b', 'Step 9: Quant3, the inputs', 'minutes',
             command=lambda run: [tool + 'cia.py', 'inputs']),
        Call('9c', 'Step 9: the commit of the manifest of the inputs', 'seconds',
             inner=_commit('Record the manifest of the inputs of Quant3', [CIA_INPUTS])),
        Call('9d', 'Step 9: Quant3, every scenario once over n1', 'minutes',
             command=lambda run: [tool + 'cia.py', 'check']),
        Call('9e', 'Step 9: Quant3, every scenario over n5 with 1 and 5 changes', 'minutes',
             command=lambda run: [tool + 'cia.py', 'check', '--world', 'n5', '--changes', '1,5']),
        Call('9f', 'Step 9: Quant3, the trial of the mixed cell over n20', 'up to 3 h',
             folder='../cia-probe-{stamp}-n20', keep=True, command=_probe('n20')),
        Call('9g', 'Step 9: Quant3, the trial of the mixed cell over worst', 'not known',
             folder='../cia-probe-{stamp}-worst', keep=True, command=_probe('worst')),
        Call('9h', 'Step 9: Quant3, the three series', 'hours', folder=('cia', 'run'), keep=True,
             command=lambda run: [tool + 'cia.py', 'run', '--out', run.out('9h')]),
        Call('9i', 'Step 9: Quant3, the diagnostic pass', 'hours', folder=('cia', 'run'), keep=True,
             command=lambda run: [tool + 'cia.py', 'run', '--versions', 'sparql', '--repeat', '1', '--counts',
                                  '--out', run.out('9i')]),
        Call('10d', 'Step 10: Quant1, HermiT over the rule data', '5 h', needs=[('8a', 'environment.json')],
             command=lambda run: [tool + 'reasoners.py', 'run', '--resume', run.out('8a'), '--lines', 'hermit']),
        Call('10e', 'Step 10: Quant1, HermiT over the worlds', 'not known', needs=[('10c', 'environment.json')],
             command=lambda run: [tool + 'reasoners.py', 'run', '--resume', run.out('10c'), '--lines', 'hermit']),
    ]


def select(calls, only=None, first=None, last=None, skip=None):
    """The calls that `--only`, `--from`, `--to` and `--skip` leave. A name
    is the id of a call, the number of a step or a name of `GROUPS`."""
    def ids(name):
        return [c.id for c in calls if name in (c.id, c.step) or c.id in GROUPS.get(name, ())]

    names = [n for n in (only or []) + (skip or []) + [first, last] if n]
    unknown = [n for n in names if not ids(n)]
    if unknown:
        sys.exit('not a call, not a step and not one of %s: %s' % (', '.join(GROUPS), ', '.join(unknown)))
    order = [c.id for c in calls]
    low = min(order.index(i) for i in ids(first)) if first else 0
    high = max(order.index(i) for i in ids(last)) if last else len(calls) - 1
    wanted = {i for n in only or [] for i in ids(n)}
    left_out = {i for n in skip or [] for i in ids(n)}
    return [c for i, c in enumerate(calls)
            if low <= i <= high and (not only or c.id in wanted) and c.id not in left_out]


def _folder(run, call, entry):
    """The result folder of a call that starts, from the root. A call that
    starts again keeps its folder with `keep`. Else it takes a new one, and
    the folder before it stays in `left`."""
    held = entry.get('folder')
    if held and call.keep and os.path.isdir(os.path.join(ROOT, held)):
        return held, entry.get('left', [])
    left = entry.get('left', []) + ([held] if held and os.path.isdir(os.path.join(ROOT, held)) else [])
    if isinstance(call.folder, str):
        new = call.folder.format(stamp=run.stamp)
    else:
        new = 'evaluation/%s/%s-%s' % (call.folder[0], stamp(), call.folder[1])
        while os.path.exists(os.path.join(ROOT, new)) or new in left:
            time.sleep(1)
            new = 'evaluation/%s/%s-%s' % (call.folder[0], stamp(), call.folder[1])
    return new, left


class _Job:
    """On Windows, the processes that one call starts. `end` ends each of
    them that still runs. So a reasoner that a tool left behind does not
    load the next call, and it does not hold the output of its call open."""

    def __init__(self, process):
        self.handle = None
        if os.name != 'nt':
            return
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
        kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.CreateJobObjectW(None, None)
        if handle and kernel.AssignProcessToJobObject(handle, int(process._handle)):
            self.kernel, self.handle = kernel, handle
        elif handle:
            kernel.CloseHandle(handle)

    def end(self):
        if self.handle:
            self.kernel.TerminateJobObject(self.handle, 1)
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def _spawn(arguments, say):
    """Run a tool, and pass each line of its output on. Returns its exit
    code. The tool gets no input, so a question of a tool fails and does not
    wait."""
    env = dict(os.environ, PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8')
    process = subprocess.Popen([sys.executable] + arguments, cwd=ROOT, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, encoding='utf-8',
                               errors='replace', bufsize=1)
    job = _Job(process)

    def read():
        try:
            for line in process.stdout:
                say(line.rstrip('\n'))
        except ValueError:
            pass  # the log of the call is closed

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        while True:
            try:
                return process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
    except BaseException:
        # A break reaches the tool too. It gets 30 seconds to end.
        try:
            process.wait(timeout=30)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            process.kill()
        raise
    finally:
        job.end()
        reader.join(15)


def _minutes(seconds):
    if seconds is None:
        return ''
    return '%d s' % seconds if seconds < 90 else '%d min' % round(seconds / 60) if seconds < 5400 \
        else '%.1f h' % (seconds / 3600)


def drive(run, calls, redo=(), spawn=_spawn, changed=None):
    """Run the calls in their order. Returns the call that stopped the run,
    or None. `changed` gives the commit and the changed files before a call."""
    for call in run.due(calls, redo):
        entry = dict(run.entry(call.id))
        lacking = [id for id, name in call.needs
                   if not os.path.isfile(os.path.join(ROOT, run.out(id), name))]
        if call.folder and not lacking:
            entry['folder'], left = _folder(run, call, entry)
            if left:
                entry['left'] = left
            run.state['calls'][call.id] = entry
        arguments = None if lacking or call.inner else call.command(run)
        if lacking or (arguments is None and not call.inner):
            reason = 'the result folder of %s is not there' % ', '.join(lacking) if lacking \
                else 'its input is not there, or an option leaves it out'
            run.state['calls'][call.id] = {'what': call.what, 'status': 'skipped', 'reason': reason}
            run.save()
            log('%s  %-4s skipped: %s' % (time.strftime('%H:%M:%S'), call.id, reason))
            continue
        entry.update(what=call.what, status='started', start=utc(), starts=entry.get('starts', 0) + 1,
                     command=' '.join(['python'] + arguments) if arguments else 'a call of eval_all.py')
        for key in ('end', 'seconds', 'code', 'reason'):
            entry.pop(key, None)
        if changed:
            entry['git'] = changed()
        run.state['calls'][call.id] = entry
        run.save()
        log('')
        log('%s  %-4s %s (%s)' % (time.strftime('%H:%M:%S'), call.id, call.what, call.time))
        log('          %s' % entry['command'])
        began = time.time()
        with open(os.path.join(run.folder, call.id + '.log'), 'a', encoding='utf-8', newline='\n') as fh:
            def say(text):
                log(text)
                fh.write(text + '\n')
                fh.flush()
            fh.write('# %s  %s\n' % (entry['start'], entry['command']))
            try:
                code = call.inner(run, say) if call.inner else spawn(arguments, say)
            except KeyboardInterrupt:
                fh.write('# %s  a break\n' % utc())
                raise
            fh.write('# %s  exit code %s\n' % (utc(), code))
            if code == PAUSED:
                fh.write('# %s  a pause\n' % utc())
        if code == PAUSED:
            # The call stays `started`, so the next start goes on with it.
            log('%s  %-4s paused after %s' % (time.strftime('%H:%M:%S'), call.id,
                                             _minutes(round(time.time() - began))))
            return call
        entry.update(status='ok' if code == 0 else 'bad', end=utc(), seconds=round(time.time() - began), code=code)
        run.save()
        log('%s  %-4s %s after %s%s' % (time.strftime('%H:%M:%S'), call.id, entry['status'],
                                       _minutes(entry['seconds']),
                                       ', in %s' % entry['folder'] if entry.get('folder') else ''))
        if code != 0 and call.stop:
            return call
    return None


def table(run, calls):
    """The lines of the state of a run."""
    lines = ['%-4s %-8s %-8s %s' % ('Call', 'Status', 'Time', 'What, and the result folder')]
    for call in calls:
        entry = run.entry(call.id)
        notes = [call.what] + [entry[key] for key in ('folder', 'reason') if entry.get(key)]
        if not call.stop and entry.get('git', {}).get('changed_files'):
            notes.append('%d changed files at its start' % entry['git']['changed_files'])
        lines.append('%-4s %-8s %-8s %s' % (call.id, entry.get('status', '-'), _minutes(entry.get('seconds')),
                                            ' | '.join(notes)))
    return lines


def newest():
    found = sorted(glob.glob(os.path.join(RESULTS, '*-run')))
    return found[-1] if found else None


def _programs():
    """The names of the programs that run, or an empty set when the list fails."""
    if os.name != 'nt':
        return set()
    try:
        out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, encoding='utf-8',
                             errors='replace', timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {line.split('","')[0].strip('"') for line in out.splitlines() if line}


def preflight(run, calls):
    """The conditions of step 1, for the calls that a start runs. Returns
    the faults that refuse the start. A run that goes on can have changed
    files while one of its two commits is still to come."""
    from reasoners import javabridge, records
    faults = []
    state = records.git_state(ROOT)
    ahead = run.state['starts'] and any(c.id in ('4', '9c') for c in calls)
    if state['changed_files'] is None:
        faults.append('git does not answer in %s' % ROOT)
    elif state['changed_files'] and not ahead:
        faults.append('the working tree has %d changed files: git status --porcelain prints no line before a run'
                      % state['changed_files'])
    log('the commit: %s, with %s changed files' % (state['commit'][:7], state['changed_files']))
    resumed = [c.id for c in calls if c.id in GROUPS['hermit']]
    if resumed and run.state.get('commit'):
        differ = _git('diff', '--stat', run.state['commit'], 'HEAD', '--', *MEASURED)
        if differ.returncode or differ.stdout.strip():
            faults.append('files differ between the commit of step 4 (%s) and now, so the calls %s would mix two '
                          'measurements in one result folder:\n%s'
                          % (run.state['commit'][:7], ', '.join(resumed), (differ.stdout or differ.stderr).rstrip()))
    try:
        log('the JDK: %s' % javabridge.jdk()[0])
    except Exception as exc:  # noqa: BLE001 -- the error of the module says what to install
        faults.append(str(exc))
    wanted = [c.id for c in calls if c.graphdb]
    if run.graphdb and wanted:
        if answers():
            log('GraphDB answers at %s' % GRAPHDB)
        else:
            faults.append('GraphDB does not answer at %s, and the calls %s use it. Start GraphDB Desktop, or '
                          'pass --no-graphdb' % (GRAPHDB, ', '.join(wanted)))
    if any(c.id == '9a' for c in calls) and not (run.stop_graphdb or run.graphdb_pid) and run.graphdb and wanted:
        log('NOTE: step 9 runs with GraphDB Desktop closed. Without --stop-graphdb, the run stops before step 9 '
            'while GraphDB answers.')
    open_programs = sorted(_programs() & set(LOAD))
    if open_programs:
        log('NOTE: these programs load the machine during a measurement: %s' % ', '.join(open_programs))
    return faults


#: The mode of the console before a run, while the run goes.
_CONSOLE = []


def awake(on):
    """Keep Windows from sleep while the run goes. The lid and the power
    button still work. In a console window of Windows, a selection with the
    mouse holds the output, and with it the run. So the selection is off
    while the run goes."""
    if os.name != 'nt':
        return
    import ctypes
    kernel = ctypes.windll.kernel32
    continuous, system = 0x80000000, 0x00000001
    kernel.SetThreadExecutionState(continuous | (system if on else 0))
    quick_edit, extended = 0x0040, 0x0080
    console, mode = kernel.GetStdHandle(-10), ctypes.c_uint()
    if on and kernel.GetConsoleMode(console, ctypes.byref(mode)):
        _CONSOLE.append(mode.value)
        kernel.SetConsoleMode(console, (mode.value & ~quick_edit) | extended)
    elif not on and _CONSOLE:
        kernel.SetConsoleMode(console, _CONSOLE.pop())


def start(args):
    calls = plan()
    chosen = select(calls, args.only, args.first, args.last, args.skip)
    redo = [c.id for c in select(calls, args.redo)] if args.redo else []
    folder = None if args.new else newest()
    run = None
    if folder:
        run = Run(folder, not args.no_graphdb, not args.no_worst, args.stop_graphdb, args.graphdb_pid)
    if run is None or not (run.open_calls(calls) or redo):
        if redo:
            sys.exit('--redo needs a run, and --new starts one')
        folder = os.path.join(RESULTS, stamp() + '-run')
        run = Run(folder, not args.no_graphdb, not args.no_worst, args.stop_graphdb, args.graphdb_pid)
        log('a new run: %s' % relative(folder))
    else:
        log('the run goes on: %s' % relative(folder))
    faults = preflight(run, run.due(chosen, redo))
    if faults:
        log('')
        for fault in faults:
            log('REFUSED: ' + fault)
        return 2
    from reasoners import records
    run.state['starts'].append({'utc': utc(), 'arguments': sys.argv[1:], 'git': records.git_state(ROOT)})
    run.save()
    awake(True)
    try:
        stopped = drive(run, chosen, redo, changed=lambda: records.git_state(ROOT))
    except KeyboardInterrupt:
        log('')
        log('a break. The same command goes on with the call that did not end.')
        return 130
    finally:
        awake(False)
    log('')
    log('\n'.join(table(run, chosen)))
    log('')
    if stopped and run.entry(stopped.id).get('status') == 'started':
        log('a pause in the call %s. The same command goes on with it.' % stopped.id)
        return PAUSED
    if stopped:
        log('the run stopped at the call %s. Read %s, and give the same command again.'
            % (stopped.id, relative(os.path.join(run.folder, stopped.id + '.log'))))
        return 1
    bad = [c.id for c in chosen if run.entry(c.id).get('status') == 'bad']
    left = [c.id for c in run.open_calls(calls)]
    log('the folder of the run: %s' % relative(run.folder))
    if bad:
        log('calls with a bad outcome: %s. Each has its log in the folder.' % ', '.join(bad))
    if left:
        log('calls that did not run yet: %s' % ', '.join(left))
    return 1 if bad else 0


def show_plan(args):
    run = Run(None, not args.no_graphdb, not args.no_worst)
    log('%-4s %-13s %s' % ('Call', 'Time', 'What, and the command'))
    for call in select(plan(), args.only, args.first, args.last, args.skip):
        arguments = None if call.inner else call.command(run)
        command = 'a call of eval_all.py' if call.inner else 'left out' if arguments is None \
            else ' '.join(['python'] + arguments)
        log('%-4s %-13s %s' % (call.id, call.time, call.what))
        log('%-4s %-13s %s' % ('', '', command))
    return 0


def show_status(args):
    folder = args.folder or newest()
    if not folder or not os.path.isfile(os.path.join(folder, STATE)):
        log('no run under %s' % relative(RESULTS))
        return 1
    run = Run(folder)
    log('the folder of the run: %s' % relative(folder))
    log('\n'.join(table(run, plan())))
    return 0


def selftest():
    """Drive a plan of small calls in a temporary folder. Returns the faults."""
    faults = []

    def expect(what, got, wanted):
        if got != wanted:
            faults.append('%s: %r, and not %r' % (what, got, wanted))

    def code(n):
        return lambda run: ['-c', 'import sys; print("call"); sys.exit(%d)' % n]

    def statuses(run, calls):
        return [run.entry(c.id).get('status') for c in calls]

    with tempfile.TemporaryDirectory() as temp:
        folder = os.path.join(temp, '20000101T000000Z-run')
        there = os.path.relpath(os.path.join(temp, 'result-{stamp}'), ROOT).replace(os.sep, '/')
        calls = [Call('1a', 'passes', '', command=code(0), stop=True),
                 Call('5a', 'fails, and the run goes on', '', command=code(3)),
                 Call('7a', 'writes a folder', '', folder=there, keep=True,
                      command=lambda run: ['-c', 'import os, sys; os.makedirs(sys.argv[1], exist_ok=True); '
                                                 'open(os.path.join(sys.argv[1], "cells.jsonl"), "a").close()',
                                           run.out('7a')]),
                 Call('7b', 'reads that folder', '', command=code(0), needs=[('7a', 'cells.jsonl')]),
                 Call('8a', 'reads a folder that is not there', '', command=code(0), needs=[('5a', 'x')]),
                 Call('8b', 'is left out', '', command=lambda run: None),
                 Call('9a', 'fails, and the run stops', '', inner=lambda run, say: 1, stop=True),
                 Call('9b', 'comes after the stop', '', command=code(0))]
        run = Run(folder)
        stopped = drive(run, calls)
        expect('the call that stops the run', stopped and stopped.id, '9a')
        expect('the statuses', statuses(run, calls), ['ok', 'bad', 'ok', 'ok', 'skipped', 'skipped', 'bad', None])
        expect('the exit code of a failed call', run.entry('5a').get('code'), 3)
        expect('the log of a call', os.path.isfile(os.path.join(folder, '5a.log')), True)
        kept = run.entry('7a').get('folder')

        run = Run(folder)
        expect('the state on the disk', statuses(run, calls)[:3], ['ok', 'bad', 'ok'])
        calls[6].inner = lambda run, say: 0
        stopped = drive(run, calls)
        expect('a second start ends', stopped, None)
        expect('a second start runs the call that stopped, and what follows',
               statuses(run, calls), ['ok', 'bad', 'ok', 'ok', 'skipped', 'skipped', 'ok', 'ok'])
        expect('a call that ended starts one time', [run.entry(i).get('starts') for i in ('1a', '5a', '9a')],
               [1, 1, 2])

        run.state['calls']['7a']['status'] = 'started'
        run.save()
        run = Run(folder)
        drive(run, calls, redo=['5a'])
        expect('a call without an end starts again in its folder', (run.entry('7a').get('starts'),
               run.entry('7a').get('folder')), (2, kept))
        expect('--redo starts a failed call again', run.entry('5a').get('starts'), 2)
        expect('the calls that are open', [c.id for c in run.open_calls(calls)], [])

        expect('the calls of a step', [c.id for c in select(calls, only=['7'])], ['7a', '7b'])

        # A call that pauses: the run stops, and the next start goes on with that call.
        paused = [Call('1a', 'passes', '', command=code(0), stop=True),
                  Call('7d', 'pauses', '', command=code(PAUSED)),
                  Call('8a', 'comes after the pause', '', command=code(0))]
        run = Run(os.path.join(temp, '20000102T000000Z-run'))
        stopped = drive(run, paused)
        expect('the call that pauses stops the run', stopped and stopped.id, '7d')
        expect('the statuses after a pause', statuses(run, paused), ['ok', 'started', None])
        paused[1].command = code(0)
        stopped = drive(Run(run.folder), paused)
        run = Run(run.folder)
        expect('a start after a pause goes on with the call that paused',
               (stopped, statuses(run, paused), [run.entry(c.id).get('starts') for c in paused]),
               (None, ['ok', 'ok', 'ok'], [1, 2, 1]))

        # A tool that leaves a process behind: the call ends with the tool, and the process ends too.
        left, lines = ('import subprocess, sys; p = subprocess.Popen([sys.executable, "-c", '
                       '"import time; time.sleep(120)"]); print("pid", p.pid)'), []
        began = time.time()
        expect('the exit code of a tool that leaves a process behind', _spawn(['-c', left], lines.append), 0)
        expect('a process that a tool left behind does not hold the call', time.time() - began < 60, True)
        pid = next((line.split()[1] for line in lines if line.startswith('pid ')), '')
        if os.name == 'nt':
            listed = subprocess.run(['tasklist', '/FI', 'PID eq ' + pid, '/NH'], capture_output=True,
                                    encoding='utf-8', errors='replace').stdout
            expect('a process that a tool left behind ends with the call', pid and pid not in listed.split(), True)
        expect('from a step to a call', [c.id for c in select(calls, first='7', last='8a')], ['7a', '7b', '8a'])
        expect('the calls that --skip leaves', [c.id for c in select(calls, first='7', skip=['7b', '9'])],
               ['7a', '8a', '8b'])
    real = plan()
    expect('the calls of HermiT come last', [c.id for c in real[-2:]], list(GROUPS['hermit']))
    expect('the calls of HermiT by their name', [c.id for c in select(real, only=['hermit'])],
           list(GROUPS['hermit']))
    expect('no other call after the pre-checks runs HermiT',
           [c.id for c in select(real, first='6', skip=['hermit'])
            if not c.inner and 'hermit' in ' '.join(c.command(Run(None)))], [])
    expect('each id one time', len({c.id for c in real}), len(real))
    expect('each need names a call before it', [(c.id, n) for i, c in enumerate(real) for n, _file in c.needs
                                                 if n not in [b.id for b in real[:i]]], [])
    dry = Run(None)
    expect('each call has a command or is a call of this tool',
           [c.id for c in real if not c.inner and not c.command(dry)], [])
    return faults


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.strip().split('\n')[0])
    verbs = ap.add_subparsers(dest='verb', required=True)

    def choice(p):
        p.add_argument('--only', type=lambda text: text.split(','),
                       help='only these calls, with a comma between them. A name is the id of a call (7a), the '
                            'number of a step (7), or hermit for the two calls of HermiT')
        p.add_argument('--skip', type=lambda text: text.split(','),
                       help='leave these calls out of this start. They stay for a later start')
        p.add_argument('--from', dest='first', help='from this call or step on')
        p.add_argument('--to', dest='last', help='up to this call or step')
        p.add_argument('--no-graphdb', action='store_true',
                       help='take the form without GraphDB of each call. The lines of GraphDB are then missing')
        p.add_argument('--no-worst', action='store_true', help='leave the play of worst out')

    p = verbs.add_parser('run', help='run the calls, or go on in the run that did not end')
    choice(p)
    p.add_argument('--stop-graphdb', action='store_true',
                   help='before step 9, end GraphDB Desktop by force. GraphDB then does not close its repositories')
    p.add_argument('--graphdb-pid', metavar='FILE',
                   help='before step 9, end the GraphDB server whose process id this file holds')
    p.add_argument('--redo', type=lambda text: text.split(','),
                   help='also start these calls or steps again, although they ended')
    p.add_argument('--new', action='store_true', help='start a new run, although one did not end')
    p = verbs.add_parser('plan', help='print the calls and their commands, and start nothing')
    choice(p)
    p = verbs.add_parser('status', help='print where a run stands')
    p.add_argument('folder', nargs='?', help='the folder of the run (default: the newest)')
    verbs.add_parser('selftest', help='test the order, the stop and the resume, without a tool')
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    if args.verb == 'run':
        return start(args)
    if args.verb == 'plan':
        return show_plan(args)
    if args.verb == 'status':
        return show_status(args)
    faults = selftest()
    for fault in faults:
        log('FAULT: ' + fault)
    log('the self-test of eval_all.py: %s' % ('%d faults' % len(faults) if faults else 'passed'))
    return 1 if faults else 0


if __name__ == '__main__':
    sys.exit(main())
