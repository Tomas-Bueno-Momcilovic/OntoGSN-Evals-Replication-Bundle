"""owlready2 with its Pellet: an OWL 2 DL reasoner behind a Python library.

owlready2 holds the jars of Pellet 2.3.1. It writes its triples to a file,
starts Pellet as a Java process, and puts what Pellet inferred into a separate
ontology, `http://inferrences/`. This module returns the triples of that
ontology. Pellet runs the `swrlb:` built-ins and no `swrlx:` built-in, so a
rule with `swrlx:makeOWLThing` goes to `result.skipped`. When the graph holds
a contradiction, `result.consistent` is False. owlready2 keeps only the most
specific classes of an individual: with Solution under Evidence, it does not
return that a solution is an Evidence.

Needs `pip install owlready2` and a Java runtime. A `timeout` stops the Java
process of Pellet through the keyword arguments that owlready2 gives to
`subprocess.run`.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import time

from rdflib import Literal, URIRef
from rdflib.namespace import OWL, RDF, XSD

from . import prepare as prep
from .base import Reasoner, ReasonerError, ReasonerTimeout, _ms
from .prepare import SWRLB

INFERRED = 'http://inferrences/'
_NO_IRI = re.compile(r'[\s"<>{}|^`\\]')
#: Pellet prints a data value as an ATerm, and owlready2 keeps the escapes.
#: A backslash comes before one of these characters, or before three
#: characters that give the code of any other character: a backtick is
#: `\140`, and an em dash is `\°24`.
_ATERM = {'n': '\n', 't': '\t', 'b': '\b', 'r': '\r', 'f': '\f', '\\': '\\', "'": "'", '"': '"'}


def _unescape(text):
    """The text of a data value, without the escapes of Pellet. Java counts
    a character outside the BMP as two, and the two join again here. Java
    writes the answer in the code page of the system, and a first character
    of a code that the code page lacks arrives as `?`. Such a code stays as
    it is, because nothing can give the character back."""
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c != '\\' or i + 1 == len(text):
            out.append(c)
            i += 1
        elif text[i + 1] in _ATERM:
            out.append(_ATERM[text[i + 1]])
            i += 2
        elif (i + 3 < len(text) and text[i + 1] != '?'
              and text[i + 2] in '01234567' and text[i + 3] in '01234567'):
            code = (ord(text[i + 1]) - 48) * 64 + (ord(text[i + 2]) - 48) * 8 + ord(text[i + 3]) - 48
            out.append(chr(code) if 0 <= code < 0x10000 else text[i:i + 4])
            i += 4
        else:
            out.append(c)
            i += 1
    return ''.join(out).encode('utf-16', 'surrogatepass').decode('utf-16', 'surrogatepass')


class Owlready(Reasoner):
    name = 'owlready'
    #: owlready2 starts Pellet again in each pass, so no engine stays: a
    #: session reads the ontology and the rules once, and each pass is cold.
    stays = False

    def __init__(self, memory=None):
        #: The heap of the Java process in megabytes, for example 4000.
        self.memory = memory

    def builtin(self, iri):
        return iri.startswith(SWRLB)

    def check(self):
        try:
            import owlready2  # noqa: F401
        except ImportError:
            raise ReasonerError('this reasoner needs the package owlready2: pip install owlready2')
        from .javabridge import _tool
        if not _tool('java'):
            raise ReasonerError('this reasoner needs a Java runtime (java) on the PATH, or JAVA_HOME')

    def _pass(self, session, part, work, result, timeout):
        import owlready2
        import owlready2.reasoning
        from .javabridge import _tool
        owlready2.JAVA_EXE = _tool('java')
        if self.memory:
            owlready2.reasoning.JAVA_MEMORY = self.memory

        t0 = time.perf_counter()
        # The ontology and the rules, then the lines of the data that `prepare` made.
        source = os.path.join(work, 'input.nt')
        with open(source, 'wb') as fh:
            fh.write((prep.ntriples(session.static.held() - part.facts - part.extra)
                      + part.ntriples()).encode('utf-8'))
        world = owlready2.World()
        world.get_ontology('file://' + source.replace('\\', '/')).load()
        result.ms['load'] = _ms(t0)

        t0 = time.perf_counter()
        # owlready2 gives these keyword arguments to subprocess.run, which
        # stops the Java process after the timeout.
        kargs = owlready2.reasoning._subprocess_kargs
        if timeout:
            kargs['timeout'] = timeout
        try:
            owlready2.sync_reasoner_pellet(world, infer_property_values=True,
                                           infer_data_property_values=True, debug=0)
            result.consistent = True
        except owlready2.OwlReadyInconsistentOntologyError:
            result.consistent = False
            result.notes.append('the ontology is inconsistent, so the reasoner infers nothing')
        except owlready2.OwlReadyJavaError as e:
            world.close()
            raise ReasonerError('Pellet failed:\n%s' % str(e)[-3000:])
        except subprocess.TimeoutExpired:
            world.close()
            raise ReasonerTimeout('owlready did not finish in %s seconds' % timeout)
        finally:
            kargs.pop('timeout', None)
        result.ms['reason'] = _ms(t0)
        result.engine = 'owlready2 %s with its Pellet' % owlready2.VERSION
        result.engine_ms = result.ms['reason']

        t0 = time.perf_counter()
        derived = []
        if result.consistent:
            graph = world.as_rdflib_graph()
            header = (RDF.type, OWL.Ontology)
            # owlready2 also states of some terms that they are an owl:Thing,
            # and it returns the class hierarchy. Neither is about the data.
            thing = (RDF.type, OWL.Thing)
            classes = session.static.classes
            # owlready2 reads the answer of Pellet line by line. A literal
            # with a line break gives it terms that are no IRI, and rdflib
            # then logs a warning for each.
            quiet = logging.getLogger('rdflib.term')
            level = quiet.level
            quiet.setLevel(logging.ERROR)
            try:
                found = list(graph.get_context(world.get_ontology(INFERRED)).triples((None, None, None)))
            finally:
                quiet.setLevel(level)
            broken = 0
            for s, p, o in found:
                if (p, o) == header or (p, o) == thing or s in classes:
                    continue
                if any(isinstance(x, URIRef) and _NO_IRI.search(x) for x in (s, p, o)):
                    broken += 1
                    continue
                if isinstance(o, Literal) and (o.datatype == XSD.string or '\\' in o):
                    # owlready2 returns a plain literal as an xsd:string, and
                    # the text with the escapes of Pellet (`_unescape`).
                    o = Literal(_unescape(str(o)), lang=o.language,
                                datatype=None if o.datatype == XSD.string else o.datatype)
                derived.append((s, p, o))
            if broken:
                result.notes.append('%d triples of owlready2 are left out: a term of them is no IRI, because '
                                    'owlready2 does not read a literal with a line break' % broken)
        result.ms['read'] = _ms(t0)
        result.counts['entailed'] = len(derived)
        world.close()
        return derived
