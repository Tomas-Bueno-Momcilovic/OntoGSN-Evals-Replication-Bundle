import java.io.BufferedWriter;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Collection;
import java.util.List;

import org.semanticweb.owlapi.model.IRI;
import org.semanticweb.owlapi.model.OWLAxiom;
import org.semanticweb.owlapi.model.OWLClassAssertionAxiom;
import org.semanticweb.owlapi.model.OWLClassExpression;
import org.semanticweb.owlapi.model.OWLDataPropertyAssertionAxiom;
import org.semanticweb.owlapi.model.OWLDataPropertyExpression;
import org.semanticweb.owlapi.model.OWLIndividual;
import org.semanticweb.owlapi.model.OWLLiteral;
import org.semanticweb.owlapi.model.OWLObjectPropertyAssertionAxiom;
import org.semanticweb.owlapi.model.OWLObjectPropertyExpression;

/**
 * What the bridges share: assertions as N-Triples lines, and the one line of
 * JSON that a bridge prints. It uses only calls that the OWL API has in its
 * versions 4 and 5, because the reasoners do not share one version.
 */
final class Triples {
    static final String TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>";
    private static final String XSD_STRING = "http://www.w3.org/2001/XMLSchema#string";
    private static final String PLAIN = "http://www.w3.org/1999/02/22-rdf-syntax-ns#PlainLiteral";
    private static final String LANG_STRING = "http://www.w3.org/1999/02/22-rdf-syntax-ns#langString";

    private Triples() {
    }

    static String iri(IRI iri) {
        return "<" + iri.toString() + ">";
    }

    static String node(OWLIndividual i) {
        if (i.isNamed()) {
            return iri(i.asOWLNamedIndividual().getIRI());
        }
        return "_:b" + i.asOWLAnonymousIndividual().getID().getID().replaceAll("[^A-Za-z0-9]", "");
    }

    static String literal(OWLLiteral l) {
        StringBuilder b = new StringBuilder("\"");
        escape(b, l.getLiteral());
        b.append('"');
        String type = l.getDatatype().getIRI().toString();
        if (l.hasLang()) {
            b.append('@').append(l.getLang());
        } else if (!type.equals(XSD_STRING) && !type.equals(PLAIN) && !type.equals(LANG_STRING)) {
            b.append("^^<").append(type).append('>');
        }
        return b.toString();
    }

    private static void escape(StringBuilder b, String s) {
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '\\': b.append("\\\\"); break;
                case '"': b.append("\\\""); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default: b.append(c);
            }
        }
    }

    /** "s rdf:type C ." for a named class other than owl:Thing, else null. */
    static String type(OWLIndividual i, OWLClassExpression c) {
        if (c.isAnonymous() || c.isOWLThing()) {
            return null;
        }
        return node(i) + " " + TYPE + " " + iri(c.asOWLClass().getIRI()) + " .";
    }

    static String object(OWLIndividual s, OWLObjectPropertyExpression p, OWLIndividual o) {
        if (p.isOWLTopObjectProperty()) {
            return null;
        }
        if (p.isAnonymous()) {
            return node(o) + " " + iri(p.getNamedProperty().getIRI()) + " " + node(s) + " .";
        }
        return node(s) + " " + iri(p.asOWLObjectProperty().getIRI()) + " " + node(o) + " .";
    }

    static String data(OWLIndividual s, OWLDataPropertyExpression p, OWLLiteral o) {
        if (p.isAnonymous() || p.isOWLTopDataProperty()) {
            return null;
        }
        return node(s) + " " + iri(p.asOWLDataProperty().getIRI()) + " " + literal(o) + " .";
    }

    /** The line of an assertion axiom, or null for any other axiom. */
    static String axiom(OWLAxiom ax) {
        if (ax instanceof OWLClassAssertionAxiom) {
            OWLClassAssertionAxiom a = (OWLClassAssertionAxiom) ax;
            return type(a.getIndividual(), a.getClassExpression());
        }
        if (ax instanceof OWLObjectPropertyAssertionAxiom) {
            OWLObjectPropertyAssertionAxiom a = (OWLObjectPropertyAssertionAxiom) ax;
            return object(a.getSubject(), a.getProperty(), a.getObject());
        }
        if (ax instanceof OWLDataPropertyAssertionAxiom) {
            OWLDataPropertyAssertionAxiom a = (OWLDataPropertyAssertionAxiom) ax;
            return data(a.getSubject(), a.getProperty(), a.getObject());
        }
        return null;
    }

    static void write(File file, Collection<String> lines) throws IOException {
        try (BufferedWriter w = Files.newBufferedWriter(file.toPath(), StandardCharsets.UTF_8)) {
            for (String line : lines) {
                w.write(line);
                w.write('\n');
            }
        }
    }

    // ---------------------------------------------- the serve mode of a bridge

    private static java.io.PrintStream out;

    /** Print one answer: a line that starts with "@@" and holds a JSON object. */
    static void reply(String json) {
        try {
            if (out == null) {
                out = new java.io.PrintStream(new java.io.FileOutputStream(java.io.FileDescriptor.out), true, "UTF-8");
            }
        } catch (java.io.UnsupportedEncodingException e) {
            throw new IllegalStateException(e);
        }
        out.println("@@" + json);
        out.flush();
    }

    /** The lines of the standard input: one request per line, fields apart by a tab. */
    static java.io.BufferedReader requests() {
        return new java.io.BufferedReader(new java.io.InputStreamReader(System.in, StandardCharsets.UTF_8));
    }

    /** The answer for a pass that failed. The bridge then waits for the next request. */
    static String error(Throwable e) {
        java.io.StringWriter w = new java.io.StringWriter();
        e.printStackTrace(new java.io.PrintWriter(w));
        String text = w.toString();
        return json("error", text.length() > 3000 ? text.substring(0, 3000) : text);
    }

    /**
     * The axioms of a data file that the ontology does not hold yet. A data
     * file repeats declarations of the ontology, and the removal of such an
     * axiom after the pass would take it out of the ontology.
     */
    static java.util.Set<OWLAxiom> dataAxioms(org.semanticweb.owlapi.model.OWLOntologyManager manager,
            org.semanticweb.owlapi.model.OWLOntology ontology, File file) throws Exception {
        java.util.Set<OWLAxiom> axioms = fileAxioms(manager, file);
        axioms.removeAll(ontology.getAxioms());
        return axioms;
    }

    /** The axioms of a data file. A file without a line has none. */
    static java.util.Set<OWLAxiom> fileAxioms(org.semanticweb.owlapi.model.OWLOntologyManager manager, File file)
            throws Exception {
        if (file.length() == 0) {
            return new java.util.HashSet<>();
        }
        org.semanticweb.owlapi.model.OWLOntology data = manager.loadOntologyFromOntologyDocument(
                new org.semanticweb.owlapi.io.FileDocumentSource(file,
                        new org.semanticweb.owlapi.formats.TurtleDocumentFormat()));
        java.util.Set<OWLAxiom> axioms = new java.util.HashSet<>(data.getAxioms());
        manager.removeOntology(data);
        return axioms;
    }

    /**
     * The peak heap of the JVM in megabytes: the sum of the peaks of its heap
     * pools since the start, or since the last resetPeakHeap().
     */
    static long peakHeapMb() {
        long sum = 0;
        for (java.lang.management.MemoryPoolMXBean pool
                : java.lang.management.ManagementFactory.getMemoryPoolMXBeans()) {
            if (pool.getType() == java.lang.management.MemoryType.HEAP && pool.getPeakUsage() != null) {
                sum += pool.getPeakUsage().getUsed();
            }
        }
        return Math.round(sum / (1024.0 * 1024.0));
    }

    static void resetPeakHeap() {
        for (java.lang.management.MemoryPoolMXBean pool
                : java.lang.management.ManagementFactory.getMemoryPoolMXBeans()) {
            pool.resetPeakUsage();
        }
    }

    static double ms(long from, long to) {
        return Math.round((to - from) / 100000.0) / 10.0;
    }

    /** One JSON object from keys and values. A value is a number, a boolean, a string or a list of strings. */
    static String json(Object... pairs) {
        StringBuilder b = new StringBuilder("{");
        for (int i = 0; i < pairs.length; i += 2) {
            if (i > 0) {
                b.append(", ");
            }
            b.append('"').append(pairs[i]).append("\": ");
            value(b, pairs[i + 1]);
        }
        return b.append('}').toString();
    }

    private static void value(StringBuilder b, Object v) {
        if (v instanceof Number || v instanceof Boolean) {
            b.append(v);
        } else if (v instanceof List) {
            b.append('[');
            boolean first = true;
            for (Object x : (List<?>) v) {
                if (!first) {
                    b.append(", ");
                }
                first = false;
                value(b, x);
            }
            b.append(']');
        } else {
            b.append('"');
            escape(b, String.valueOf(v));
            b.append('"');
        }
    }
}
