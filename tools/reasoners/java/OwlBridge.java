import java.io.BufferedReader;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.EnumSet;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

import org.semanticweb.owlapi.apibinding.OWLManager;
import org.semanticweb.owlapi.formats.TurtleDocumentFormat;
import org.semanticweb.owlapi.io.FileDocumentSource;
import org.semanticweb.owlapi.model.AxiomType;
import org.semanticweb.owlapi.model.IRI;
import org.semanticweb.owlapi.model.OWLAxiom;
import org.semanticweb.owlapi.model.OWLClass;
import org.semanticweb.owlapi.model.OWLDataFactory;
import org.semanticweb.owlapi.model.OWLDataProperty;
import org.semanticweb.owlapi.model.OWLDataPropertyAssertionAxiom;
import org.semanticweb.owlapi.model.OWLLiteral;
import org.semanticweb.owlapi.model.OWLNamedIndividual;
import org.semanticweb.owlapi.model.OWLObjectProperty;
import org.semanticweb.owlapi.model.OWLOntology;
import org.semanticweb.owlapi.model.OWLOntologyManager;
import org.semanticweb.owlapi.reasoner.InferenceType;
import org.semanticweb.owlapi.reasoner.OWLReasoner;
import org.semanticweb.owlapi.reasoner.OWLReasonerFactory;

/**
 * The bridge of the OWL 2 DL reasoners (Openllet, HermiT), which share the
 * OWLReasoner interface of the OWL API, in a serve mode.
 *
 *   java OwlBridge <reasoner factory class> <ontology.nt> <questions.txt>
 *
 * At the start it loads the ontology with the rules, and it creates one
 * reasoner without data and disposes it, so that the classes of the reasoner
 * are loaded. Then it prints that it is ready. After that it reads one
 * request per line:
 *
 *   pass <tab> <data.nt> <tab> <output.nt>
 *   keep <tab> <data.nt> <tab> <output.nt> <tab> first
 *   keep <tab> <more.nt> <tab> <output.nt> <tab> next <tab> <gone.nt>
 *   quit
 *
 * A pass adds the axioms of the data file to the ontology, creates a new
 * reasoner, tests the consistency, asks the questions, disposes the reasoner
 * and removes the data axioms again. Both reasoners load the whole ontology
 * again when a pass brings new individuals, so a reasoner that stays would
 * save nothing. The caller removes from the output what the input already
 * holds. Each answer is one line that starts with "@@" and holds a JSON
 * object.
 *
 * A request "keep" is a pass that leaves its data axioms in the ontology, for
 * a caller whose data changes little from pass to pass. With "first", the
 * bridge removes the axioms that it kept, and the file holds the whole data.
 * With "next", the file <gone.nt> holds the lines that left the data, and the
 * file <more.nt> the lines that are new. Each of the two files also holds the
 * declarations of the terms of its lines. The bridge removes the kept axioms
 * of <gone.nt> and adds the axioms of <more.nt> to those that it kept. A
 * statement that individuals differ is never kept: each file <more.nt> states
 * it for the individuals of the whole data. So the reasoner gets the same
 * axioms as in a pass over the whole data. After a failure the bridge keeps
 * nothing. A sixth field names a file with the whole data: then the bridge
 * compares its data axioms with those of that file, and the answer holds the
 * numbers "kept_missing" and "kept_extra", and some of these axioms as "kept_other".
 *
 * The questions file says what the bridge asks the reasoner, one question per
 * line, with a tab between the fields:
 *
 *   all                      every class, object property and data property
 *                            of the ontology, for each individual
 *   class <iri>              the individuals of this class
 *   object <iri>             the values of this object property, for each individual
 *   data <iri>               the values of this data property, for each individual
 *   test <property iri> <subject classes> const <datatype iri> <text>
 *   test <property iri> <subject classes> source <property iris, or *>
 *
 * A "test" line is for a reasoner that answers a question for data values
 * with the stated values only (HermiT). The bridge then asks whether the
 * reasoner entails one value for one individual. The individuals are those of
 * all the subject classes (a space between the IRIs), or all individuals when
 * the field is empty. The values are one constant, or the stated values of
 * the source properties (a space between the IRIs, "*" for every stated
 * value).
 */
public class OwlBridge {

    private static boolean all = false;
    private static final List<IRI> classes = new ArrayList<>();
    private static final List<IRI> objects = new ArrayList<>();
    private static final List<IRI> datas = new ArrayList<>();
    private static final List<String[]> tests = new ArrayList<>();
    /** The data axioms that a request "keep" left in the ontology. */
    private static final Set<OWLAxiom> kept = new HashSet<>();

    public static void main(String[] args) throws Exception {
        long t0 = System.nanoTime();
        OWLOntologyManager manager = OWLManager.createOWLOntologyManager();
        OWLOntology ontology = manager.loadOntologyFromOntologyDocument(
                new FileDocumentSource(new File(args[1]), new TurtleDocumentFormat()));
        for (String line : Files.readAllLines(new File(args[2]).toPath(), StandardCharsets.UTF_8)) {
            String[] f = line.split("\t", -1);
            if (f[0].equals("all")) {
                all = true;
            } else if (f[0].equals("class")) {
                classes.add(IRI.create(f[1]));
            } else if (f[0].equals("object")) {
                objects.add(IRI.create(f[1]));
            } else if (f[0].equals("data")) {
                datas.add(IRI.create(f[1]));
            } else if (f[0].equals("test")) {
                tests.add(f);
            }
        }
        long t1 = System.nanoTime();
        OWLReasonerFactory factory = factory(args[0]);
        OWLReasoner first = factory.createReasoner(ontology);
        first.isConsistent();
        String name = first.getReasonerName() + " " + first.getReasonerVersion();
        first.dispose();
        long t2 = System.nanoTime();
        Triples.reply(Triples.json(
                "reasoner", name,
                "rules", ontology.getAxiomCount(AxiomType.SWRL_RULE),
                "axioms", ontology.getAxiomCount(),
                "peak_heap_mb", Triples.peakHeapMb(),
                "load_ms", Triples.ms(t0, t1),
                "first_ms", Triples.ms(t1, t2)));

        BufferedReader in = Triples.requests();
        String line;
        while ((line = in.readLine()) != null) {
            String[] f = line.split("\t");
            if (f[0].equals("quit")) {
                break;
            }
            boolean keep = f[0].equals("keep") && f.length >= 4 && (f[3].equals("first") || f[3].equals("next"));
            if (!keep && (!f[0].equals("pass") || f.length < 3)) {
                Triples.reply(Triples.json("error", "a request is: pass <tab> data file <tab> output file, "
                        + "or: keep <tab> data file <tab> output file <tab> first or next <tab> file of the "
                        + "lines that left"));
                continue;
            }
            try {
                boolean next = keep && f[3].equals("next");
                Triples.reply(pass(manager, ontology, factory, new File(f[1]), new File(f[2]), keep, next,
                        next && f.length > 4 && !f[4].isEmpty() ? new File(f[4]) : null,
                        keep && f.length > 5 ? new File(f[5]) : null));
            } catch (Throwable e) {
                manager.removeAxioms(ontology, kept);
                kept.clear();
                Triples.reply(Triples.error(e));
            }
        }
        System.exit(0);
    }

    /**
     * One pass. With `keep`, the data axioms of the pass stay in the ontology
     * (`kept`). With `next`, the axioms that are kept stay too, apart from
     * those of the file `gone`. The time to remove kept axioms counts as
     * "remove_ms". With `whole`, the answer says how the data axioms differ
     * from those of that file.
     */
    private static String pass(OWLOntologyManager manager, OWLOntology ontology, OWLReasonerFactory factory,
            File data, File target, boolean keep, boolean next, File gone, File whole) throws Exception {
        Triples.resetPeakHeap();
        long start = System.nanoTime();
        if (!next && !kept.isEmpty()) {
            manager.removeAxioms(ontology, kept);
            kept.clear();
        }
        if (gone != null) {
            Set<OWLAxiom> out = Triples.fileAxioms(manager, gone);
            out.retainAll(kept);
            manager.removeAxioms(ontology, out);
            kept.removeAll(out);
        }
        long t0 = System.nanoTime();
        Set<OWLAxiom> axioms = Triples.dataAxioms(manager, ontology, data);
        long t1 = System.nanoTime();
        OWLReasoner reasoner = null;
        try {
            manager.addAxioms(ontology, axioms);
            if (keep) {
                Set<OWLAxiom> own = new HashSet<>();
                for (OWLAxiom a : axioms) {
                    if (a.isOfType(AxiomType.DIFFERENT_INDIVIDUALS)) {
                        own.add(a);
                    } else {
                        kept.add(a);
                    }
                }
                axioms = own;
            }
            int[] differs = null;
            List<String> other = new ArrayList<>();
            long t1b = System.nanoTime();
            if (whole != null) {
                Set<OWLAxiom> held = new HashSet<>(kept);
                held.addAll(axioms);
                Set<OWLAxiom> fixed = new HashSet<>(ontology.getAxioms());
                fixed.removeAll(held);
                Set<OWLAxiom> wanted = Triples.fileAxioms(manager, whole);
                wanted.removeAll(fixed);
                Set<OWLAxiom> missing = new HashSet<>(wanted);
                missing.removeAll(held);
                held.removeAll(wanted);
                differs = new int[] {missing.size(), held.size()};
                for (OWLAxiom a : missing) {
                    if (other.size() < 6) {
                        other.add("missing: " + a);
                    }
                }
                for (OWLAxiom a : held) {
                    if (other.size() < 12) {
                        other.add("extra: " + a);
                    }
                }
            }
            long t2 = System.nanoTime();
            reasoner = factory.createReasoner(ontology);
            boolean consistent = reasoner.isConsistent();
            List<String> notes = new ArrayList<>();
            Set<String> lines = new LinkedHashSet<>();
            long t3 = System.nanoTime();
            long t4 = t3;
            long tested = 0;
            int individuals = ontology.getIndividualsInSignature().size();
            if (consistent) {
                precompute(reasoner);
                t4 = System.nanoTime();
                ask(manager.getOWLDataFactory(), ontology, reasoner, lines, notes);
                tested = test(manager.getOWLDataFactory(), ontology, reasoner, lines);
                if (!tests.isEmpty()) {
                    notes.add(tested + " entailment tests for the data values that a rule head can set");
                }
            } else {
                notes.add("the ontology is inconsistent, so the reasoner infers nothing");
            }
            long t5 = System.nanoTime();
            Triples.write(target, lines);
            int count = ontology.getAxiomCount();
            reasoner.dispose();
            reasoner = null;
            manager.removeAxioms(ontology, axioms);
            axioms = null;
            long t6 = System.nanoTime();
            return Triples.json(
                    "consistent", consistent,
                    "axioms", count,
                    "individuals", individuals,
                    "entailed", lines.size(),
                    "tests", tested,
                    "peak_heap_mb", Triples.peakHeapMb(),
                    "parse_ms", Triples.ms(t0, t1),
                    "add_ms", Triples.ms(t1, t1b),
                    "consistency_ms", Triples.ms(t2, t3),
                    "reason_ms", Triples.ms(t3, t4),
                    "extract_ms", Triples.ms(t4, t5),
                    "remove_ms", Triples.ms(start, t0) + Triples.ms(t5, t6),
                    "kept_missing", differs == null ? -1 : differs[0],
                    "kept_extra", differs == null ? -1 : differs[1],
                    "kept_other", other,
                    "notes", notes);
        } finally {
            if (reasoner != null) {
                reasoner.dispose();
            }
            if (axioms != null) {
                manager.removeAxioms(ontology, axioms);
            }
        }
    }

    private static void precompute(OWLReasoner reasoner) {
        Set<InferenceType> wanted = EnumSet.noneOf(InferenceType.class);
        if (all || !classes.isEmpty() || !tests.isEmpty()) {
            wanted.add(InferenceType.CLASS_ASSERTIONS);
        }
        if (all || !objects.isEmpty()) {
            wanted.add(InferenceType.OBJECT_PROPERTY_ASSERTIONS);
        }
        if (all || !datas.isEmpty()) {
            wanted.add(InferenceType.DATA_PROPERTY_ASSERTIONS);
        }
        wanted.retainAll(reasoner.getPrecomputableInferenceTypes());
        if (!wanted.isEmpty()) {
            reasoner.precomputeInferences(wanted.toArray(new InferenceType[0]));
        }
    }

    /** The questions for classes, object property values and data property values. */
    private static void ask(OWLDataFactory df, OWLOntology ontology, OWLReasoner reasoner, Set<String> lines,
            List<String> notes) {
        Set<OWLNamedIndividual> individuals = ontology.getIndividualsInSignature();
        List<OWLObjectProperty> objectProperties = new ArrayList<>();
        List<OWLDataProperty> dataProperties = new ArrayList<>();
        if (all) {
            objectProperties.addAll(ontology.getObjectPropertiesInSignature());
            dataProperties.addAll(ontology.getDataPropertiesInSignature());
            for (OWLNamedIndividual i : individuals) {
                for (OWLClass c : reasoner.getTypes(i, false).getFlattened()) {
                    add(lines, Triples.type(i, c));
                }
            }
        } else {
            for (IRI iri : classes) {
                OWLClass c = df.getOWLClass(iri);
                for (OWLNamedIndividual i : reasoner.getInstances(c, false).getFlattened()) {
                    add(lines, Triples.type(i, c));
                }
            }
            for (IRI iri : objects) {
                objectProperties.add(df.getOWLObjectProperty(iri));
            }
            for (IRI iri : datas) {
                dataProperties.add(df.getOWLDataProperty(iri));
            }
        }
        boolean dataValues = true;
        for (OWLNamedIndividual i : individuals) {
            for (OWLObjectProperty p : objectProperties) {
                if (p.isOWLTopObjectProperty() || p.isOWLBottomObjectProperty()) {
                    continue;
                }
                for (OWLNamedIndividual j : reasoner.getObjectPropertyValues(i, p).getFlattened()) {
                    add(lines, Triples.object(i, p, j));
                }
            }
            for (OWLDataProperty p : dataProperties) {
                if (!dataValues || p.isOWLTopDataProperty() || p.isOWLBottomDataProperty()) {
                    continue;
                }
                try {
                    for (OWLLiteral l : reasoner.getDataPropertyValues(i, p)) {
                        add(lines, Triples.data(i, p, l));
                    }
                } catch (UnsupportedOperationException e) {
                    dataValues = false;
                    notes.add("the reasoner does not give data property values: " + e.getMessage());
                }
            }
        }
    }

    /** The entailment tests of the "test" lines. Returns their number. */
    private static long test(OWLDataFactory df, OWLOntology ontology, OWLReasoner reasoner, Set<String> lines) {
        long count = 0;
        Set<String> done = new HashSet<>();
        Set<OWLDataPropertyAssertionAxiom> stated = null;
        for (String[] f : tests) {
            OWLDataProperty property = df.getOWLDataProperty(IRI.create(f[1]));
            Set<OWLNamedIndividual> subjects = null;
            for (String c : f[2].split(" ")) {
                if (c.isEmpty()) {
                    continue;
                }
                Set<OWLNamedIndividual> found = reasoner.getInstances(df.getOWLClass(IRI.create(c)), false)
                        .getFlattened();
                if (subjects == null) {
                    subjects = new LinkedHashSet<>(found);
                } else {
                    subjects.retainAll(found);
                }
            }
            if (subjects == null) {
                subjects = ontology.getIndividualsInSignature();
            }
            Set<OWLLiteral> values = new LinkedHashSet<>();
            if (f[3].equals("const")) {
                values.add(f[4].startsWith("@")
                        ? df.getOWLLiteral(unescape(f[5]), f[4].substring(1))
                        : df.getOWLLiteral(unescape(f[5]), df.getOWLDatatype(IRI.create(f[4]))));
            } else {
                if (stated == null) {
                    stated = ontology.getAxioms(AxiomType.DATA_PROPERTY_ASSERTION);
                }
                Set<String> sources = new HashSet<>();
                for (String s : f[4].split(" ")) {
                    sources.add(s);
                }
                for (OWLDataPropertyAssertionAxiom a : stated) {
                    if (sources.contains("*") || (!a.getProperty().isAnonymous()
                            && sources.contains(a.getProperty().asOWLDataProperty().getIRI().toString()))) {
                        values.add(a.getObject());
                    }
                }
            }
            for (OWLNamedIndividual i : subjects) {
                for (OWLLiteral l : values) {
                    String line = Triples.data(i, property, l);
                    if (line == null || !done.add(line)) {
                        continue;
                    }
                    count++;
                    if (reasoner.isEntailed(df.getOWLDataPropertyAssertionAxiom(property, i, l))) {
                        lines.add(line);
                    }
                }
            }
        }
        return count;
    }

    private static String unescape(String s) {
        return s.replace("\\t", "\t").replace("\\n", "\n").replace("\\\\", "\\");
    }

    private static void add(Set<String> lines, String line) {
        if (line != null) {
            lines.add(line);
        }
    }

    /** The factory by its class name: a static getInstance(), or a constructor without arguments. */
    private static OWLReasonerFactory factory(String className) throws Exception {
        Class<?> c = Class.forName(className);
        try {
            return (OWLReasonerFactory) c.getMethod("getInstance").invoke(null);
        } catch (NoSuchMethodException e) {
            return (OWLReasonerFactory) c.getDeclaredConstructor().newInstance();
        }
    }
}
