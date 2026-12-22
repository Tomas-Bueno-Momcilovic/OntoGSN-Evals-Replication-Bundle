"""The OntoGSN shapes. The selftest of the runner and the builder of the
OntoGSN Workbench check a case against them."""

import os

from ac.config import ONTOGSN, ROOT
from app import paths

#: Our improved copies of vendored shapes, at the vendored paths.
LOCAL = paths.at(paths.ONTOGSN_LOCAL, ROOT)
SHAPE_FILES = (os.path.join('ontology', 'shapes', 'ontogsn-main-shapes.ttl'),
               os.path.join('augmentation', 'shapes', 'ontogsn-augmentation-shapes.ttl'))


def ontogsn_shapes(rdflib, vendor=ONTOGSN, local=LOCAL):
    """The OntoGSN and Augmentation shapes. A shape in a file of the same
    path under process/ontogsn/ stands in the place of the vendored shape
    with its IRI (process/ontogsn/README.md)."""
    shapes = rdflib.Graph()
    for rel in SHAPE_FILES:
        if os.path.exists(os.path.join(vendor, rel)):
            shapes.parse(os.path.join(vendor, rel))
        copy = os.path.join(local, rel)
        if os.path.exists(copy):
            better = rdflib.Graph().parse(copy)
            for shape in set(better.subjects(rdflib.RDF.type, rdflib.URIRef('http://www.w3.org/ns/shacl#NodeShape'))):
                shapes.remove((shape, None, None))
            for t in better:
                shapes.add(t)
    return shapes

