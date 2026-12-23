# world: what each world shares

A world is the part of the domain ontology of an organization that one audit
cycle needs. `tools/gen_world.py` writes a world as a
root that a run can load and play. This folder holds the files that each
world takes as they are.

| Path | What it holds |
| --- | --- |
| `kg/` | The schemas of five domain ontologies: the organization (`nf/`), Azure DevOps (`ado/`), the regulations, the identity platform and the IT operations. A world holds data of these schemas |
| `process/load.json`, `process/load/` | The load spec, and the reads of the loader. The loader enters the facts of a world into an audit run |
| `process/play.json`, `process/play/` | The base of the play spec, and the reads of the play. `tools/gen_world.py` adds the paths of a world to the base |
| `registry.csv` | One row for each read of this folder, by its ID |

The generator copies `process/load.json` and the reads into the root of each
world. The change impact analysis reads the schemas of `nf/` and `ado/`
(`process/impact/cia/cia.json`, `domain`). No SPARQL file holds a comment. The
hub repository holds the notes on the reads in its file of query comments,
which the replication bundle leaves out.

The public example of the same audit, with its data, its evidence files and
its recording, is in the OntoGSN Workbench (`data/examples/rsc/` there).
