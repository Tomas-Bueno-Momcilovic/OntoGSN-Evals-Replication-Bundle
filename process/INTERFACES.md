# The interfaces between the domain and the argument

This file lists the interfaces between the domain and the argument, and the
terms outside OntoGSN that a query can use. A domain element
reaches the argument of a run only through an interface of the first table.
A query of `process/` uses a term outside `gsn:` and `gsnaug:` only where
the second table allows it. `tools/selftest_process.py` reads the second
table, and fails on a query that uses another term.

Each exception gets a review by the owner of the repository. A row whose
review is "pending" waits for that review. `README.md`, "The id and the
IRI of a copy", holds the model of the keys.

The pattern (`audit-pattern.ttl`) uses only `gsn:`, `rdf:`, `rdfs:`, `schema:identifier`,
`schema:description`, `xsd:` and the namespace of its own elements. `domain.ttl` uses only `dom:`,
`owl:`, `rdfs:` and `xsd:`. The runner writes no triple of the argument itself.

## The interfaces

| Interface | What it links | Queries | Decided |
| --- | --- | --- | --- |
| `gsn:InstantiationDataReference`, `gsn:attachedTo`, `gsn:refersTo` | A data reference of a key, attached to each copy made for an item, refers to the domain entry of the item (software, control, test). The case types the entry `gsn:Artefact` and gives it the code as its `schema:identifier` | Every query that makes a copy, and every arrow read | Yes |
| The same, with `gsnaug:instantiableWith` | The data reference of a variable and cycle, attached to the template element, refers to the data artefact of the cycle, which `gsnaug:linksTo` the domain class | `augmentation/WQ-RSC-register_instantiation.rq`, `augmentation/WQ-RSC-instantiate.rq` | Yes |
| `gsnaug:instantiatedFrom`, `gsnaug:ArtefactPart`, `gsnaug:partOf` | A copy that the mechanism makes, to the domain entry it came from, as a part of the data artefact | `augmentation/WQ-RSC-instantiate.rq`, `augmentation/RQ-RSC-instantiated_rows.rq`, `domain/RQ-RSC-registered_*.rq` | Yes |
| `gsnaug:readsTerm` | The mechanism, to the domain class it reads | `augmentation/WQ-RSC-register_instantiation.rq`, `augmentation/WQ-RSC-instantiate.rq`, `domain/RQ-RSC-registered_*.rq` | Yes |
| `gsnaug:assures` with `gsnaug:System` | A claim, to the domain entry of its software, which the case types `gsnaug:System` | `augmentation/WQ-RSC-define_control_system.rq` | Yes |
| `gsnaug:generatedFrom`, `gsnaug:storedIn` with `gsnaug:System` | An evidence artefact, to the domain entry of its source system or store | `augmentation/WQ-RSC-retrieve_evidence_source.rq`, `augmentation/WQ-RSC-retrieve_evidence_store.rq` | Yes |
| `gsnaug:requiredBy` with `gsnaug:Requirement` | A claim, to the domain entry of its regulation | `augmentation/WQ-RSC-control_requirement.rq`, `augmentation/WQ-RSC-define_control_requirement.rq` | Yes |
| `gsnaug:ownedBy`, `gsnaug:reviewedBy` with `prov:Agent` | An element, to the domain entry of a person, with `gsnaug:hasRole` | 26 queries of `augmentation/` | Yes |
| `gsnaug:tag` | A solution, to the label of the test of its evidence item | `augmentation/WQ-RSC-evidence_test.rq` | Yes |
| `prov:wasDerivedFrom` | The statement artefact of Interpret Law, to the domain entry of its legal requirement | `augmentation/WQ-RSC-interpret_law_instantiated.rq` | Yes |
| `prov:wasDerivedFrom` from an artefact of the case to an item of a domain ontology: from an entry of the run that is an artefact to its `nf:` source, from an evidence artefact to the source of its file (an `nf:File`, or an `ado:ADOBranch`), from a part of an evidence artefact to an `nf:Excerpt`, and from the artefact of a context to an `ado:ADOPolicy` of a project | The one interface from a domain to the case: an artefact of the case names the item of the domain that it was derived from. A control reaches the data reference of its claims, an excerpt of a policy reaches the solution, the pull requests of a branch reach the test of effectiveness, and a policy of the project reaches a context. An audit writes none of these links. The data of a world state, with `dom:source`, which store of the run is which repository and which evidence file lists the pull requests of which branch | `impact/cia/WQ-CM-attach_entries.rq`, `WQ-CM-attach_evidence.rq`, `WQ-CM-attach_parts.rq`, `WQ-CM-attach_configuration.rq`, and `impact/cia/attach/<world>.ttl` | Yes: an artefact is the only interface from a domain to the goal structure. The writes are not reviewed |
| `gsnaug:checkableWith` from an artefact or a part to a new `gsnaug:Mechanism`, and a new `sh:ValidationReport` of that mechanism | A rule of the change impact analysis is the check of a mechanism. An attach write makes one mechanism per group of rules from the domain to the case, with `gsnaug:automated`, `gsnaug:readsTerm` and, for the excerpts, `gsnaug:decides "validity"`. The rule of the excerpts writes a failing report with `prov:wasGeneratedBy`, `prov:used`, `sh:conforms false` and `gsnaug:currentReport`, and `RL-AUG-failing_part_report_invalidates_solution` reads it | `impact/cia/WQ-CM-attach_mechanisms.rq`, `RL-CM-excerpt_changed_report.rq` | Not reviewed |
| `gsnaug:readsTerm` from a mechanism that the audit used to a class of a domain ontology | The mechanism that retrieved, generated or checked an artefact reads the class of each item that the artefact was derived from: an `nf:File`, or an `ado:ADOBranch`. An attach write states it. When such a term has a definition from after the audited period, a rule puts each solution of such an artefact in doubt | `impact/cia/WQ-CM-attach_terms.rq`, `impact/cia/RL-CM-term_revised_*.rq`, `impact/cia/RQ-CM-impact_revised_term.rq` | Pending |
| `gsnaug:assures` and `dom:source`, from the goal of a software product to an `nf:SoftwareProduct` | The goal of a product names the system that it assures, and the entry of that system names the product of the organization ontology. A rule goes this way from the state of the goal to the operations of the product and to the processes that depend on it, whatever the cause of that state | `impact/cia/RL-CM-invalid_goal_suspends_operation.rq`, `RL-CM-false_goal_suspends_operation.rq`, `RL-CM-invalid_goal_risks_dependent.rq`, `RL-CM-false_goal_risks_dependent.rq` | Not reviewed |
| A new `gsn:Artefact` with `prov:wasDerivedFrom` and `gsnaug:storedIn`, and a new `gsn:Solution` with `gsn:refersTo`, `gsn:challenges` and `gsn:valid true` | A pull request of Azure DevOps that its creator approved after the audited period is counterevidence. A rule makes an artefact of the case that was derived from the pull request, in the store that is the repository. A second rule makes a valid solution that refers to the artefact and challenges the claim whose evidence was derived from the branch of the pull request: one node per artefact and claim. OntoGSN defeats the claim (`RL-GSN-challenge_defeat`). No issue of the Augmentation is made, so the defeater needs no audit cycle. Only the artefact has a link to the domain | `impact/cia/RL-CM-self_approval_counterevidence.rq`, `RL-CM-counterevidence_challenges_claim.rq` | Yes: the chain is goal, defeater, artefact, domain entity, and the defeater is used directly. The rules are not reviewed |
| `gsnaug:ownedBy` and `gsnaug:linksTo`, in the connection rules of the builder | A goal, to a person of the knowledge graph. An issue, to a review statement of the knowledge graph. No query of `process/` writes or reads these two links | `RL-RSC-ownership` writes the first link. It is a connection rule of the example in the OntoGSN Workbench (`data/examples/rsc/assurance/connections/` there). The example has no rule for the second link | Not reviewed. The builder is not part of this repository |

## The terms outside OntoGSN

"Where" names the folders or files of `process/` in which a query can use
the term. A term ending in `:` stands for its whole namespace. The outcome
is 2, 3 or D. Outcome 2 is a term that OntoGSN or the Augmentation uses.
Outcome 3 is an exception. Outcome D is the domain side, where a query
reads or writes the domain only. The review is "none needed", "reviewed"
or "pending".

| Term | Outcome | Where | Reason | Review |
| --- | --- | --- | --- | --- |
| `rdf:type`, `rdf:Statement`, `rdf:subject`, `rdf:predicate`, `rdf:object` | 2 | every query | OntoGSN reifies a relationship with them | none needed |
| `rdfs:label` | 2 | every query | OntoGSN labels with it, and a data reference names its placeholder with it | none needed |
| `schema:identifier`, `schema:description` | 2 | every query | OntoGSN gives each element its id and description with them | none needed |
| `prov:Agent`, `prov:startedAtTime`, `prov:endedAtTime`, `prov:generatedAtTime`, `prov:invalidatedAtTime`, `prov:used`, `prov:wasGeneratedBy`, `prov:wasRevisionOf`, `prov:wasDerivedFrom` | 2 | every query | The Augmentation builds on PROV and names these terms. It names `prov:wasRevisionOf` for the revision of an element too | none needed |
| `dcterms:created` | 2 | every query | The Augmentation dates an issue with it, and the delivery of an evidence file dates its artefact with it | none needed |
| `sh:ValidationReport`, `sh:conforms`, `sh:SPARQLConstructExecutable`, `sh:SPARQLSelectExecutable`, `sh:SPARQLUpdateExecutable`, `sh:select`, `sh:construct`, `sh:update` | 2 | every query | The Augmentation names the report of a check and the definition of a mechanism with them | none needed |
| `xsd:` | 2 | every query | The datatypes of a literal | none needed |
| `dom:` | D | `domain/` | The data entry and the reads of the domain. Three reads of `domain/` read the case and the domain together, through the interfaces above: `RQ-RSC-registered_controls`, `RQ-RSC-registered_software` and `RQ-RSC-references` | reviewed |
| `dom:` | D | `impact/cia/` | The attach writes and the rules of the change impact analysis read `dom:source`: the entry of a run names the item of the organization that it came from. The module `impact/cia/audit-reading.ttl` adds six properties in this namespace: `dom:auditedFrom` and `dom:auditedUntil` of an audit cycle, `dom:sourceRevision` and `dom:sourceChecksum` of an artefact, `dom:revisedAt` of a term of a domain ontology, and `dom:settledAgainst` of an issue that failed. The audited period belongs to the audit cycle, and these six properties are candidates for the Augmentation | pending |
| `ado:` | D | `impact/cia/` | The domain ontology of Azure DevOps (`world/kg/ado/ado.ttl`), with the module `impact/cia/ado-extension.ttl` for the scope of a policy (`ado:scopedToProject`, `ado:overrides`). No rule derives a term of it. The rules of the groups `defeater` and `context` read it, and two change writes enter its facts | pending |
| `nf:` | D | `impact/cia/` | The organization ontology (`world/kg/nf/nf.ttl`), with the module `impact/cia/nf-business.ttl`: the version of a control, the operation of a product, and the processes that depend on it. The rules of the groups `instantiation` and `evidence` read it, and the rules of the group `impact` write the state of an operation, a licence and a process | pending |
| `dcterms:modified`, `skos:definition` | D | `impact/cia/WQ-CM-change_term.rq` | The definition of a term of a domain ontology, and the time of its last change, as an ontology records them. The change write of a term enters both. No rule reads them, because both are annotation properties. The write states the time as a data value too (`dom:revisedAt`) | pending |
| `owl:Class` | D | `impact/cia/RQ-CM-next_cycle.rq` | The kind of a term of a domain ontology in the answer of the read | pending |
| `schema:position` | 3 | `augmentation/RQ-RSC-lanes.rq` | The order of the lanes of the drawing, on a `gsnaug:Role` (`audit-roles.ttl`). It is on no element of the argument | reviewed |
| `schema:url` | 2 | `WQ-RSC-retrieve_evidence.rq` | The path of the file of an evidence artefact. The Augmentation reuses the term for the location of an artefact | none needed |
