# process/ontogsn: improved copies of vendored OntoGSN queries, rules and shapes

This folder holds our own versions of some queries, SWRL rules and SHACL
shapes in `vendor/ontogsn/`.
Each file has the same path as its vendored file, for example
`ontology/queries/rules/` for a core rule, and replaces that file
wherever the vendored one runs:

- The builder of the OntoGSN Workbench runs the rules at every build of a case
  (`tools/builder/builder/connect.py` there).
- `tools/selftest_runner.py` runs the rules over two audit cycles.
- `process/rsc-audit.json` names the competency queries on the arrows of the
  process.
- `tools/ac/checks.py` (`ontogsn_shapes`) loads the shapes for the build and
  for `tools/selftest_runner.py`. A shape of a copy stands in the place of
  the vendored shape with its IRI.

The folder holds no copy. A vendored file without a copy here runs as it
is.

A copy holds no comments, apart from the `# name:` line of a rule and the
`# expect:` line of a read. The hub repository keeps the notes of each copy in its file of
query comments, which the replication bundle leaves out: the
`derived:` line with the vendored file and the upstream revision, the
`change:` line with what differs, and the parts marked "added here".
This table is the list of the files that the hub runs in another form
than `OntoGSN_fortiss`. `development/TODO.md` of OntoGSN_fortiss holds
what the hub asks of upstream.
When upstream has a fix and `vendor/ontogsn/` is refreshed, delete the copy
here and its section in the file of query comments.

| Local file | Vendored file it replaces | What differs | Why |
| --- | --- | --- | --- |
| none | | | |

The hub runs every rule, a copy here or a vendored one, with its own join
order for rdflib (`tools/ac/sparql_order.py`): the builder of the Workbench,
and the runner in `tools/ac/rules.py`. rdflib's own
order evaluates the typed patterns of the rules of the group
`truth_from_report` as a cross product. `docs/FINDINGS.md` explains it.

One more difference from OntoGSN is outside this repository. The builder of
the Workbench applies its own rule `RL-RSC-link_doubt` for a challenged link
(`tools/builder/builder/model.py` there, `link_doubt`), and no core rule.
The core rules for a challenged link are `RL-GSN-challenge_doubt`,
`RL-GSN-support_doubt_propagation` and `RL-GSN-context_doubt_propagation`.
A run of the audit selects only the first (`process/README.md`, "The rules
a run applies").

The selftest of the process checks each copy: a vendored file exists at
its path, and this table lists it.

A copy of SWRL rules is a file `ontology/ontogsn-main.ttl` or
`augmentation/ontogsn-augmentation.ttl` here. It holds only the rules that
differ, and each replaces the vendored rule with the same `rdfs:label`
(`swrl_sources` of `tools/ac/rules.py`). An improved SWRL rule whose label
no vendored rule has stops the runner with an error.
