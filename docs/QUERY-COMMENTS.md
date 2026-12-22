# Comments of the SPARQL queries

The SPARQL files of this repository (`*.rq`) hold no comments, apart from
the two kinds of line in the table below. This file holds the notes on the
queries of the hub that a person writes by hand, one section per file,
grouped by folder. A note says what its query does and why. "Bound" names
the variables that the caller binds. A generator writes the queries of the
audit process (`tools/gen_process_queries.py`), and `process/README.md`
explains them.

The files under `vendor/ontogsn/` are copies of OntoGSN_fortiss, whose
queries hold no comments. OntoGSN_fortiss keeps no file of query comments:
its design records give the reasons of each query, and the catalogue of
each query folder explains it. A copy under `process/ontogsn/` gets a
section here that says what the copy adds to its vendored file. That
folder holds no copy.

The queries of OntoGSN keep two comment lines at the top:

| Line | What reads it | Why |
| --- | --- | --- |
| `# name:` | `tools/ac/rules.py` | In a rule: the name that matches a SPARQL rule to its SWRL twin in the vendored ontology. The process spec selects a rule by its ID, which is its file name (`rules.select`, for example `RL-AUG-revise_issue_challenges_goal`). |
| `# expect:` | `query_check.py` of OntoGSN_fortiss | In a read: whether its result over the example case of OntoGSN has rows. |

The file name of each query is its ID, in the form `<KIND>-<SCOPE>-<slug>.rq`
(`vendor/ontogsn/ontology/queries/README.md`). The hub adds the scopes `RSC`,
for the RSC audit, and `CM`, for the change impact analysis. The heading of a
section gives the path of its file.

When you add or change a query, write its explanation here, not in the query.
`python tools/selftest_process.py` fails when a query holds any other comment
line. A refresh of `vendor/ontogsn/` brings no comments, because the
upstream queries hold none.

## `world/process/load/`

### `world/process/load/RQ-RSC-load_audit.rq`

```text
# The audit of a run: the RSC audit of N Financials, by the identifier the
# example's ids use. The data entry fixes its words.
```

### `world/process/load/RQ-RSC-load_controls.rq`

```text
# The controls of the RSC audit, by their id (CHG-01 makes CHG01), each with
# the regulation items it answers, one row per item.
```

### `world/process/load/RQ-RSC-load_files.rq`

```text
# The evidence files: by the key that the ids of a world use (the first eight hex
# digits after File_), their file name, and their path.
```

### `world/process/load/RQ-RSC-load_mechanisms.rq`

```text
# The manual check mechanisms of the organization (assurance/argument/
# manual-mechanisms.ttl): a person runs them.
```

### `world/process/load/RQ-RSC-load_people.rq`

```text
# The people of the audit, each in the lane of the process drawing their role
# names. A developer develops the software whose evidence files they made.
```

### `world/process/load/RQ-RSC-load_procedures.rq`

```text
# A control as one software product applies it, with the person responsible
# for its procedure.
```

### `world/process/load/RQ-RSC-load_required.rq`

```text
# The regulation items behind the controls: an item requires the internal
# policy a control answers. Only their IRIs: the regulation is an ontology
# of its own, which the next read asks for the words.
```

### `world/process/load/RQ-RSC-load_requirements.rq`

```text
# One regulation item (?item, bound by the loader from the read before): its
# reference number and its text (English where there is one) as the legal
# statement, and the regulation it comes from. The identifier is the item's
# local name without signs, as the nf read computes it too.
```

### `world/process/load/RQ-RSC-load_software.rq`

```text
# The software products the RSC audit covers in 2025: those a procedure with
# an audit statement of that year controls. The identifier comes from the
# label.
```

### `world/process/load/RQ-RSC-load_stores.rq`

```text
# Where evidence files are kept: the folders and repositories of the files
# that ground a procedure.
```

### `world/process/load/RQ-RSC-load_tests.rq`

```text
# The two tests a piece of evidence can be for, with the keys that the ids
# of a world use.
```


## `world/process/play/`

### `world/process/play/RQ-RSC-play_checks.rq`

```text
# The manual check of each file (assurance/argument/manual-mechanisms.ttl),
# and the check box that uses it: a system's owner checks the recertification
# sign-offs, the compliance officers review everything else.
```

### `world/process/play/RQ-RSC-play_evidence.rq`

```text
# The evidence items of each control claim of the RSC audit: one per file
# that grounds a procedure, with the test the procedure is for, the file and
# where it is kept. An item whose file was made after an issue against its
# claim exists only after that issue was answered (late).
```

### `world/process/play/RQ-RSC-play_issues.rq`

```text
# The issues of the RSC audit: who raised them (their lane names the check
# box), what they are about (the claim, the evidence item, or the support
# between them), the evidence item they were found on, and their response.
```


## `process/impact/`

### `process/impact/RQ-CM-elements_above.rq`

```text
# Every element that rests on an element, up to the top goals.
# Bound: ?e the element.
```

### `process/impact/RQ-CM-artefact_data_reference_attached_to.rq`

```text
# The elements whose instantiation data reference points at an artefact.
# Bound: ?a the artefact.
```

### `process/impact/RQ-CM-artefact_mechanisms.rq`

```text
# The mechanisms hung on an artefact, one property at a time.
# Bound: ?a the artefact, ?prop one of gsnaug:retrievableWith, retrievedWith,
#        checkableWith, checkedWith, generableWith, generatedWith.
```

### `process/impact/RQ-CM-artefact_referred_by.rq`

```text
# The argument elements that refer to an artefact.
# Bound: ?a the artefact.
```

### `process/impact/RQ-CM-artefacts_below.rq`

```text
# The artefacts under an element: what the element or anything under it refers to,
# directly or through an instantiation data reference.
# Bound: ?e the element.
```

### `process/impact/RQ-CM-elements_below.rq`

```text
# The argument under an element.
# Bound: ?e the element.
```

### `process/impact/RQ-CM-candidate_artefacts.rq`

```text
# Every artefact the analysis can be asked about, with its identifier and label.
# Bound: nothing.
```


## `process/impact/cia/`

The queries of the change impact analysis (`tools/eval_cia.py`). The files hold no comment, apart
from the `# name:` line of a rule. That line names the SWRL twin of the rule in `impact-rules.ttl`. The
rules `RL-CM-*.rq` are written by `tools/gen_impact_rules.py`, and its table `RULES` explains each.

### `process/impact/cia/WQ-CM-close_cycle.rq`

```text
# The end of an audit cycle. An issue of the audit puts its target in doubt, and no rule takes
# the doubt back when the issue gets its outcome. A resolution leaves gsn:valid false on the
# claim of its control in the same way. So the write removes each gsn:inDoubt and each
# gsn:valid false, but only when no issue is without an outcome. The rules derive again what
# still holds: a true goal that challenges an element, and an element that is not valid.
# A control that failed has an issue with the outcome "declined" or "infeasible". A rule of the
# Augmentation defeats its claim while a resolve issue is raised against it. So the write moves
# gsnaug:raisedAgainst of such an issue to dom:settledAgainst, removes the challenge of the
# issue, and takes gsn:defeated true and gsn:true false from the claim. The failure stays on
# record, and the next cycle audits the control again.
# The process archives a claim when its resolution starts. An issue that the developer then
# finds infeasible is raised against the archive copy, and it still challenges the current
# claim. So the write finds the claim by either property, and it settles only a claim that has
# no later revision.
# Bound: nothing.
```

### `process/impact/cia/RQ-CM-cycle_end.rq`

```text
# What is open at the end of an audit cycle, after the rules ran over the closed graph: an issue
# without an outcome, a claim of a control that is not true, or is in doubt, not valid or
# defeated, an operation that is suspended, a licence under review, and a process at risk. The
# claim of a control that failed is not open: the close settled it (dom:settledAgainst). An
# input of the evaluation is clean when the read gives no row.
# Bound: nothing.
```

### `process/impact/cia/RQ-CM-next_cycle.rq`

```text
# What the next audit cycle has to address: each element of the argument with a flag that asks
# for work (uninstantiated, in doubt, not valid, defeated, not true), each solution of
# counterevidence that challenges a claim and the pull request behind it, each control
# or policy with a newer revision than an artefact read, each excerpt with another text than a
# part read, each evidence file of a procedure that no artefact was derived from, each operation
# that is suspended, each licence under review, and each process at risk. It also lists the claim
# of each control that failed, with the reason "audit the failed control again"
# (dom:settledAgainst), each term with a definition from after the audited period, and each
# mechanism that reads such a term. A cell of the evaluation reads it before the change and after the
# analysis.
# Bound: nothing.
```

### `process/impact/cia/RQ-CM-expected_items.rq`

```text
# The items that the changes of a cell must reach, by structure alone: no rule ran after the
# change. The inner SELECT has one branch per kind of reached item. Each branch finds a changed
# target by what the change wrote (a newer version, another checksum, a pull request after the
# audited period, a newer revision, a newer definition, a goal that is not valid), and follows
# the structure to an element. ?rises says whether invalidity rises from the element: then each
# element above it counts too (gsn:supportedBy*). A branch repeats the pattern of its target,
# because a BIND or a FILTER in a nested group does not see a variable of the outer group.
# ?via is "change" for the element itself and "impact" for an operation, a licence or a process
# of the product that a reached goal assures. tools/eval_cia.py keeps the rows of "impact" only
# for a scenario that runs the group impact, and only the rows of the targets of its cell.
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-attach_entries.rq`

```text
# A link from the case to the domain: an entry of the run that is an artefact of the case, such
# as a control or a software product, was derived from the item that it names as its source. A
# rule goes from a control of the organization to the data reference of a claim through it.
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-attach_evidence.rq`

```text
# A link from the case to the domain: the evidence artefact of a solution was derived from each
# item that the entry of its evidence file names as its source. The data reference of the
# solution names the record of the file, and the record and the entry have the same code. The
# data of a world can state a second source of an entry, such as the branch that a release log
# lists the pull requests of (attach, data of the spec).
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-attach_parts.rq`

```text
# An evidence artefact that was derived from a file of the organization gets one part per
# excerpt of that file. The part was derived from the excerpt, and holds the checksum of the
# text of the excerpt at the time of the audit. A rule compares it with the checksum of today.
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-attach_configuration.rq`

```text
# The goal of each software product with a repository gets a context: a policy of the Azure
# DevOps project that overrides a branch policy of that repository, as the audit read it. The
# artefact of the context was derived from the policy. One context per such policy, for all
# the products that it reaches.
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-attach_readings.rq`

```text
# What an artefact read: an artefact that was derived from a control with a version, or from a
# policy with a revision, holds that number as the audit read it. It runs after the other
# attach writes. A rule compares the number with the one of today.
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-attach_review_table.rq`

```text
# For convenience and clarity: the evidence artefact that was derived from a branch of Azure
# DevOps, and the solution that refers to it, get the name of what the evidence holds: the
# table of the pull requests and votes of the branch.
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-attach_terms.rq`

```text
# The mechanism that retrieved, generated or checked an artefact reads the class of each item of
# the domain that the artefact was derived from: a class of the organization (nf:) or of Azure
# DevOps (ado:). An audit states the terms of the mechanisms of an instantiation only. The rules
# of the group term go from a term to the solutions over these links.
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-attach_mechanisms.rq`

```text
# A rule of the analysis is the check of a mechanism. Each artefact or part that was derived
# from a control, an excerpt, a branch or a policy is checkable with the mechanism of the rules
# that read it. The mechanism names the rule files and the term of the domain that they read.
# The mechanism of the excerpts decides the validity of a solution, so a rule of the
# Augmentation reads its failing report. It runs after the other attach writes.
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-change_control.rq`

```text
# A change of the domain: the first control of the organization, by its name, gets the next
# version. The new version asks for one more piece of evidence: each procedure of the control
# for the test of effectiveness is grounded by a new file, in the folder of its other evidence.
# Bound: ?label, the end of the name of the new file, and ?time, when it was asked for.
```

### `process/impact/cia/WQ-CM-change_excerpt.rq`

```text
# A change of the domain: the first excerpt of a document of the organization, by its name, gets
# another text, and so another checksum.
# Bound: ?text, what the change adds to the text.
```

### `process/impact/cia/WQ-CM-change_pull_request.rq`

```text
# A change of the domain: a pull request is completed into the main branch of each repository,
# and its creator approved it. The creator is a person who created an earlier pull request into
# that branch.
# Bound: ?number, the number of the pull request, and ?time, when it was completed.
```

### `process/impact/cia/WQ-CM-change_project_policy.rq`

```text
# A change of the domain: each policy of a project, which holds for every repository and
# overrides its branch policies, gets a new revision with another number of approvers.
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-change_term.rq`

```text
# A change of a domain ontology: a term that a mechanism reads gets a new definition, with a time
# after the audited period. skos:definition and dcterms:modified are the record of an ontology.
# OntoGSN declares both as annotation properties, and a SWRL rule reads no annotation. So the
# write states the time with dom:revisedAt too, as a data value, and the rules read that.
# Bound: ?target, the term. ?definition, the new definition. ?time, when the term was defined again.
```

### `process/impact/cia/RQ-CM-impact_revised_term.rq`

```text
# The question of the scenario a_term. It is RQ-AUG-term_impact of the Augmentation with the
# doubt: only a term with a definition from after the audited period, only the three uses of a
# mechanism that happened (retrieved, generated, checked), and only a solution in doubt. The
# claim is optional, and it is read by structure (gsn:supportedBy): no rule of OntoGSN takes a
# doubt from a solution to its claim, because a doubt rises from a relationship only.
# Bound: nothing.
```

### `process/impact/cia/WQ-CM-change_goal.rq`

```text
# A state of the case, with no cause: the goal that assures a software product is not valid,
# for each product that the organization operates or that a process depends on.
# Bound: nothing.
```
