"""PowerFactory benchmark (ComPython): runs the calculations of the active study case repeatedly and times them.

It executes the command objects as they are configured and changes no network data and no calculation setting.
Before every execution it calls Application.ResetCalculation(), so that each one starts without earlier results.
A calculation writes its results as it does from the GUI (quasi-dynamic simulation, contingency analysis and
simulation overwrite their result objects), so use a copy of the project if those results matter.

All files (pf.json, probe.json, results_*.json, timings.csv) go into a new sub-folder of the chosen folder,
or into the folder of a monitor recording running there.

Start Monitor-PowerFactory.ps1 first: this script then writes its begin/end markers into that recording.
Set PROBE = True to only document what this PowerFactory offers (nothing is calculated).
"""
import csv
import ctypes
import fnmatch
import hashlib
import json
import os
import platform
import sys
import time
from datetime import datetime
from pathlib import Path

VERSION = '2.0'

# ---- settings -------------------------------------------------------------
CALCULATIONS = ['ldf', 'shc', 'n1', 'qds', 'sim']   # also: 'opf'. N-2 = a contingency analysis you set up for N-2
REPEATS = 5                  # measured repetitions per calculation and processor count
WARMUP = True                # one unmeasured ('cold') execution first; False: the first one is kept and marked cold
MAX_SECONDS = 3600           # per calculation and processor count: no further repetition once this would be exceeded
MIN_SECONDS = 10             # a repetition executes a short calculation as often as fits into this time
MAX_EXECUTIONS = 10000
AFFINITY = []                # e.g. [1, 2, 4, 8]: repeat with PowerFactory restricted to that many processors
RESET_BEFORE_EACH = True     # Application.ResetCalculation() before every execution (not timed)
PROBE = False                # only write probe.json (versions, settings, processes); no calculation
MAX_VALUES = 20000           # result values kept for the comparison between repetitions
TOLERANCE_ABS = 1e-4         # results count as equal when |a-b| <= TOLERANCE_ABS + TOLERANCE_REL * |a|
TOLERANCE_REL = 1e-6
PROCESS_PATTERNS = ['powerfactory*', 'pfworker*']
CHOOSE_FOLDER = True         # ask for the output folder when the script starts
OUTPUT_ROOT = Path.home() / 'PFPerf'   # preselected in that dialog; used without asking if CHOOSE_FOLDER = False
# ----------------------------------------------------------------------------

# name -> (command classes; all but the last one are the initialisation)
COMMANDS = {'ldf': ['ComLdf'], 'shc': ['ComShc'], 'n1': ['ComSimoutage'], 'qds': ['ComStatsim'],
            'sim': ['ComInc', 'ComSim'], 'opf': ['ComOpf']}
# What is read back after a repetition: element class -> variable
ELEMENT_RESULTS = {'ldf': [('ElmTerm', 'm:u'), ('ElmLne', 'c:loading'), ('ElmTr2', 'c:loading')],
                   'opf': [('ElmTerm', 'm:u'), ('ElmLne', 'c:loading'), ('ElmTr2', 'c:loading')],
                   'shc': [('ElmTerm', 'm:Ikss')]}
NOT_CONVERGED_FLAGS = {'qds': 'b:noconv', 'n1': 'b:inoconv'}
# Read when PowerFactory gives no attribute catalogue.
SETTINGS = ['iopt_net', 'iopt_at', 'iopt_asht', 'iopt_lim', 'iopt_pq', 'iopt_method', 'iopt_init', 'iopt_sim',
            'iopt_Linear', 'iopt_mde', 'iec_pub', 'iopt_allbus', 'calcPeriod', 'stepSize', 'stepUnit', 'startTime',
            'endTime', 'dtgrd', 'tstop', 'iEnableParal', 'iopt_parallel', 'errlf', 'errsm']
ELEMENT_CLASSES = ['ElmTerm', 'ElmLne', 'ElmTr2', 'ElmTr3', 'ElmSym', 'ElmGenstat', 'ElmLod', 'ElmCoup', 'ElmShnt']
TIMING_HEADER = ['calculation', 'processors', 'kind', 'requested', 'affinity_verified', 'repeat', 'state', 'status',
                 'converged', 'equivalent', 'max_deviation', 'init_s', 'calc_s', 'output_s', 'total_s', 'executions',
                 'start_epoch', 'end_epoch', 'signature', 'message']


# ---- processes and affinity (Windows) ---------------------------------------
class WindowsProcesses:
    """Process list and affinity through kernel32. `available` is False on other systems."""

    def __init__(self):
        try:
            self.k = ctypes.windll.kernel32
        except AttributeError:
            self.k = None
        self.available = self.k is not None
        if self.available:
            self.k.OpenProcess.restype = ctypes.c_void_p
            self.k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p

    def list(self):
        """[(pid, parent pid, executable name)]"""
        class Entry(ctypes.Structure):
            _fields_ = [('size', ctypes.c_uint32), ('usage', ctypes.c_uint32), ('pid', ctypes.c_uint32),
                        ('heap', ctypes.c_size_t), ('module', ctypes.c_uint32), ('threads', ctypes.c_uint32),
                        ('parent', ctypes.c_uint32), ('priority', ctypes.c_long), ('flags', ctypes.c_uint32),
                        ('name', ctypes.c_wchar * 260)]

        snapshot = ctypes.c_void_p(self.k.CreateToolhelp32Snapshot(2, 0))
        found, entry = [], Entry()
        entry.size = ctypes.sizeof(Entry)
        try:
            more = self.k.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                found.append((entry.pid, entry.parent, entry.name))
                more = self.k.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            self.k.CloseHandle(snapshot)
        return found

    def _with(self, pid, access, action):
        handle = self.k.OpenProcess(access, False, pid)
        if not handle:
            return None
        handle = ctypes.c_void_p(handle)
        try:
            return action(handle)
        finally:
            self.k.CloseHandle(handle)

    def get_affinity(self, pid):
        """(process mask, system mask) or None. Valid within one processor group (up to 64 processors)."""
        def read(handle):
            mine, system = ctypes.c_size_t(), ctypes.c_size_t()
            if not self.k.GetProcessAffinityMask(handle, ctypes.byref(mine), ctypes.byref(system)):
                return None
            return mine.value, system.value

        return self._with(pid, 0x1000, read)

    def set_affinity(self, pid, mask):
        return bool(self._with(pid, 0x1200, lambda h: self.k.SetProcessAffinityMask(h, ctypes.c_size_t(mask))))


def bits(mask):
    return bin(mask).count('1')


def relevant_processes(processes, own):
    """(own process and all its descendants, other processes that look like PowerFactory) as {pid: name}."""
    table = processes.list()
    names = {pid: name for pid, _, name in table}
    family = {own}
    grew = True
    while grew:
        grew = False
        for pid, parent, _ in table:
            if parent in family and pid not in family:
                family.add(pid)
                grew = True
    others = {pid: name for pid, name in names.items() if pid not in family
              and any(fnmatch.fnmatch(name.lower(), pattern) for pattern in PROCESS_PATTERNS)}
    return {pid: names.get(pid, '?') for pid in family}, others


def affinity_state(processes, own):
    """What the relevant processes may use now: [{'pid', 'name', 'own', 'processors', 'mask'}]."""
    family, others = relevant_processes(processes, own)
    state = []
    for pid, name, mine in [(p, n, True) for p, n in family.items()] + [(p, n, False) for p, n in others.items()]:
        masks = processes.get_affinity(pid)
        state.append({'pid': pid, 'name': name, 'own': mine, 'mask': masks[0] if masks else None,
                      'processors': bits(masks[0]) if masks else None})
    return state


def restrict(processes, own, count, originals):
    """Restrict this process and its children to `count` processors. Other processes are never changed."""
    masks = processes.get_affinity(own)
    if not masks:
        return False
    allowed = [bit for bit in range(64) if masks[1] >> bit & 1]
    if count > len(allowed):
        return False
    target = sum(1 << bit for bit in allowed[:count])
    for pid in relevant_processes(processes, own)[0]:
        before = processes.get_affinity(pid)
        if before and processes.set_affinity(pid, target):
            originals.setdefault(pid, before[0])
    return True


def verified(states, requested):
    """'yes' only if every PowerFactory process seen before and after used exactly the requested processors."""
    seen = [p for state in states for p in state]
    if not seen:
        return 'unknown'
    if any(p['processors'] is None for p in seen):
        return 'unknown'
    return 'yes' if all(p['processors'] == requested for p in seen) else 'no'


# ---- PowerFactory -----------------------------------------------------------
def scalar(value):
    return value if isinstance(value, (bool, int, float, str)) else None


def read(obj, attribute):
    try:
        return scalar(obj.GetAttribute(attribute))
    except Exception:
        return None


def call(obj, method, *args):
    try:
        return getattr(obj, method)(*args)
    except Exception:
        return None


def full_name(obj):
    return call(obj, 'GetFullName') or getattr(obj, 'loc_name', '?')


def attribute_names(app, class_name):
    """Input attributes of a class from PowerFactory's catalogue; [] when this version has none."""
    try:
        catalogue = json.loads(app.GetAvailableAttributesAsJson(class_name, '', 1, 'e', 'description'))
        return sorted({str(a['name']).split(':')[-1] for a in catalogue.get('attributes') or [] if a.get('name')})
    except Exception:
        return []


def document(app, obj):
    """(scalar input settings, object references as names) of one object."""
    settings, references = {}, {}
    names = attribute_names(app, call(obj, 'GetClassName') or '') or SETTINGS
    for name in names:
        try:
            value = obj.GetAttribute(name)
        except Exception:
            continue
        if scalar(value) is not None:
            settings[name] = value
        elif hasattr(value, 'GetClassName'):
            references[name] = full_name(value)
    return settings, references


def file_version():
    """Path and version of the program this script runs in (PowerFactory.exe for a ComPython)."""
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        ctypes.windll.kernel32.GetModuleFileNameW(None, buffer, 1024)
        path = buffer.value
        api = ctypes.windll.version
        size = api.GetFileVersionInfoSizeW(path, None)
        data = ctypes.create_string_buffer(size)
        api.GetFileVersionInfoW(path, 0, size, data)
        pointer, length = ctypes.c_void_p(), ctypes.c_uint()
        api.VerQueryValueW(data, '\\', ctypes.byref(pointer), ctypes.byref(length))
        words = ctypes.cast(pointer, ctypes.POINTER(ctypes.c_uint32))
        high, low = words[2], words[3]
        return path, '{}.{}.{}.{}'.format(high >> 16, high & 0xffff, low >> 16, low & 0xffff)
    except (AttributeError, OSError, ValueError):
        return sys.executable, None


def parallel_settings(app):
    """The existing Parallel Computing Manager and the user's process count; nothing is created or changed."""
    info = {'manager': None, 'workers_configured': None, 'user_processes': None}
    try:
        managers = list(app.GetUserManager().GetParent().GetContents('*.SetParalman', 1) or [])
        if len(managers) == 1:
            info['manager'] = document(app, managers[0])[0]
            info['workers_configured'] = scalar(call(managers[0], 'GetNumSlave'))
    except Exception:
        pass
    try:
        info['user_processes'] = scalar(app.GetUserSettings().GetNumProcesses())
    except Exception:
        pass
    return info


def environment(app, case, commands):
    """Everything that has to be equal for two timings to be comparable, plus documentation."""
    path, version = file_version()
    info = {'script_version': VERSION, 'python': platform.python_version(), 'os': platform.platform(),
            'logical': os.cpu_count(), 'processor': platform.processor(), 'program': path,
            'powerfactory_version': version, 'interface_version': scalar(call(app, 'GetInterfaceVersion')),
            'study_case': case.loc_name, 'project': None, 'scenario': None, 'variations': [], 'elements': {},
            'study_time': None, 'settings': {}, 'references': {}, 'parallel': parallel_settings(app)}
    project = call(app, 'GetActiveProject')
    info['project'] = getattr(project, 'loc_name', None)
    scenario = call(app, 'GetActiveScenario')
    info['scenario'] = getattr(scenario, 'loc_name', None)
    info['variations'] = sorted(full_name(v) for v in call(app, 'GetActiveNetworkVariations') or [])
    info['elements'] = {kind: len(call(app, 'GetCalcRelevantObjects', '*.' + kind) or []) for kind in ELEMENT_CLASSES}
    clock = (call(case, 'GetContents', '*.SetTime') or [None])[0]
    if clock is not None:
        info['study_time'] = [read(clock, 'cDate'), read(clock, 'cTime')]
    for name, objects in commands.items():
        info['settings'][name], info['references'][name] = {}, {}
        for obj in objects:
            settings, references = document(app, obj)
            kind = obj.GetClassName()
            info['settings'][name][kind], info['references'][name][kind] = settings, references
    return info


def signature(info, name):
    """Short hash of model, version and input settings of one calculation."""
    keys = ('powerfactory_version', 'project', 'study_case', 'scenario', 'variations', 'elements', 'study_time')
    content = {k: info.get(k) for k in keys}
    content['settings'] = info['settings'].get(name)
    return hashlib.sha1(json.dumps(content, sort_keys=True, default=str).encode('utf-8')).hexdigest()[:12]


def cell(result, row, column):
    value = result.GetValue(row, column)
    if isinstance(value, (list, tuple)):
        code, value = value
        if code:
            return None
    return value


def result_files(name, commands):
    """The result objects a calculation wrote."""
    if name == 'qds':
        found = [commands[-1].GetAttribute('results')]
    elif name == 'sim':
        found = [commands[0].GetAttribute('p_resvar')]
    else:
        root = commands[-1].GetAttribute('p_rescnt')
        found = (list(call(root, 'GetContents', '*.ElmRes') or []) or [root]) if root is not None else []
    return [f for f in found if f is not None]


def read_results(app, name, commands):
    """(values {key: number}, converged) read back from the result of the last execution.

    converged: 'yes', 'partial' (some time steps or contingencies), or 'unknown' (no flag recorded).
    At most MAX_VALUES values are kept, spread evenly; the convergence flags are read completely.
    """
    values = {}
    if name in ELEMENT_RESULTS:
        wanted = []
        for kind, variable in ELEMENT_RESULTS[name]:
            elements = sorted(app.GetCalcRelevantObjects('*.' + kind), key=full_name)
            wanted.extend((element, variable) for element in elements)
        stride = max(1, len(wanted) // MAX_VALUES)
        for element, variable in wanted[::stride]:
            number = read(element, variable)
            if number is not None:
                values['{}|{}'.format(full_name(element), variable)] = number
        return values, 'yes'
    flag_name, flagged, flag_seen = NOT_CONVERGED_FLAGS.get(name), 0, False
    files = result_files(name, commands)
    per_file = max(1, MAX_VALUES // max(1, len(files)))
    for index, result in enumerate(files):
        result.Load()
        try:
            rows, columns = result.GetNumberOfRows(), result.GetNumberOfColumns()
            step = max(1, columns // max(1, int(per_file ** 0.5) or 1))
            picked_rows = range(0, rows, max(1, rows // max(1, per_file // max(1, columns // step))))
            for column in range(columns):
                variable = result.GetVariable(column)
                if flag_name and variable == flag_name:
                    flag_seen = True
                    flagged += sum(1 for row in range(rows) if cell(result, row, column) not in (0, None))
                if column % step:
                    continue
                key = '{}|{}|{}'.format(index, full_name(result.GetObject(column)), variable)
                for row in picked_rows:
                    number = cell(result, row, column)
                    if number is not None:
                        values['{}|{}'.format(key, row)] = number
        finally:
            result.Release()
    if flagged:
        return values, 'partial'
    return values, 'yes' if flag_seen else 'unknown'


def compare(reference, values):
    """(equivalent 'yes'/'no'/'unknown', largest absolute deviation)."""
    if not reference or not values:
        return 'unknown', None
    if set(reference) != set(values):
        return 'no', None
    worst, equal = 0.0, True
    for key, expected in reference.items():
        difference = abs(values[key] - expected)
        worst = max(worst, difference)
        if not difference <= TOLERANCE_ABS + TOLERANCE_REL * abs(expected):
            equal = False
    return 'yes' if equal else 'no', worst


class NotConverged(RuntimeError):
    pass


def execute(command):
    code = command.Execute()
    if code not in (0, None):
        message = '{} returned code {}'.format(command.GetClassName(), code)
        if command.GetClassName() == 'ComLdf' and code in (1, 2):
            raise NotConverged(message)
        raise RuntimeError(message)


def measure(app, commands, name, mark=lambda event, phase: None):
    """One repetition. Initialisation and calculation are seconds per execution.

    mark(event, phase) is called around the calculation ('') and around reading the results (':output').
    """
    out = {'init_s': None, 'calc_s': None, 'output_s': None, 'executions': 0, 'status': 'ok', 'converged': 'unknown',
           'message': '', 'values': {}}
    init = calc = 0.0
    mark('begin', '')
    try:
        while out['executions'] < MAX_EXECUTIONS:
            if RESET_BEFORE_EACH:
                app.ResetCalculation()
            started = time.perf_counter()
            for command in commands[:-1]:
                execute(command)
            middle = time.perf_counter()
            execute(commands[-1])
            init += middle - started
            calc += time.perf_counter() - middle
            out['executions'] += 1
            if init + calc >= MIN_SECONDS:
                break
    except NotConverged as exc:
        out.update(status='not_converged', converged='no', message=str(exc))
        return out
    except Exception as exc:
        out.update(status='error', message='{}: {}'.format(type(exc).__name__, exc))
        return out
    finally:
        mark('end', '')
    out['init_s'] = init / out['executions'] if len(commands) > 1 else None
    out['calc_s'] = calc / out['executions']
    mark('begin', ':output')
    started = time.perf_counter()
    try:
        out['values'], out['converged'] = read_results(app, name, commands)
        out['output_s'] = time.perf_counter() - started
    except Exception as exc:
        out['message'] = 'results not readable: {}: {}'.format(type(exc).__name__, exc)
    finally:
        mark('end', ':output')
    if out['converged'] == 'partial':
        out['status'] = 'partial'
    return out


# ---- recording --------------------------------------------------------------
def ask_folder(initial):
    """The folder chosen in a dialog; None when cancelled. `initial` when no dialog can be shown."""
    try:
        import tkinter
        from tkinter import filedialog
        window = tkinter.Tk()
    except Exception:
        return initial
    try:
        initial.mkdir(parents=True, exist_ok=True)
        window.withdraw()
        window.attributes('-topmost', True)
        chosen = filedialog.askdirectory(parent=window, initialdir=str(initial), title='Ausgabeordner für die Messung')
    finally:
        window.destroy()
    return Path(chosen) if chosen else None


def recording_folder(root):
    """The folder of a running monitor (current.txt and a recent heartbeat), else a new one."""
    pointer = root / 'current.txt'
    if pointer.is_file():
        folder = Path(pointer.read_text(encoding='utf-8-sig').strip())
        beat = folder / 'heartbeat.txt'
        if beat.is_file() and time.time() - beat.stat().st_mtime < 200:
            return folder, True
    folder = root / (datetime.now().strftime('%Y%m%d-%H%M%S') + '_pf')
    folder.mkdir(parents=True, exist_ok=True)
    return folder, False


def append(folder, name, header, row):
    path = folder / name
    new = not path.is_file() or path.stat().st_size == 0
    with open(path, 'a', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        if new:
            writer.writerow(header)
        writer.writerow(row)


def marker(folder, event, label):
    append(folder, 'markers.csv', ['epoch', 'event', 'label', 'source'], [time.time(), event, label, 'pf'])


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, default=str), encoding='utf-8')


def find_commands(app, case):
    commands = {}
    for name in CALCULATIONS:
        found = []
        for kind in COMMANDS[name]:
            objects = case.GetContents('*.' + kind)   # existing commands only: nothing is created
            if not objects:
                app.PrintPlain('{}: no {} in study case "{}", skipped.'.format(name, kind, case.loc_name))
                break
            found.append(objects[0])
        if len(found) == len(COMMANDS[name]):
            commands[name] = found
    return commands


def run_series(app, folder, processes, name, commands, count, info, originals):
    """Warm-up and repetitions of one calculation with one processor limit."""
    own = os.getpid()
    if count is not None and not (processes.available and restrict(processes, own, count, originals)):
        app.PrintError('{}: {} processors cannot be set here; this configuration is skipped.'.format(name, count))
        return
    spent, reference = 0.0, {}
    reference_file = folder / 'results_{}.json'.format(name)
    if reference_file.is_file():
        reference = json.loads(reference_file.read_text(encoding='utf-8'))
    repeats = ([0] if WARMUP else []) + list(range(1, REPEATS + 1))
    for repeat in repeats:
        cold = repeat == repeats[0]
        before = affinity_state(processes, own) if processes.available else []
        begin, clock = time.time(), time.perf_counter()
        label = name if count is None else '{}@{}'.format(name, count)

        def mark(event, phase, label=label, measured=bool(repeat)):
            if measured:
                marker(folder, event, label + phase)

        interrupted = None
        try:
            result = measure(app, commands, name, mark)
        except BaseException as exc:   # Ctrl+C / stop from outside: record it, then pass it on
            interrupted = exc
            result = {'init_s': None, 'calc_s': None, 'output_s': None, 'executions': 0, 'status': 'aborted',
                      'converged': 'unknown', 'message': type(exc).__name__, 'values': {}}
        total, end = time.perf_counter() - clock, time.time()
        spent += total
        states = [before, affinity_state(processes, own) if processes.available else []]
        own_state = [p for p in states[1] if p['pid'] == own]
        actual = own_state[0]['processors'] if own_state and own_state[0]['processors'] else None
        masks = processes.get_affinity(own) if processes.available else None
        limited = count is not None or bool(masks and masks[0] != masks[1])
        requested = count if count is not None else actual
        check = verified(states, requested) if requested else 'unknown'
        equivalent, deviation = compare(reference, result['values'])
        if not reference and result['status'] == 'ok' and result['values']:
            reference, equivalent, deviation = result['values'], 'yes', 0.0
            save_json(reference_file, reference)
        if repeat or result['status'] != 'ok':
            processors = count if count is not None else (actual or info['logical'])
            row = {'calculation': name, 'processors': processors, 'kind': 'affinity' if limited else 'vcpu',
                   'requested': count or '', 'affinity_verified': check, 'repeat': repeat,
                   'state': 'cold' if cold else 'warm', 'status': result['status'], 'converged': result['converged'],
                   'equivalent': equivalent, 'max_deviation': deviation, 'init_s': result['init_s'],
                   'calc_s': result['calc_s'], 'output_s': result['output_s'], 'total_s': total,
                   'executions': result['executions'], 'start_epoch': begin, 'end_epoch': end,
                   'signature': signature(info, name), 'message': result['message']}
            append(folder, 'timings.csv', TIMING_HEADER,
                   ['' if row[k] is None else row[k] for k in TIMING_HEADER])
        append(folder, 'affinity.csv', ['epoch', 'calculation', 'repeat', 'processes'],
               [end, name, repeat, json.dumps(states[1])])
        app.PrintPlain('{} [{} processors, affinity {}]: repetition {}/{}: {} {}'.format(
            name, requested or '?', check, repeat, REPEATS, result['status'],
            '' if result['calc_s'] is None else '{:.4f} s per execution'.format(result['calc_s'])))
        if interrupted is not None:
            raise interrupted
        if result['status'] in ('error', 'not_converged'):
            app.PrintError('{}: {} - further repetitions skipped.'.format(name, result['message']))
            return
        if repeat >= 1 and spent + total > MAX_SECONDS:
            app.PrintPlain('{}: time budget of {} s reached after {} repetition(s).'.format(name, MAX_SECONDS, repeat))
            return


def run(app, processes=None):
    processes = processes or WindowsProcesses()
    case = app.GetActiveStudyCase()
    if case is None:
        app.PrintError('Activate a study case first.')
        return None
    root = ask_folder(OUTPUT_ROOT) if CHOOSE_FOLDER else OUTPUT_ROOT
    if root is None:
        app.PrintPlain('No folder chosen; nothing was calculated.')
        return None
    folder, monitored = recording_folder(root)
    if not monitored and root != OUTPUT_ROOT and (OUTPUT_ROOT / 'current.txt').is_file():
        app.PrintPlain('Note: a monitor only counts when it was started with -OutputRoot "{}".'.format(root))
    app.PrintPlain('PF benchmark {}: writing to {} ({})'.format(
        VERSION, folder, 'the running monitor' if monitored else 'no monitor is running, timings only'))
    commands = find_commands(app, case)
    info = environment(app, case, commands)
    info['affinity_supported'] = processes.available
    info['warmup'], info['reset_before_each'] = WARMUP, RESET_BEFORE_EACH
    if PROBE:
        info['processes'] = affinity_state(processes, os.getpid()) if processes.available else []
        info['attribute_catalogue'] = {kind: len(attribute_names(app, kind))
                                       for objects in commands.values() for kind in (o.GetClassName() for o in objects)}
        save_json(folder / 'probe.json', info)
        app.PrintPlain('Probe written: {}'.format(folder / 'probe.json'))
        for key in ('powerfactory_version', 'interface_version', 'python', 'logical', 'parallel', 'elements',
                    'attribute_catalogue', 'processes'):
            app.PrintPlain('  {}: {}'.format(key, info.get(key)))
        return folder
    previous = folder / 'pf.json'
    if previous.is_file():
        earlier = json.loads(previous.read_text(encoding='utf-8'))
        changed = [n for n in commands if n in earlier.get('settings', {}) and signature(earlier, n) != signature(info, n)]
        if changed:
            app.PrintError('This recording already holds timings of another model or other settings ({}). Restart the '
                           'monitor and run again.'.format(', '.join(changed)))
            return None
    save_json(previous, info)
    originals = {}
    try:
        for name, objects in commands.items():
            for count in AFFINITY or [None]:
                run_series(app, folder, processes, name, objects, count, info, originals)
    finally:
        for pid, mask in originals.items():
            if not processes.set_affinity(pid, mask) and processes.get_affinity(pid) is not None:
                app.PrintError('Affinity of process {} could not be restored; restart PowerFactory.'.format(pid))
    app.PrintPlain('Files written to: {}'.format(folder))
    app.PrintPlain('Done. Report:  python perf_report.py "{}"'.format(folder))
    return folder


if __name__ == '__main__':
    import powerfactory
    run(powerfactory.GetApplication())
