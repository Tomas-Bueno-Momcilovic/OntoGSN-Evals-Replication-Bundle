"""The id rule of the auditing process, and the key families.

The spec of the process names its data model once, in `keys`
(process/rsc-audit.json): the keys of a work item in order, the placeholder that
each key has in a template id, and the families, the sets of keys that a copy
can carry. This module turns that model into SPARQL: the id and the IRI of a
copy, the data references that give the keys of a copy, and the tokens that
stand for a family in a query template. tools/gen_process_queries.py writes the queries
with it. A lint of the queries can read the same rule.

The id of a copy is the id of its template with each placeholder replaced by
the key of its value: `<a>.<cy>.G1.1.<s>.<ct>` with the keys of the family
KST is `RSC.2025.G1.1.Ledgerline.CHG01`, as the hub's instance of the same values. A
key whose placeholder the template id does not name follows it, after a dot:
`<a>.G1` with the keys of KC is `RSC.G1.2025`, so a query that looks for a
copy with more keys than its template names finds none. A family can leave a
key out where the template does not name it (`unnamed`): the evidence of an
issue or a response, whose templates have no `<e>`.

The IRI of a copy is the namespace and the id, without the brackets of a
placeholder left open, with every other character than a letter, a digit,
`-` and `_` written as `_`: RSC_2025_G1_1_Ledgerline_CHG01. A pattern IRI is its id
written the same way (a_cy_G1_1_s_ct), so the IRI of a copy is found from
the IRI of its template alone, by the same replacements on its local name.
One exception keeps a lookup from meeting a copy it does not look for: a key
whose placeholder the template id does not name is appended to the IRI after
`__`, not `_`. Else `RSC.2025.G1.1.Ledgerline.CHG01.I2` (the control goal with the keys
of an issue) would get the IRI of the issue goal `RSC.2025.G1.1.Ledgerline.CHG01_I2`.
No copy the process makes has such a key: the keys it appends to a real copy
(the requirement, the clarification) are named by no template, and keep the
single `_`.

A value goes into the text to replace in, never into the replacement, so no
sign of it is read as a group. The text is the id, then each value after its
key's name: `<a>.G1|audit=RSC|cycle=2025`. One REPLACE per placeholder moves
its value into the id, and a last one appends the values left over, after a
dot. rdflib's parser fails at about 20 nested calls, so each key costs one
REPLACE, not more.

The keys of a copy are OntoGSN data (`keys.refer`, process/README.md).
A copy is `gsn:instantiationOf` its template element. For each key but the
ones the spec skips (the audit and the cycle are inputs of every query), an
instantiation data reference is attached to the copy. Its label is the
placeholder (`<control>`), and it refers to an artefact whose identifier is
the key. For a domain key the artefact is the domain entry, whose IRI the
data entry builds from the run's namespace, a class prefix and the code. For
any other key it is a record of the case. There is one data reference and
one artefact per key and value, shared by every copy made for the item.
"""

from __future__ import annotations

import re

def with_prefix(text, prefix, iri):
    """The query with the prefix declared, once."""
    if re.search(r'(?m)^PREFIX %s:' % prefix, text):
        return text
    return 'PREFIX %s: <%s>\n' % (prefix, iri) + text


class IdRuleError(Exception):
    """A key model that names a key it does not order, or no family."""


def id_iri(namespace, expr):
    """The IRI an id `expr` names in the namespace (a string expression)."""
    return 'IRI(CONCAT(%s, REPLACE(REPLACE(%s, "[<>]", ""), "[^A-Za-z0-9_-]", "_")))' % (namespace, expr)


class IdRule:
    """The key model of a spec (`keys`), as SPARQL text.

    `argument` is the variable of the pattern argument in the query
    templates: its own copies (the instantiation, the case, the report) keep
    the audit and the cycle after it, and do not follow the id rule."""

    def __init__(self, keys, argument='?argument'):
        ids = keys.get('ids') or {}
        self.order = tuple(keys.get('order') or ())
        if not self.order or not ids.get('families'):
            raise IdRuleError('the key model needs `order` and `ids.families`')
        self.argument = argument
        #: The placeholder of a key in a template id: `a` for <a>.
        self.placeholder = dict(ids.get('placeholders') or {})
        #: The value of a key in an id: its variable, or the expression given.
        given = ids.get('value') or {}
        self.value = {k: given.get(k, '?' + k) for k in self.order}
        #: What a copy records beside a key: the test of an evidence item.
        also = {k: tuple(v) for k, v in (ids.get('with') or {}).items()}
        #: Per token of a family: its keys in order, and what a copy records.
        self.keys, self.family = {}, {}
        for name, members in ids['families'].items():
            unknown = [k for k in members if k not in self.order]
            if unknown:
                raise IdRuleError('the family %s names %s, which `order` does not hold' % (name, ', '.join(unknown)))
            token = '@%s@' % name
            self.keys[token] = tuple(k for k in self.order if k in members)
            self.family[token] = tuple(x for k in self.keys[token] for x in (k,) + also.get(k, ()))
        # A copy of the audit alone: its token in a template is the variable.
        self.first = '?' + self.order[0]
        self.keys[self.first] = (self.order[0],)
        #: Keys a family leaves out of an id whose template does not name them.
        self.unnamed = {'@%s@' % n: tuple(v) for n, v in (ids.get('unnamed') or {}).items()}
        #: How a key is given as data: the class prefix of each domain key,
        #: the prefix of a record, and the keys that get no data reference.
        refer = keys.get('refer') or {}
        self.domain = dict(refer.get('domain') or {})
        self.record = refer.get('record') or 'Record_'
        self.skip = tuple(refer.get('skip') or ())
        names = '|'.join(re.escape(t) for t in self.family)
        self._copy = re.compile(r'BIND\(IRI\(CONCAT\(STR\((\?\w+)\), "_", (%s)\)\) AS \?copy\)' % names)
        self._copy_iri = re.compile(r'IRI\(CONCAT\(STR\((\?\w+)\), "_", (@K\w+@|%s)((?:, [^()]+)?)\)\)'
                                    % re.escape(self.first))
        self._copy_id = re.compile(r'CONCAT\(\?eid, "\.", (@K\w+@)((?:, [^()]+)?)\)')

    # ------------------------------------------------------------ tokens

    def _part(self, key):
        """The value of a key as arguments of a CONCAT."""
        value = self.value[key]
        if value.startswith('CONCAT(') and value.endswith(')'):
            return value[len('CONCAT('):-1]
        return value

    def tokens(self):
        """What each family's tokens stand for in a template. `@K…@` is the
        values of the keys joined by `-`, as arguments of a CONCAT, for what
        is named after the pattern argument (`Arg_Audit_RSC-2025-report`).
        `@B…@`, with the same letters, is the filter that refuses a query
        whose keys are not bound."""
        out = {}
        for token, keys in self.keys.items():
            if token == self.first:
                continue
            out[token] = ', "-", '.join(self._part(k) for k in keys)
            out['@B' + token[2:]] = ' && '.join('BOUND(?%s)' % k for k in keys)
        return out

    # ------------------------------------------- the keys as data references

    def _ns(self):
        """The namespace of the case, as a string: that of the pattern argument."""
        return 'REPLACE(STR(%s), "[^#/]*$", "")' % self.argument

    def item_iri(self, key):
        """The IRI of the artefact that gives the key `key`: the domain entry
        of the run (`?namespace`), or the record of the case."""
        if key in self.domain:
            return 'IRI(CONCAT(?namespace, "%s", ?%s))' % (self.domain[key], key)
        return 'IRI(CONCAT(%s, "%s%s_", REPLACE(STR(?%s), "[^A-Za-z0-9_-]", "_")))' % (
            self._ns(), self.record, key, key)

    def refer(self, key, element):
        """What a write states for the key `key` of the copy `element`: the
        data reference of the item, attached to the copy, and the artefact
        it refers to. A key left unbound (the test of an evidence item
        without one) states nothing. Returns (template triples, WHERE binds)."""
        v = {'k': key, 'e': element}
        triples = """  ?kref_%(k)s a gsn:InstantiationDataReference ;
    schema:identifier ?kid_%(k)s ;
    rdfs:label "<%(k)s>" ;
    gsn:refersTo ?kitem_%(k)s ;
    gsn:attachedTo %(e)s .
  ?kitem_%(k)s a gsn:Artefact ;
    schema:identifier ?%(k)s .
""" % v
        binds = """  BIND(%(item)s AS ?kitem_%(k)s)
  BIND(IRI(CONCAT(%(ns)s, "IDR-%(k)s-", REPLACE(STR(?%(k)s), "[^A-Za-z0-9_-]", "_"))) AS ?kref_%(k)s)
  BIND(CONCAT("IDR.%(k)s.", STR(?%(k)s)) AS ?kid_%(k)s)
""" % dict(v, item=self.item_iri(key), ns=self._ns())
        return triples, binds

    def read_key(self, element, key, var=None):
        """The pattern that reads the key `key` of the element `element` of
        the case into `var` (default: the key's own variable)."""
        name = re.sub(r'\W', '', element) + '_' + key
        return """  ?kref_%(n)s gsn:attachedTo %(e)s ;
    rdfs:label "<%(k)s>" ;
    gsn:refersTo ?kitem_%(n)s .
  ?kitem_%(n)s schema:identifier %(v)s .
""" % {'n': name, 'e': element, 'k': key, 'v': var or '?' + key}

    def with_keys(self, text):
        """The query with the keys of the copy it makes stated as data: the
        copy is an instantiation of its pattern element, and each key comes
        from a data reference attached to it (`refer`)."""
        m = self._copy.search(text)
        head = text.split('\nWHERE', 1)[0]
        if not m or '?copy a ?type' not in head:
            return text
        triples = ['  ?copy gsn:instantiationOf %s .\n' % m.group(1)]
        binds = []
        for key in self.family[m.group(2)]:
            if key in self.skip:
                continue
            t, b = self.refer(key, '?copy')
            triples.append(t)
            binds.append(b)
        end = text.index('\n}\nWHERE')
        text = text[:end + 1] + ''.join(triples) + text[end + 1:]
        close = text.rstrip().rindex('}')
        text = text[:close] + ''.join(binds) + text[close:]
        return with_prefix(text, 'rdfs', 'http://www.w3.org/2000/01/rdf-schema#')

    # --------------------------------------------------------- the id rule

    def _filled(self, text, token, iri):
        """`text` (the id, or `_` + the local name + `_`) with each value of
        the keys of `token` in its placeholder, and the values left over
        after it."""
        keys = self.keys[token]
        value = (lambda k: 'REPLACE(%s, "[^A-Za-z0-9_-]", "_")' % self.value[k]) if iri else (lambda k: self.value[k])
        expr = 'CONCAT(%s, %s)' % (text, ', '.join('"|%s=", %s' % (k, value(k)) for k in keys))
        for key in keys:
            name = self.placeholder.get(key)
            if name is None:
                continue
            mark = '_)%s(_' % name if iri else ')<%s>(' % name
            expr = 'REPLACE(%s, "^([^|]*%s[^|]*)(.*)[|]%s=([^|]*)(.*)$", "$1$4$2$3$5")' % (expr, mark, key)
        for key in self.unnamed.get(token, ()):
            expr = 'REPLACE(%s, "[|]%s=[^|]*", "")' % (expr, key)
        if iri:
            nameless = '|'.join(k for k in keys if k not in self.placeholder)
            if nameless:
                expr = 'REPLACE(%s, "[|](?:%s)=([^|]*)", "$1_")' % (expr, nameless)
            return 'REPLACE(REPLACE(%s, "[|][a-z]+=([^|]*)", "_$1_"), "^_(.*)_$", "$1")' % expr
        return 'REPLACE(%s, "[|][a-z]+=", ".")' % expr

    def fill_id(self, expr, token):
        """The id of a copy: the template id `expr` with the keys of `token`."""
        return self._filled(expr, token, iri=False)

    def copy_local(self, var, token):
        """The local name of the IRI of the copy of the template `var` with
        the keys of `token`, as a string."""
        return self._filled('"_", REPLACE(STR(%s), "^.*[#/]", ""), "_"' % var, token, iri=True)

    def copy_str(self, var, token):
        """The IRI of the copy of the template `var` with the keys of `token`,
        as a string."""
        return 'CONCAT(REPLACE(STR(%s), "[^#/]*$", ""), %s)' % (var, self.copy_local(var, token))

    def copies(self, text):
        """The query with the IRI and the id of each copy built by the id
        rule: `IRI(CONCAT(STR(?X), "_", @KST@))`, with what follows the keys
        (`, "-statement"`), on any element but the pattern argument, and
        `CONCAT(?eid, ".", @KST@)`."""
        def iri(m):
            if m.group(1) == self.argument:
                return m.group(0)
            if not m.group(3):
                return 'IRI(%s)' % self.copy_str(m.group(1), m.group(2))
            return 'IRI(CONCAT(%s%s))' % (self.copy_str(m.group(1), m.group(2)), m.group(3))

        def ident(m):
            if not m.group(2):
                return self.fill_id('?eid', m.group(1))
            return 'CONCAT(%s%s)' % (self.fill_id('?eid', m.group(1)), m.group(2))
        return self._copy_id.sub(ident, self._copy_iri.sub(iri, text))
