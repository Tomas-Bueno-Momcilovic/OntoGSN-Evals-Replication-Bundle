import java.io.BufferedReader;
import java.io.File;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

import org.semanticweb.owlapi.apibinding.OWLManager;
import org.semanticweb.owlapi.formats.TurtleDocumentFormat;
import org.semanticweb.owlapi.io.FileDocumentSource;
import org.semanticweb.owlapi.model.OWLAxiom;
import org.semanticweb.owlapi.model.OWLOntology;
import org.semanticweb.owlapi.model.OWLOntologyManager;
import org.swrlapi.core.SWRLRuleEngine;
import org.swrlapi.factory.SWRLAPIFactory;

/**
 * The bridge of the SWRLAPI with its Drools engine, in a serve mode.
 *
 *   java SwrlapiBridge <ontology.nt> <owl2rl: on|off>
 *
 * At the start it loads the ontology with the rules and keeps its axioms. It
 * creates one rule engine over them and runs it once, so that the classes of
 * Drools are loaded. Then it prints that it is ready. After that it reads one
 * request per line:
 *
 *   pass <tab> <data.nt> <tab> <output.nt>
 *   quit
 *
 * A pass loads the data file with a new ontology manager, adds the axioms of
 * the ontology, creates a new rule engine, imports the asserted axioms, runs
 * the rules and writes the inferred assertions. The engine keeps the inferred
 * axioms apart from the asserted ones, so the output holds only what the
 * rules added. Each answer is one line that starts with "@@" and holds a JSON
 * object.
 *
 * Why a new engine per pass (found by test): an engine numbers
 * the properties and the classes again at each import, and its compiled rules
 * keep the numbers of their creation. An engine that is created before the
 * data can then miss a rule, without an error. Why a new manager per pass: an
 * engine listens to the manager of its ontology and is never released from
 * it. The import after disableAll() is needed: the factory imports once with
 * the OWL 2 RL rules on, and only a second import turns them off.
 */
public class SwrlapiBridge {

    public static void main(String[] args) throws Exception {
        boolean owl2rl = args.length > 1 && args[1].equals("on");
        long t0 = System.nanoTime();
        OWLOntologyManager manager = OWLManager.createOWLOntologyManager();
        OWLOntology ontology = manager.loadOntologyFromOntologyDocument(
                new FileDocumentSource(new File(args[0]), new TurtleDocumentFormat()));
        Set<OWLAxiom> axioms = new HashSet<>(ontology.getAxioms());
        long t1 = System.nanoTime();
        SWRLRuleEngine engine = engine(ontology, owl2rl);
        long t2 = System.nanoTime();
        engine.importAssertedOWLAxioms();
        engine.run();
        long t3 = System.nanoTime();
        String version = engine.getRuleEngineVersion();
        Triples.reply(Triples.json(
                "reasoner", "SWRLAPI with " + engine.getRuleEngineName() + (version == null ? "" : " " + version),
                "rules", engine.getNumberOfImportedSWRLRules(),
                "owl2rl_rules", engine.getOWL2RLEngine().getEnabledRules().size(),
                "axioms", axioms.size(),
                "peak_heap_mb", Triples.peakHeapMb(),
                "load_ms", Triples.ms(t0, t1),
                "engine_ms", Triples.ms(t1, t2),
                "first_ms", Triples.ms(t2, t3)));
        engine = null;
        ontology = null;
        manager = null;

        BufferedReader in = Triples.requests();
        String line;
        while ((line = in.readLine()) != null) {
            String[] f = line.split("\t");
            if (f[0].equals("quit")) {
                break;
            }
            if (!f[0].equals("pass") || f.length < 3) {
                Triples.reply(Triples.json("error", "a request is: pass <tab> data file <tab> output file"));
                continue;
            }
            try {
                Triples.reply(pass(axioms, owl2rl, new File(f[1]), new File(f[2])));
            } catch (Throwable e) {
                Triples.reply(Triples.error(e));
            }
        }
        System.exit(0);
    }

    private static SWRLRuleEngine engine(OWLOntology ontology, boolean owl2rl) throws Exception {
        SWRLRuleEngine engine = SWRLAPIFactory.createSWRLRuleEngine(ontology);
        if (!owl2rl) {
            engine.getOWL2RLEngine().disableAll();
        }
        return engine;
    }

    private static String pass(Set<OWLAxiom> axioms, boolean owl2rl, File data, File target) throws Exception {
        Triples.resetPeakHeap();
        long t0 = System.nanoTime();
        OWLOntologyManager manager = OWLManager.createOWLOntologyManager();
        OWLOntology ontology = manager.loadOntologyFromOntologyDocument(
                new FileDocumentSource(data, new TurtleDocumentFormat()));
        long t1 = System.nanoTime();
        manager.addAxioms(ontology, axioms);
        long t2 = System.nanoTime();
        SWRLRuleEngine engine = engine(ontology, owl2rl);
        long t3 = System.nanoTime();
        engine.importAssertedOWLAxioms();
        long t4 = System.nanoTime();
        engine.run();
        long t5 = System.nanoTime();
        Set<String> lines = new LinkedHashSet<>();
        int other = 0;
        for (OWLAxiom axiom : engine.getInferredOWLAxioms()) {
            String line = Triples.axiom(axiom);
            if (line != null) {
                lines.add(line);
            } else {
                other++;
            }
        }
        Triples.write(target, lines);
        long t6 = System.nanoTime();
        List<String> notes = new ArrayList<>();
        if (other > 0) {
            notes.add(other + " inferred axioms are not assertions (for example declarations) and are left out");
        }
        return Triples.json(
                "rules", engine.getNumberOfImportedSWRLRules(),
                "owl2rl_rules", engine.getOWL2RLEngine().getEnabledRules().size(),
                "asserted", engine.getNumberOfAssertedOWLAxioms(),
                "inferred", engine.getNumberOfInferredOWLAxioms(),
                "entailed", lines.size(),
                "peak_heap_mb", Triples.peakHeapMb(),
                "parse_ms", Triples.ms(t0, t1),
                "add_ms", Triples.ms(t1, t2),
                "engine_ms", Triples.ms(t2, t3),
                "import_ms", Triples.ms(t3, t4),
                "reason_ms", Triples.ms(t4, t5),
                "read_ms", Triples.ms(t5, t6),
                "notes", notes);
    }
}
