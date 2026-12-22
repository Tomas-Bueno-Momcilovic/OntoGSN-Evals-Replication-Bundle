"""The play: one cycle of a process, acted out over a run whose domain is
entered (tools/ac/loader.py), with the values that an existing audit
recorded.

The runner leaves every decision to an actor: which values a box gets, and
which arrow a choice takes. The play is that actor, scripted. It is a data
source of the runner, as the page and the command line are, and it holds no
name of the process: no box, no arrow, no value. A play spec (JSON, by
default process/play.json under the root) holds them:

* `reads`: the reads of the recorded audit, as the loader has them (`from`,
  `query`). The play binds each read the namespace of the run. `match`
  lists the columns that tie a row to a work item: a row is for an item
  when no such column differs from the item. `new` names the column that
  identifies a row whose item the run makes later (an issue): for an item
  without that key, only a row that the run does not know yet counts.
* `words`: the words of a value that the ontology does not hold, from a
  labels file, keyed by a column of the rows.
* `order`: the boxes in the order the play takes their tasks, so that the
  run moves phase by phase: every item through one box before the next.
* `boxes`: per box, what the play answers.
    - `values`: fixed values.
    - `rows`: for each entry, the first row of a read (`read`) that is for
      the item gives the columns listed (`columns`). `at` names the column
      that must hold the box: a check has its rows, a relay has none of its
      own. `at` counts only for an item that the read does not name yet.
      `here` names a column that must hold the box for every item. `new`
      (true) takes the entry only for an item that the read does not name
      yet. `round` names the column that says from which visit of the box
      on a row counts. `required` stops the play when no row is there.
    - `each`: the box runs once per row of a read that is for the item,
      with the columns listed. `round` names the column that says in which
      visit of the box a row first exists.
    - `close`: the play closes the task after it ran.
    - `take`: the arrow of a choice at the box: a box, an arrow or a path
      of the drawing. Or a map: `by` names a value that the play gave at
      the box, and the map gives the arrow per value (`else` for the rest).
      Or a list of such entries: the play takes the first entry that gives
      an arrow. Two more maps can stand in a list. With `read`, the map
      gives its arrow `to` when a row of the read is for the item, as an
      entry of `rows` finds it: a question that the data holds for the
      item is asked. With `from`, it gives `to` when the item came to the
      box from that box: a file that the script made is not made again.
      With `offered`, it gives `to` when the choice offers that arrow, and
      `new` (true) asks for an item on the arrow that was not at its box
      before. Without `take`, the play takes the path `happy`.

After each phase the play takes a snapshot of the run (Run.snapshot), the
states of the case a demo can show. Every action goes through the runner and
is logged, so the run replays without the play. The run is written at each
snapshot, not after each action.
"""

from __future__ import annotations

import json
import os

from ac import loader
from ac import runner
from app import paths

#: The path a choice takes when the spec names none.
DEFAULT_PATH = 'happy'
#: The most tasks that a play acts on. A play that has not ended then stops
#: with an error. The biggest world, `worst` of tools/eval_databases.py,
#: takes about 13,000 to 14,000 tasks. `gen_world.py --check` fails for a
#: world that needs more.
LIMIT = 50000


class PlayError(runner.RunError):
    """The play cannot go on: a task it has no answer for, or no end."""


def default_spec(root):
    """The play spec of a root: the path that the hub's configuration names
    (hub.json, `recording.play`)."""
    try:
        return paths.at(str(paths.setting('recording', 'play')), root)
    except paths.ConfigError as exc:
        raise PlayError(str(exc))


class Play:
    def __init__(self, run, spec_path=None):
        self.run = run
        self.spec_path = spec_path or default_spec(run.root)
        try:
            with open(self.spec_path, encoding='utf-8') as fh:
                self.spec = json.load(fh)
        except (OSError, ValueError) as exc:
            raise PlayError('no play spec at %s (%s)' % (self.spec_path, exc))
        base = os.path.dirname(self.spec_path)
        self.reads = self.spec.get('reads') or {}
        self.boxes = self.spec.get('boxes') or {}
        self.order = {step: n for n, step in enumerate(self.spec.get('order') or ())}
        if not self.order:
            raise PlayError('the play spec %s names no order of the boxes' % self.spec_path)
        # A read gets the namespace of the run, in the variable that a data
        # entry of the run gets it in.
        bindings = {run.flow.domain['space']: loader._term(run.namespace)}
        graphs, self.rows = {}, {}
        for name, read in self.reads.items():
            graph = loader._graph(run.root, read['from'], graphs)
            with open(os.path.join(base, read['query']), encoding='utf-8') as fh:
                self.rows[name] = loader._select(graph, fh.read(), bindings)
        # The words of a value that the ontology does not hold: a labels file
        # of the root, keyed by a column of the rows.
        for column, how in (self.spec.get('words') or {}).items():
            with open(os.path.join(run.root, how['file']), encoding='utf-8') as fh:
                labels = json.load(fh).get('labels') or {}
            for table in self.rows.values():
                for row in table:
                    found = labels.get(row.get(how['by']))
                    if isinstance(found, dict):
                        found = found.get(how.get('field') or 'statement')
                    if found and column not in row:
                        row[column] = found
        self.phase = None
        self.phases = []

    # ------------------------------------------------------------ lookups

    def _known(self, key, value):
        """Whether the run has a work item whose key `key` is `value`."""
        return any(str(e['keys'].get(key)) == str(value) for e in self.run.state['items'].values())

    def _for(self, rule, task):
        """The rows of the read of `rule` that are for the item of the task."""
        name = rule['read']
        read = self.reads.get(name)
        if read is None:
            raise PlayError('the play spec names no read %s' % name)
        step = task['step']
        # What an arrow handed over as a value ties a row to the item too.
        item = dict(task['item'].get('with') or {}, **task['item'])
        new = read.get('new')
        named = bool(new) and item.get(new) not in (None, '')
        if rule.get('new') and named:
            return []
        visit = self._visit(task) if rule.get('round') else None
        out = []
        for row in self.rows[name]:
            if any(col in item and str(row.get(col)) != str(item[col]) for col in read.get('match') or ()):
                continue
            if rule.get('here') and row.get(rule['here']) != step:
                continue
            if visit is not None and int(row.get(rule['round']) or 1) > visit:
                continue
            if not named:
                # A row for an item that the run makes later: not yet made,
                # and standing at this box.
                if new and self._known(new, row.get(new)):
                    continue
                if rule.get('at') and row.get(rule['at']) != step:
                    continue
            out.append(row)
        return out

    def _visit(self, task):
        """How many times the box of the task came up for its item, this
        time included."""
        return 1 + sum(1 for t in self.run.state['tasks']
                       if t is not task and t['kind'] == task['kind'] and t['step'] == task['step']
                       and t['keys'] == task['keys'] and t['state'] != 'open')

    @staticmethod
    def _columns(rule, row):
        return {c: row[c] for c in rule.get('columns') or () if row.get(c)}

    # ------------------------------------------------------------ acting

    def _next(self):
        tasks = [t for t in self.run.open_tasks() if t['step'] in self.order]
        if not tasks:
            return None
        return min(tasks, key=lambda t: (self.order[t['step']], int(t['id'][1:])))

    def act(self, task):
        box = self.boxes.get(task['step']) or {}
        if task['kind'] == 'choice':
            return self._choose(task, box)
        each = box.get('each')
        if each:
            visit = self._visit(task)
            for row in self._for(each, task):
                if each.get('round') and int(row.get(each['round']) or 1) > visit:
                    continue
                self.run.do(task['id'], dict(box.get('values') or {}, **self._columns(each, row)))
        else:
            self.run.do(task['id'], self._values(task, box))
        if box.get('close'):
            self.run.close(task['id'])
        return True

    def _values(self, task, box):
        """What the play answers a box with: its fixed values, then the
        columns of the rows that are for the item."""
        values = dict(box.get('values') or {})
        for rule in box.get('rows') or ():
            rows = self._for(rule, task)
            if rows:
                values.update(self._columns(rule, rows[0]))
            elif rule.get('required'):
                raise PlayError('%s for %s: the play has no row of %s for it'
                                % (task['step'], task['keys'], rule['read']))
        return values

    def _made(self, task):
        """The action that made the choice: the entry of the log."""
        log = self.run.state['log']
        return log[task['since'] - 1] if 0 < task['since'] <= len(log) else {}

    def _came(self, task):
        """The box that the item of a choice came from, to the box of the
        choice."""
        try:
            arrow = self.run.task(self._made(task).get('task')).get('from')
        except runner.RunError:
            return None
        for box, arrows in self.run.flow.out.items():
            if any(a['step'] == arrow for a in arrows):
                return box
        return None

    def _offered(self, task, rule):
        """Whether the choice offers the arrow of the rule. With `new`, the
        arrow must carry an item that was not at its box before."""
        for option in task.get('options') or ():
            if rule['to'] not in (option['to'], option['arrow'], option.get('path')):
                continue
            if not rule.get('new'):
                return True
            for item in option['items']:
                keys = {k: item[k] for k in self.run.flow.keys if k in item}
                if not any(t['step'] == option['to'] and t['keys'] == keys for t in self.run.state['tasks']):
                    return True
        return False

    def _arrow(self, task, take):
        """The arrow that one entry of `take` gives, or None."""
        if not isinstance(take, dict):
            return take
        if 'read' in take:
            return take['to'] if self._for(take, task) else None
        if 'from' in take:
            return take['to'] if self._came(task) == take['from'] else None
        if 'offered' in take:
            return take['to'] if self._offered(task, take) else None
        # The values that the play gave at the box, in the action that made
        # the choice.
        given = str((self._made(task).get('values') or {}).get(take.get('by')) or '')
        return take.get(given) or take.get('else')

    def _choose(self, task, box):
        take = box.get('take') or DEFAULT_PATH
        found = None
        for one in take if isinstance(take, list) else [take]:
            found = self._arrow(task, one)
            if found:
                break
        take = found or DEFAULT_PATH
        try:
            self.run.choose(task['id'], take)
        except runner.RunError as exc:
            raise PlayError('%s: %s, the play wants %s' % (task['step'], exc, take))
        return True

    # ------------------------------------------------------------ the loop

    def play(self, limit=LIMIT, snapshots=True, progress=None):
        """Act until no task is open, taking a snapshot after each phase.
        Returns the phases, as (label, number of actions). A play that has
        not ended after `limit` tasks stops with PlayError.

        The run is written at each snapshot and at the end, not after every
        action. If the play fails, the run's files keep it as it stood at the
        last snapshot, and the actions after it are lost."""
        with self.run.saving_at_snapshots():
            return self._play(limit, snapshots, progress)

    def _play(self, limit, snapshots, progress):
        done = 0
        while done < limit:
            task = self._next()
            if task is None:
                break
            phase = task['step'] if task['kind'] == 'box' else self.phase
            if snapshots and self.phase and phase != self.phase:
                self._snapshot()
            self.phase = phase
            self.act(task)
            done += 1
            if progress:
                progress(done, task)
        else:
            raise PlayError('the play did not end after %d tasks' % limit)
        if snapshots and self.phase:
            self._snapshot()
        left = self.run.open_tasks()
        if left:
            raise PlayError('the play ended with open tasks: %s' % [(t['step'], t['keys']) for t in left])
        return self.phases

    def _snapshot(self):
        n = len(self.phases) + 1
        label = '%02d-%s' % (n, self.phase)
        self.run.snapshot(label)
        self.phases.append(label)
