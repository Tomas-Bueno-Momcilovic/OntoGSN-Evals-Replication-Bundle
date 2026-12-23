"""The Java side of the reasoner modules: the JDK, the libraries, the bridges.

Three reasoners are Java libraries (the SWRLAPI, Openllet, HermiT). Each gets

* its libraries, which Maven copies once into `<cache>/lib/<name>/` from the
  file `java/<name>/pom.xml`,
* its bridge, a small Java program of `java/`, compiled once into
  `<cache>/classes/<name>/`, for the oldest Java that this module takes,
* one process per session: the bridge reads the ontology once, and then one
  data file per pass. For each pass it writes the inferred triples as
  N-Triples, and prints one line of JSON with its times (`Bridge`).

The cache is `tools/reasoners/.cache/`, or the folder that the environment
variable REASONERS_CACHE names. Git ignores it. When `mvn` is not on the PATH,
this module downloads Apache Maven into the cache.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
import zipfile

from .base import ReasonerError, ReasonerTimeout

HERE = os.path.dirname(os.path.abspath(__file__))
JAVA_DIR = os.path.join(HERE, 'java')
CACHE = os.environ.get('REASONERS_CACHE') or os.path.join(HERE, '.cache')

MAVEN_VERSION = '3.9.16'
MAVEN_URL = ('https://repo1.maven.org/maven2/org/apache/maven/apache-maven/'
             '{v}/apache-maven-{v}-bin.zip').format(v=MAVEN_VERSION)
MIN_JAVA = 11


# ----------------------------------------------------------------- the JDK

def _tool(name):
    """The path of `java` or `javac`: JAVA_HOME first, then the PATH."""
    exe = name + ('.exe' if os.name == 'nt' else '')
    home = os.environ.get('JAVA_HOME')
    if home and os.path.isfile(os.path.join(home, 'bin', exe)):
        return os.path.join(home, 'bin', exe)
    return shutil.which(name)


_JDK = None


def jdk():
    """(java, javac) of a JDK that is new enough, or a ReasonerError that says
    what to install."""
    global _JDK
    if _JDK is None:
        java, javac = _tool('java'), _tool('javac')
        if not java or not javac:
            raise ReasonerError(
                'this reasoner needs a Java Development Kit %d or newer (java and javac). '
                'Install one, for example from https://adoptium.net, and put it on the PATH '
                'or set JAVA_HOME.' % MIN_JAVA)
        # Java, javac and Maven write in the encoding of the system, so the default decoder is right.
        # errors='replace': a byte outside that encoding must not stop the run.
        out = subprocess.run([java, '-version'], capture_output=True, text=True, errors='replace')
        found = re.search(r'version "(\d+)(?:\.(\d+))?', out.stderr + out.stdout)
        major = int(found.group(1)) if found else 0
        if major == 1 and found.group(2):
            major = int(found.group(2))
        if major < MIN_JAVA:
            raise ReasonerError('this reasoner needs Java %d or newer. %s is Java %d.'
                                % (MIN_JAVA, java, major))
        _JDK = (java, javac)
    return _JDK


# --------------------------------------------------------------- the files

def _digest(paths):
    h = hashlib.sha256()
    for path in paths:
        with open(path, 'rb') as fh:
            h.update(fh.read())
    return h.hexdigest()


def _current(stamp, digest):
    if not os.path.isfile(stamp):
        return False
    with open(stamp, encoding='utf-8') as fh:
        return fh.read().strip() == digest


def _mark(stamp, digest):
    with open(stamp, 'w', encoding='utf-8') as fh:
        fh.write(digest)


def maven():
    """The path of `mvn`: the one on the PATH, or a download into the cache."""
    found = shutil.which('mvn')
    if found:
        return found
    home = os.path.join(CACHE, 'maven', 'apache-maven-' + MAVEN_VERSION)
    mvn = os.path.join(home, 'bin', 'mvn.cmd' if os.name == 'nt' else 'mvn')
    if not os.path.isfile(mvn):
        os.makedirs(os.path.dirname(home), exist_ok=True)
        archive = home + '-bin.zip'
        try:
            with urllib.request.urlopen(MAVEN_URL, timeout=120) as r:
                blob = r.read()
            with urllib.request.urlopen(MAVEN_URL + '.sha512', timeout=60) as r:
                want = r.read().decode('ascii').split()[0].strip().lower()
        except OSError as e:
            raise ReasonerError('Maven is not on the PATH, and the download of %s failed: %s. '
                                'Install Maven, or run this once with a network.' % (MAVEN_URL, e))
        if hashlib.sha512(blob).hexdigest() != want:
            raise ReasonerError('the download of %s does not match its SHA-512 sum' % MAVEN_URL)
        with open(archive, 'wb') as fh:
            fh.write(blob)
        with zipfile.ZipFile(archive) as z:
            z.extractall(os.path.dirname(home))
        os.remove(archive)
        if os.name != 'nt':
            os.chmod(mvn, 0o755)
    return mvn


def libraries(name):
    """The folder with the jars of a reasoner. Maven fills it on the first
    call, and again when `java/<name>/pom.xml` changes."""
    pom = os.path.join(JAVA_DIR, name, 'pom.xml')
    lib = os.path.join(CACHE, 'lib', name)
    stamp = os.path.join(lib, '.pom.sha256')
    digest = _digest([pom])
    if not _current(stamp, digest):
        java, _javac = jdk()
        if os.path.isdir(lib):
            shutil.rmtree(lib)
        os.makedirs(lib)
        env = dict(os.environ)
        env.setdefault('JAVA_HOME', _java_home(java))
        out = subprocess.run(
            [maven(), '-q', '-B', '-f', pom, 'dependency:copy-dependencies',
             '-DincludeScope=runtime', '-DoutputDirectory=' + lib],
            capture_output=True, text=True, errors='replace', env=env)
        if out.returncode != 0 or not any(f.endswith('.jar') for f in os.listdir(lib)):
            raise ReasonerError('Maven did not fetch the libraries of %s:\n%s'
                                % (name, (out.stdout + out.stderr)[-3000:]))
        _mark(stamp, digest)
    return lib


def _java_home(java):
    """The folder of the JDK, which Maven needs as JAVA_HOME. On Windows the
    PATH can hold a launcher stub (Oracle's javapath) outside the JDK folder,
    so ask Java."""
    out = subprocess.run([java, '-XshowSettings:properties', '-version'], capture_output=True, text=True,
                         errors='replace')
    found = re.search(r'java\.home = (.+)', out.stderr + out.stdout)
    return found.group(1).strip() if found else os.path.dirname(os.path.dirname(java))


def classes(name, sources):
    """The folder with the compiled bridge of a reasoner. `sources` are file
    names of `java/`. Compiles on the first call and when a source or MIN_JAVA
    changes. The classes are for MIN_JAVA, so they run on each JDK that `jdk`
    takes, also when it is not the JDK that compiled them."""
    lib = libraries(name)
    out_dir = os.path.join(CACHE, 'classes', name)
    paths = [os.path.join(JAVA_DIR, s) for s in sources]
    stamp = os.path.join(out_dir, '.src.sha256')
    digest = '%s release %d' % (_digest(paths), MIN_JAVA)
    if not _current(stamp, digest):
        _java, javac = jdk()
        if os.path.isdir(out_dir):
            shutil.rmtree(out_dir)
        os.makedirs(out_dir)
        out = subprocess.run([javac, '--release', str(MIN_JAVA), '-nowarn', '-encoding', 'UTF-8',
                              '-cp', os.path.join(lib, '*'), '-d', out_dir] + paths,
                             capture_output=True, text=True, errors='replace')
        if out.returncode != 0:
            raise ReasonerError('the bridge of %s does not compile:\n%s' % (name, out.stderr[-3000:]))
        _mark(stamp, digest)
    return out_dir


MARK = '@@'


class Bridge:
    """A Java process that stays: one bridge of `java/` in its serve mode.

    The bridge reads its ontology when it starts, and then prints one line
    that starts with `@@` and holds a JSON object: it is ready. After that it
    reads one line per pass from its standard input, and answers each with
    one such line. `ask` sends a line and returns the answer. When the answer
    does not come in time, the process is stopped, and `alive` is False.
    """

    def __init__(self, name, sources, main, args, jvm=(), timeout=None):
        self.name = name
        out_dir = classes(name, sources)
        java, _javac = jdk()
        cp = os.pathsep.join([out_dir, os.path.join(libraries(name), '*')])
        self._err = tempfile.TemporaryFile()
        self._proc = subprocess.Popen([java] + list(jvm) + ['-cp', cp, main] + [str(a) for a in args],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._err,
                                      text=True, encoding='utf-8', errors='replace', bufsize=1)
        self._lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        #: What the bridge said when it was ready: its times and its counts.
        self.ready = self._answer(timeout)

    def _read(self):
        for line in self._proc.stdout:
            if line.startswith(MARK):
                self._lines.put(line[len(MARK):])
        self._lines.put(None)

    def _errors(self):
        try:
            self._err.seek(0)
            return self._err.read().decode('utf-8', 'replace')[-3000:]
        except (OSError, ValueError):
            return ''

    def _answer(self, timeout):
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            self.stop()
            raise ReasonerTimeout('%s did not finish in %s seconds' % (self.name, timeout))
        if line is None:
            code = self._proc.wait()
            raise ReasonerError('%s stopped (exit %s):\n%s' % (self.name, code, self._errors()))
        info = json.loads(line)
        if 'error' in info:
            raise ReasonerError('%s failed: %s' % (self.name, info['error']))
        return info

    @property
    def alive(self):
        return self._proc.poll() is None

    def ask(self, *fields, timeout=None):
        """Send one line of fields, with a tab between them, and return the
        JSON object of the answer. `ms` in it is the wait for the answer."""
        if not self.alive:
            raise ReasonerError('%s stopped:\n%s' % (self.name, self._errors()))
        t0 = time.perf_counter()
        try:
            self._proc.stdin.write('\t'.join(str(f) for f in fields) + '\n')
            self._proc.stdin.flush()
        except OSError as e:
            raise ReasonerError('%s stopped (%s):\n%s' % (self.name, e, self._errors()))
        info = self._answer(timeout)
        info['ms'] = round((time.perf_counter() - t0) * 1000, 1)
        return info

    def _kill(self):
        """Stop the process and every process that it started. On Windows
        the `java` of the PATH can be a launcher that starts the JVM as a
        child. A kill of the launcher alone leaves the JVM at work, and the
        JVM keeps the pipe open, so the close of the pipe waits for it."""
        if os.name == 'nt':
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(self._proc.pid)], capture_output=True)
        if self._proc.poll() is None:
            self._proc.kill()

    def stop(self):
        """Stop the process."""
        if self.alive:
            self._kill()
        try:
            self._proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pass
        for stream in (self._proc.stdin, self._proc.stdout, self._err):
            try:
                stream.close()
            except OSError:
                pass

    def close(self):
        """Ask the bridge to end, and stop it when it does not."""
        if self.alive:
            try:
                self._proc.stdin.write('quit\n')
                self._proc.stdin.flush()
                self._proc.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                pass
        self.stop()


def heap(memory):
    """The JVM flag of a heap limit, for example of '8g', or none. The heap
    grows as the process needs it, up to the limit."""
    return ['-Xmx' + str(memory)] if memory else []
