"""Draw the call flow of the package from its source: python ui/build_callflow.py

Writes docs/callflow.html, one file without dependencies: every function in the order it is called, with its conditions,
loops, aborts and calls into PowerFactory. Run it again after a change of the code. Nothing is imported or executed.
"""
import ast
import json
import pathlib
import re
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'outage-assessment'
PACKAGE = SOURCE / 'outage_assessment'
TEMPLATE = pathlib.Path(__file__).with_name('callflow_template.html')
MEANINGS = pathlib.Path(__file__).with_name('callflow_io.json')      # inputs, outputs, effects of the main functions
OUTPUT = ROOT / 'docs' / 'callflow.html'
START = 'start_outage_assessment'

# Calls the source does not name: (caller, called expression) -> function.
INDIRECT = {
    (START + '.start', 'entry.main'): 'app.main.main',
    (START + '.start', 'entry.exit_code'): 'app.main.exit_code',
    (START + '.start', 'environment.active_runtime'): 'runtime.environment.active_runtime',
}
# Every place that starts a second process: what runs there, which Python starts it and which Python runs it.
# The build fails when a Popen is missing here or an entry no longer matches the code.
STARTED_BY = 'Python in PowerFactory (PowerFactory.exe)'
PROCESSES = {
    ('runtime.environment.RuntimeSetup.start', 'subprocess.Popen'): {
        'f': 'runtime.environment.install_runtime', 'name': 'venv einrichten', 'by': STARTED_BY,
        'python': 'python.exe der Installation (sys.base_prefix oder PYTHON_EXECUTABLE)',
        'short': 'Installations-Python',
        'when': 'nur wenn Pakete fehlen; mit EXTERNAL_PROCESSES schon beim Start, neben Fallmanager und Berechnung',
        'data': 'Zielordner und Python-Kennung als Argumente; Ausgabe in runtime\\setup-*.log; pip läuft darin mit dem '
                'python.exe der venv',
        'wait': 'load_qt wartet auf PyQt6, Flow estimate auf NumPy und SciPy, beides nur wenn es sonst fehlt'},
    ('n1.worker.N1Calculation.__init__', 'subprocess.Popen'): {
        'f': 'n1.worker.n1_worker_main', 'name': 'n-1 vergleichen', 'by': STARTED_BY,
        'python': 'python.exe der venv; solange sie nicht fertig ist, das der Installation',
        'short': 'venv-Python',
        'when': 'nur mit EXTERNAL_PROCESSES, je Planungsfall; PowerFactory liest währenddessen den nächsten Fall',
        'data': 'Auftrag und Ergebnis als pickle über stdin und stdout',
        'wait': 'PendingCase.result() holt das Ergebnis; scheitert der Prozess, rechnet PowerFactory selbst'},
    ('html_report.launch.start_html_report', 'subprocess.Popen'): {
        'f': 'html_report.make_report.main', 'name': 'HTML-Bericht schreiben', 'by': STARTED_BY,
        'python': 'python.exe der venv; solange sie nicht fertig ist, das der Installation',
        'short': 'venv-Python',
        'when': 'nur mit EXTERNAL_PROCESSES, nach dem Veröffentlichen, wenn im Fallmanager angekreuzt',
        'data': 'Tabellen als JSON unter OutageAssessment\\reports im Benutzerordner',
        'wait': 'niemand; der Prozess läuft auch nach dem Ende des Laufs weiter'},
}
# Functions that run only for some choices in the case manager, for the highlighting in the page. Every entry of a list
# must hold; 'a|b' is one of both, '!a' is not ticked. 'kept' stands for evaluating earlier results again, which no
# choice of a calculation includes. The build fails when a function here no longer exists.
N0, N1, BOTH = ['n0'], ['n1|prime'], ['n1', 'prime']
CHOICES = {
    'qds.recording.ensure_default_variables': N0,
    'qds.recording.enable_parallel_computation': N0,
    'qds.period.set_qds_step': N0,
    'qds.period.set_qds_span': N0,
    'qds.run_size.check_run_size': N0,
    'qds.run._calculate_reference': N0,
    'qds.run._calculate_case': N0,
    'qds.evaluate.evaluate_runs': N0,
    'n1.describe.n1_only_grid': ['!n0', 'n1|prime'],
    'core.cases.n0_skipped_case': ['!n0'],
    'n1.run.calculate_n1': N1,
    'n1.run.evaluate_n1': N1,
    'n1.calculate.calculate_n1_case.reference_sweep': ['n1'],
    'n1.calculate.calculate_n1_case.scenario_sweep': ['prime'],
    'n1.sweep._set_screening': ['n1|prime', 'P'],
    'n1.sweep._screen_base_loading': ['n1|prime', 'P'],
    'n1.screening.calculate_screened_out': ['prime', 'P'],
    'n1.screening.screen_n1_e': ['n1|prime', 'E'],
    'runtime.environment.wait_for_numerical_packages': ['n1|prime', 'E'],
    'n1.screening._case_targets': BOTH + ['only'],
    'html_report.launch.target_folder': ['html'],
    'html_report.launch.start_html_report': ['html'],
    'app.kept_runs.kept_runs': ['kept'],
}
# Text, log and settings helpers: hidden until asked for, like every function called from many places.
HELPER_MODULES = ('values', 'runtime.logger', 'runtime.stats', 'runtime.errors', 'settings', 'version', 'contract', 'gui.texts',
                  'gui.theme')
NEVER_HELPER = ('settings.activate_settings', 'settings.reset_settings', 'runtime.logger.log_run_summary',
                'runtime.logger.log_failure')
HELPER_CALLERS = 12
# The class behind a name that is passed around rather than created where it is used.
RECEIVERS = {'guard': 'pf.restore.StateGuard', 'logger': 'runtime.logger.RunLogger', 'RUN_STATS': 'runtime.stats.RunStats',
             'editor': 'gui.editor.CaseEditor', 'result_objects': 'qds.store.ResultStore'}
# PowerFactory calls that calculate or change something; the others only read.
WRITING = ('Execute', 'CreateObject', 'AddCopy', 'Delete', 'SetAttribute', 'SetValue', 'CreateTable', 'CreateField', 'Reset',
           'SetObjs', 'SetTime', 'SetDate', 'Activate', 'Deactivate', 'PasteCopy', 'WriteChangesToDb', 'AddVar', 'AddVars',
           'ClearVars')
OTHER_METHODS = ('GlobalMemoryStatusEx', 'NamedTemporaryFile')      # of Windows and Python, not of PowerFactory
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


class Module:
    def __init__(self, path, name, package):
        self.name, self.package = name, package
        self.path = path.relative_to(ROOT).as_posix()
        self.text = path.read_text(encoding='utf-8')
        self.tree = ast.parse(self.text)
        self.lines = self.text.splitlines()
        self.names = {}             # name in this module -> dotted name inside the package


def read_modules():
    modules = {START: Module(SOURCE / (START + '.py'), START, '')}
    for path in sorted(PACKAGE.rglob('*.py')):
        parts = path.relative_to(PACKAGE).with_suffix('').parts
        is_package = parts[-1] == '__init__'
        name = '.'.join(parts[:-1] if is_package else parts)
        modules[name] = Module(path, name, name if is_package else '.'.join(parts[:-1]))
    return modules


def collect(modules):
    """{id: (module, node, class name or None)} of every function and class, and the imports of each module."""
    found = {}

    def visit(module, body, prefix, owner):
        for node in body:
            if isinstance(node, FUNCTIONS + (ast.ClassDef,)):
                key = prefix + '.' + node.name
                found[key] = (module, node, owner)
                visit(module, node.body, key, key if isinstance(node, ast.ClassDef) else owner)
            else:
                for field in ('body', 'orelse', 'finalbody'):
                    visit(module, getattr(node, field, None) or [], prefix, owner)
                for handler in getattr(node, 'handlers', None) or []:
                    visit(module, handler.body, prefix, owner)
    for module in modules.values():
        visit(module, module.tree.body, module.name, None)
        for node in ast.walk(module.tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                base = module.package.split('.') if module.package else []
                base = base[:len(base) - node.level + 1] + (node.module.split('.') if node.module else [])
                for alias in node.names:
                    module.names[alias.asname or alias.name] = '.'.join(base + [alias.name])
    return found


class Flow:
    """The body of one function as a list of steps, in the order Python runs them."""

    def __init__(self, key, module, node, owner, found):
        self.key, self.module, self.owner, self.found = key, module, owner, found
        self.kinds = {}             # local variable -> class of the package
        for item in ast.walk(node):
            pairs = []
            if isinstance(item, ast.Assign) and len(item.targets) == 1:
                pairs = [(item.targets[0], item.value)]
            elif isinstance(item, ast.withitem) and item.optional_vars is not None:
                pairs = [(item.optional_vars, item.context_expr)]
            for target, value in pairs:
                if isinstance(target, ast.Name) and isinstance(value, ast.Call):
                    made = self.resolve(value.func)
                    if made and isinstance(found[made][1], ast.ClassDef):
                        self.kinds[target.id] = made
        self.aliases = {}           # local name -> PowerFactory method it stands for (set_value = report.SetValue)
        for item in ast.walk(node):
            if isinstance(item, ast.Assign) and len(item.targets) == 1:
                pair = isinstance(item.targets[0], ast.Tuple) and isinstance(item.value, ast.Tuple)
                for target, value in zip(item.targets[0].elts, item.value.elts) if pair else [(item.targets[0], item.value)]:
                    if isinstance(target, ast.Name) and isinstance(value, ast.Attribute) and value.attr[0].isupper() \
                            and not value.attr.isupper():
                        self.aliases[target.id] = value
        self.targets = {}
        self.steps = self.block(node.body)

    def resolve(self, node):
        """The package function or class an expression names, or None."""
        if isinstance(node, ast.Name):
            scope = self.key
            while scope and scope != self.module.name:
                if scope + '.' + node.id in self.found and not isinstance(self.found.get(scope, (0, 0))[1], ast.ClassDef):
                    return scope + '.' + node.id
                scope = scope.rpartition('.')[0]
            for name in (self.module.names.get(node.id), self.module.name + '.' + node.id):
                if name in self.found:
                    return name
        elif isinstance(node, ast.Attribute) and isinstance(node.value, (ast.Name, ast.Attribute)):
            base = node.value.id if isinstance(node.value, ast.Name) else node.value.attr
            owner = self.owner if base == 'self' else self.kinds.get(base) or RECEIVERS.get(base) or self.module.names.get(base)
            if owner and owner + '.' + node.attr in self.found:
                return owner + '.' + node.attr
        return None

    def text(self, node):
        return re.sub(r'\s+', ' ', ast.unparse(node))

    def inputs(self, node, called):
        """[[parameter, value at this place]] of a call."""
        names = []
        if called:
            target = self.found[called][1]
            if isinstance(target, ast.ClassDef):
                target = next((item for item in target.body if isinstance(item, FUNCTIONS) and item.name == '__init__'), None)
            if target is not None:
                names = [item.arg for item in target.args.posonlyargs + target.args.args if item.arg != 'self']
        given = [[names[index] if index < len(names) and not isinstance(value, ast.Starred) else '', self.text(value)[:160]]
                 for index, value in enumerate(node.args)]
        return given + [[item.arg or '**', self.text(item.value)[:160]] for item in node.keywords]

    def api_method(self, node):
        """The method of a PowerFactory object that is called; its names start with a capital, as those of Qt do."""
        if self.module.name.startswith('gui'):
            return None
        node = self.aliases.get(node.id) if isinstance(node, ast.Name) else node
        return node if isinstance(node, ast.Attribute) and node.attr[0].isupper() and node.attr not in OTHER_METHODS else None

    def calls(self, node):
        """The calls inside an expression, arguments first."""
        steps = []
        if node is None or isinstance(node, FUNCTIONS + (ast.ClassDef,)):
            return steps
        if not isinstance(node, ast.Call):
            for child in ast.iter_child_nodes(node):
                steps += self.calls(child)
            return steps
        written = self.text(node.func)
        if written == 'logger.step':
            return [{'k': 'step', 'n': '{} · {}'.format(*(self.text(item).strip('\'"') for item in node.args[:2])),
                     'l': node.lineno}]
        passed = []
        for child in [node.func] + list(node.args) + [item.value for item in node.keywords]:
            steps += self.calls(child)
            named = self.resolve(child) if child is not node.func else None
            if named and isinstance(self.found[named][1], FUNCTIONS):
                passed.append({'k': 'call', 'f': named, 'l': node.lineno, 'c': 1})
        called = self.resolve(node.func)
        indirect = INDIRECT.get((self.key, written))
        process = PROCESSES.get((self.key, written))
        if written.endswith('Popen') and not process:
            raise SystemExit('{} line {}: this process start is missing in PROCESSES'.format(self.key, node.lineno))
        if called:
            steps.append({'k': 'call', 'f': called, 'l': node.lineno, 'i': self.inputs(node, called)})
        elif process:
            steps.append({'k': 'call', 'f': process['f'], 'l': node.lineno, 'i': self.inputs(node, None),
                          'bg': list(PROCESSES).index((self.key, written))})
        elif indirect:
            steps.append({'k': 'call', 'f': indirect, 'l': node.lineno, 'i': self.inputs(node, None)})
        elif self.api_method(node.func) is not None:
            method = self.api_method(node.func)
            steps.append({'k': 'pf', 'n': self.text(method) + '()', 'l': node.lineno, 'i': self.inputs(node, None),
                          'w': int(method.attr in WRITING)})
        if node in self.targets and steps and steps[-1]['k'] in ('call', 'pf'):
            steps[-1]['o'] = self.targets[node]
        return steps + passed

    def block(self, body):
        steps = []
        for node in body:
            steps += self.statement(node)
        return steps

    def statement(self, node):
        if isinstance(node, FUNCTIONS + (ast.ClassDef, ast.Import, ast.ImportFrom)):
            return []
        if isinstance(node, ast.Assign):
            self.targets[node.value] = ', '.join(self.text(item) for item in node.targets).strip('()')
        if isinstance(node, (ast.With, ast.AsyncWith)):
            self.targets.update({item.context_expr: self.text(item.optional_vars) for item in node.items if item.optional_vars})
        if isinstance(node, ast.If):
            yes, no = self.block(node.body), self.block(node.orelse)
            return self.calls(node.test) + (
                [{'k': 'if', 'n': self.text(node.test), 'l': node.lineno, 'y': yes, 'e': no}] if yes or no else [])
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            head, name = (node.test, 'while ' + self.text(node.test)) if isinstance(node, ast.While) else (
                node.iter, 'for {} in {}'.format(self.text(node.target), self.text(node.iter)))
            inside = self.block(node.body)
            return self.calls(head) + ([{'k': 'loop', 'n': name, 'l': node.lineno, 'y': inside}] if inside else []) + \
                self.block(node.orelse)
        if isinstance(node, (ast.With, ast.AsyncWith)):
            return [step for item in node.items for step in self.calls(item.context_expr)] + self.block(node.body)
        if isinstance(node, ast.Try):
            steps = self.block(node.body)
            for handler in node.handlers:
                inside = self.block(handler.body)
                if inside:
                    steps.append({'k': 'except', 'n': 'except ' + (self.text(handler.type) if handler.type else ''),
                                  'l': handler.lineno, 'y': inside})
            steps += self.block(node.orelse)
            last = self.block(node.finalbody)
            return steps + ([{'k': 'finally', 'n': 'finally (läuft immer)', 'l': node.finalbody[0].lineno, 'y': last}] if last else [])
        if isinstance(node, ast.Raise):
            raised = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
            return [step for step in self.calls(node.exc) if not (step['k'] == 'call' and step['f'].startswith('runtime.errors.'))] + [
                {'k': 'raise', 'n': 'raise ' + (self.text(raised) if raised is not None else '(weiterreichen)'), 'l': node.lineno,
                 't': self.text(node)[:600]}]
        if isinstance(node, ast.Return):
            value = self.text(node.value) if node.value is not None else ''
            return self.calls(node.value) + [{'k': 'return', 'n': 'return ' + (value if len(value) < 40 else '…'),
                                              'l': node.lineno, 't': 'return ' + value[:600]}]
        if isinstance(node, (ast.Continue, ast.Break)):
            return [{'k': 'return', 'n': type(node).__name__.lower(), 'l': node.lineno}]
        return self.calls(node)


def own_nodes(node):
    """Every node of a function without those of the functions defined inside it."""
    for child in ast.iter_child_nodes(node):
        if not isinstance(child, FUNCTIONS + (ast.ClassDef, ast.Lambda)):
            yield child
            yield from own_nodes(child)


def outputs(flow, node):
    """What a function gives back: the distinct expressions of its returns."""
    texts = [('yield ' if isinstance(item, ast.Yield) else '') + flow.text(item.value) for item in own_nodes(node)
             if isinstance(item, (ast.Return, ast.Yield)) and item.value is not None]
    return [text[:400] for text in dict.fromkeys(texts)]


def settings_written(flow, node):
    """The attributes of PowerFactory objects a function writes itself."""
    found = []
    for item in own_nodes(node):
        if isinstance(item, ast.Call) and len(item.args) >= 3 and flow.resolve(item.func) in (
                'pf.restore.StateGuard.set', 'pf.objects._set_scalar_attribute'):
            found.append('{}.{} = {}'.format(*(flow.text(value)[:120] for value in item.args[:3])))
    return list(dict.fromkeys(found))


def called_by(steps):
    for step in steps:
        if step['k'] == 'call':
            yield step['f']
        for branch in ('y', 'e'):
            yield from called_by(step.get(branch) or ())


def started(steps):
    """The indexes in PROCESSES of the processes these steps start themselves."""
    for step in steps:
        if 'bg' in step:
            yield step['bg']
        for branch in ('y', 'e'):
            yield from started(step.get(branch) or ())


def build():
    modules = read_modules()
    found = collect(modules)
    functions, callers = {}, Counter()
    meanings = json.loads(MEANINGS.read_text(encoding='utf-8'))
    unknown = set(meanings) - set(found)
    if unknown:
        raise SystemExit('callflow_io.json describes functions that do not exist: ' + ', '.join(sorted(unknown)))
    for key, (module, node, owner) in found.items():
        if key.endswith('.__init__') and isinstance(found.get(key[:-9], (0, 0))[1], ast.ClassDef):
            continue                # shown as its class
        is_class = isinstance(node, ast.ClassDef)
        body = next((item for item in node.body if isinstance(item, FUNCTIONS) and item.name == '__init__'), None) if is_class else node
        flow = Flow(key + '.__init__' if is_class else key, module, body, key if is_class else owner, found) if body else None
        steps = flow.steps if flow else []
        if steps and steps[-1]['k'] == 'return' and not is_class:
            steps = steps[:-1]      # the end of the function; only an early return changes the flow
        callers.update(set(called_by(steps)) - {key})
        first = min([node.lineno] + [item.lineno for item in node.decorator_list])
        functions[key] = {
            'm': module.name, 'p': module.path, 'l': node.lineno, 'd': ast.get_docstring(node) or '', 'cls': int(is_class),
            'a': '' if is_class else ast.unparse(node.args), 's': steps,
            'r': outputs(flow, body) if flow and not is_class else [], 'w': settings_written(flow, body) if flow else [],
            'src': '\n'.join(module.lines[first - 1:node.end_lineno])}
    processes = []
    for index, ((caller, _written), process) in enumerate(PROCESSES.items()):
        owner = caller[:-len('.__init__')] if caller.endswith('.__init__') else caller
        steps = functions.get(owner, {}).get('s', [])
        if process['f'] not in functions or index not in set(started(steps)):
            raise SystemExit('PROCESSES no longer matches the code: {} -> {}'.format(caller, process['f']))
        processes.append(dict(process, caller=owner))
    missing = set(CHOICES) - set(functions)
    if missing:
        raise SystemExit('CHOICES names functions that do not exist: ' + ', '.join(sorted(missing)))
    for key, wanted in CHOICES.items():
        functions[key]['ch'] = wanted
    for key, entry in functions.items():
        if key not in NEVER_HELPER and (entry['m'] in HELPER_MODULES or callers[key] >= HELPER_CALLERS):
            entry['h'] = 1
        if key in meanings:
            entry['io'] = meanings[key]
    version = re.search(r"PUBLISHER_VERSION = '([^']+)'", modules['version'].text).group(1)
    data = {'version': version, 'start': START + '.start', 'functions': functions, 'processes': processes}
    page = TEMPLATE.read_text(encoding='utf-8').replace(
        '__DATA__', json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/'))
    OUTPUT.write_text(page, encoding='utf-8')
    return data


if __name__ == '__main__':
    result = build()
    print('{}: {} functions and classes'.format(OUTPUT.relative_to(ROOT), len(result['functions'])))
