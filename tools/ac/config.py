"""Paths, namespaces and the fixed tables of the case builder."""

import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from app import paths  # noqa: E402  (where every folder is: app/paths.py)

#: The argument as the user wrote it: the build's one truth input. Every
#: `*.ttl` here is read as an OntoGSN ABox file of the case.
ARGUMENT_DIR = paths.at(paths.ARGUMENT, ROOT)
#: The vendored OntoGSN-Main and OntoGSN-Augmentation, at the paths of
#: OntoGSN_fortiss. Every run reads its rules here (`rules.py`): the SPARQL
#: rules, the two registries and the two ontologies with the SWRL rules. The
#: SHACL check (`checks.py`) reads the two ontologies and the two shape files.
#: `vendor/ontogsn/README.md` records the upstream revision.
ONTOGSN = paths.at(paths.ONTOGSN, ROOT)

#: The vocabularies. `GSN` is OntoGSN. `HUB` is this hub's own small vocabulary
#:: positions, snippets, what an instantiation made: kept apart from the
#: case's namespace so the hub's bookkeeping can never be mistaken for the
#: argument. `NS` is where elements the hub mints get their IRIs: the case's
#: own namespace, read from the case file when it declares one.
GSN = 'https://w3id.org/OntoGSN/ontology#'
HUB = 'https://w3id.org/OntoGSN/hub#'
SCHEMA = 'http://schema.org/'
TERMS = 'http://purl.org/dc/terms/'
RDFS = 'http://www.w3.org/2000/01/rdf-schema#'
NS_DEFAULT = 'https://w3id.org/OntoGSN/example/fincomp#'

#: The id of an element: letters, digits and the punctuation the case uses
#: (`RSC.2025.G1.1.Ledgerline.CHG01`, `M-RSC`). Anything else would not survive as a handle
#: in a URL path and a Turtle literal at once.
ID_SHAPE = re.compile(r'^[A-Za-z][A-Za-z0-9_.:\-]*$')
#: The id of a template element may also hold placeholders, which the
#: instantiation fills in: `<a>.<cy>.G1.1.<s>.<ct>`. Only the case reader
#: takes them; an instance never carries one.
TEMPLATE_ID_SHAPE = re.compile(r'^(?:[A-Za-z]|<[A-Za-z_]\w*>)(?:[A-Za-z0-9_.:\-]|<[A-Za-z_]\w*>)*$')


def output_paths(case_dir):
    """The output paths that main() gives to the writers, under `case_dir`."""
    return {
        'case_dir': case_dir,
        'ttl': os.path.join(case_dir, 'assurance-case.ttl'),
        'js': os.path.join(case_dir, 'assurance-case.js'),
        'attention': os.path.join(case_dir, 'attention.json'),
    }
