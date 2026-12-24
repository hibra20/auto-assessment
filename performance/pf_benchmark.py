"""PowerFactory measurement (ComPython).

MODE = 'passive' (default) calculates nothing: it documents the environment, and you start your calculations
in PowerFactory yourself while Monitor-PowerFactory.ps1 records (keys B and E).

MODE = 'benchmark' executes the calculations of the active study case repeatedly. It does that only in a project
listed in policy.json (approved_test_projects) and only for the calculations listed there, because
Application.ResetCalculation() discards loaded results and Execute() overwrites result objects. It changes no
network data and no calculation setting.

Stored are timings and aggregated check results only: no voltages, currents or loadings, and no project, study case,
scenario or equipment names (they appear as keyed pseudonyms). Nothing is sent anywhere.

policy.json next to this file is required. perf_report.py imports the file, path and name functions from here.
"""
import csv
import ctypes
import hashlib
import hmac
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

VERSION = '3.0'
POLICY_FILE = Path(__file__).with_name('policy.json')

# ---- settings -------------------------------------------------------------
MODE = 'passive'             # 'passive' or 'benchmark'
CALCULATIONS = ['ldf', 'shc']   # benchmark mode; each must be in policy.json. Also: 'n1', 'qds', 'sim', 'opf'
REPEATS = 5                  # measured repetitions per calculation and processor count
WARMUP = True                # one unmeasured ('cold') execution first; False: the first one is kept and marked cold
MAX_SECONDS = 3600           # per calculation and processor count: no further repetition once this would be exceeded
MIN_SECONDS = 10             # a repetition executes a short calculation as often as fits into this time
MAX_EXECUTIONS = 10000
AFFINITY = []                # processor counts, e.g. [2, 4]; also needs "allow_affinity": true in policy.json
RESET_BEFORE_EACH = True     # Application.ResetCalculation() before every execution (not timed)
CHOOSE_FOLDER = True         # ask for the output folder (it has to be inside an approved folder)
MAX_VALUES = 20000           # result values compared between repetitions (kept in memory only)
TOLERANCE_ABS = 1e-4         # results count as equal when |a-b| <= TOLERANCE_ABS + TOLERANCE_REL * |a|
TOLERANCE_REL = 1e-6
# ----------------------------------------------------------------------------

COMMANDS = {'ldf': ['ComLdf'], 'shc': ['ComShc'], 'n1': ['ComSimoutage'], 'qds': ['ComStatsim'],
            'sim': ['ComInc', 'ComSim'], 'opf': ['ComOpf']}
ELEMENT_RESULTS = {'ldf': [('ElmTerm', 'm:u'), ('ElmLne', 'c:loading'), ('ElmTr2', 'c:loading')],
                   'opf': [('ElmTerm', 'm:u'), ('ElmLne', 'c:loading'), ('ElmTr2', 'c:loading')],
                   'shc': [('ElmTerm', 'm:Ikss')]}
NOT_CONVERGED_FLAGS = {'qds': 'b:noconv', 'n1': 'b:inoconv'}
# The only calculation settings written to disk, numbers only. All others enter the signature as a keyed hash.
STORED_SETTINGS = ['iopt_net', 'iopt_at', 'iopt_asht', 'iopt_lim', 'iopt_pq', 'iopt_method', 'iopt_init', 'iopt_sim',
                   'iopt_Linear', 'iopt_mde', 'iopt_allbus', 'calcPeriod', 'stepSize', 'stepUnit', 'dtgrd', 'tstop',
                   'iEnableParal', 'iopt_parallel', 'errlf', 'errsm']
ELEMENT_CLASSES = ['ElmTerm', 'ElmLne', 'ElmTr2', 'ElmTr3', 'ElmSym', 'ElmGenstat', 'ElmLod', 'ElmCoup', 'ElmShnt']
TIMING_HEADER = ['calculation', 'processors', 'kind', 'requested', 'affinity_verified', 'repeat', 'state', 'status',
                 'converged', 'equivalent', 'max_deviation', 'values_compared', 'fingerprint', 'init_s', 'calc_s',
                 'output_s', 'total_s', 'executions', 'start_epoch', 'end_epoch', 'signature', 'message']


class Refused(RuntimeError):
    """A safety rule forbids the action; the message says which."""


# ---- policy -----------------------------------------------------------------
POLICY_TYPES = {'version': int, 'approved_output_roots': list, 'approved_test_projects': list,
                'allowed_calculations': list, 'allow_affinity': bool, 'allow_disk_test': bool, 'max_threads': int,
                'reserved_processors': int, 'max_memory_mb': int, 'min_free_memory_mb': int, 'min_free_disk_mb': int,
                'max_benchmark_minutes': int, 'max_pf_benchmark_minutes': int, 'max_monitor_hours': int,
                'max_output_mb': int}


def load_policy():
    try:
        policy = json.loads(Path(POLICY_FILE).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, NameError) as exc:
        raise Refused('policy.json cannot be read ({}).'.format(type(exc).__name__))
    if not isinstance(policy, dict) or set(policy) != set(POLICY_TYPES):
        raise Refused('policy.json must contain exactly these entries: {}'.format(', '.join(sorted(POLICY_TYPES))))
    for key, kind in POLICY_TYPES.items():
        value = policy[key]
        if type(value) is not kind or (kind is int and value < 0) or (
                kind is list and not all(isinstance(item, str) for item in value)):
            raise Refused('policy.json: "{}" is not a valid {}.'.format(key, kind.__name__))
    if policy['version'] != 1 or not policy['approved_output_roots']:
        raise Refused('policy.json: version 1 with at least one approved output folder is required.')
    return policy


# ---- paths and files --------------------------------------------------------
def is_link(path):
    """Symbolic link, junction, cloud placeholder or any other reparse point."""
    return os.path.islink(str(path)) or bool(getattr(os.lstat(str(path)), 'st_file_attributes', 0) & 0x400)


def check_drive(path):
    """Windows: only a local fixed drive that is not mapped or substituted."""
    if os.name != 'nt':
        return
    drive = os.path.splitdrive(path)[0]
    if not re.fullmatch('[A-Za-z]:', drive):
        raise Refused('Only local drive letters are allowed.')
    kernel32 = ctypes.windll.kernel32
    target = ctypes.create_unicode_buffer(1024)
    if kernel32.GetDriveTypeW(drive + '\\') != 3 or not kernel32.QueryDosDeviceW(drive, target, 1024) \
            or target.value.startswith('\\??\\'):
        raise Refused('The drive {} is not a local fixed drive.'.format(drive))


def checked_path(text):
    """The absolute path of `text` after all checks that need no approved folder."""
    text = str(text)
    if not text or text.startswith(('\\\\', '//')) or '%' in text or '\0' in text:
        raise Refused('Network, device and unexpanded paths are not allowed.')
    if not os.path.isabs(text) or '..' in re.split(r'[\\/]', text) or ':' in os.path.splitdrive(text)[1]:
        raise Refused('Only absolute paths without ".." and without streams are allowed.')
    path = os.path.normpath(text)
    check_drive(path)
    current = Path(path)
    for part in [current] + list(current.parents):
        if os.path.lexists(str(part)) and is_link(part):
            raise Refused('The path contains a link, junction or redirected folder.')
    return Path(path)


def approved_roots(policy):
    return [checked_path(os.path.expandvars(root)) for root in policy['approved_output_roots']]


def inside(path, root):
    path, root = os.path.normcase(str(path)), os.path.normcase(str(root))
    return path == root or path.startswith(root.rstrip('\\/') + os.sep)


def approved_path(text, policy):
    path = checked_path(text)
    if not any(inside(path, root) for root in approved_roots(policy)):
        raise Refused('The path is outside the approved folders of policy.json.')
    return path


def restrict(path):
    """Only the current user, SYSTEM and administrators may access the folder."""
    if os.name != 'nt':
        os.chmod(str(path), 0o700)
        return
    user = '{}\\{}'.format(os.environ.get('USERDOMAIN', '.'), os.environ['USERNAME'])
    command = [os.path.join(os.environ['SystemRoot'], 'System32', 'icacls.exe'), str(path), '/inheritance:r',
               '/grant:r', user + ':(OI)(CI)F', '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F']
    try:
        done = subprocess.run(command, capture_output=True, timeout=60, creationflags=0x08000000)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused('Access rights cannot be restricted ({}).'.format(type(exc).__name__))
    if done.returncode != 0:
        raise Refused('Access rights cannot be restricted (icacls code {}).'.format(done.returncode))


def approved_folder(text, policy):
    """`text` as an existing, checked folder; a new one gets restricted access rights."""
    path = approved_path(text, policy)
    if not path.exists():
        path.mkdir(parents=True)
        restrict(path)
    return approved_path(path, policy)


def safe_file(path):
    """An existing regular file that is no link; used before reading and appending."""
    path = Path(path)
    if not path.is_file() or is_link(path) or os.stat(str(path)).st_nlink > 1:
        raise Refused('{} is not a plain file.'.format(path.name))
    return path


def write_new(path, text):
    """Never overwrites."""
    with open(path, 'x', encoding='utf-8', newline='') as handle:
        handle.write(text)


def new_folder(root, label):
    folder = root / '{}_{}_{}'.format(datetime.now().strftime('%Y%m%d-%H%M%S'), secrets.token_hex(3), label)
    folder.mkdir()
    restrict(folder)
    return folder


def csv_value(value):
    """Text that a spreadsheet would take as a formula is quoted with an apostrophe."""
    if value is None:
        return ''
    if isinstance(value, str) and value[:1] in ('=', '+', '-', '@', '\t', '\r', '\n'):
        return "'" + value
    return value


def append_row(folder, name, header, row):
    path = folder / name
    if os.path.lexists(str(path)):
        safe_file(path)
    new = not path.exists()
    with open(path, 'x' if new else 'a', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        if new:
            writer.writerow(header)
        writer.writerow([csv_value(v) for v in row])


def log_event(root, event, detail=''):
    """Security log: actions only, no names and no network data."""
    append_row(root, 'security.log', ['time', 'script', 'event', 'detail'],
               [datetime.now().isoformat(timespec='seconds'), 'python ' + VERSION, event, detail])


def secret_key(root):
    """Random key of this installation for the pseudonyms; created once, never leaves the folder."""
    path = root / 'pfperf.key'
    if not os.path.lexists(str(path)):
        write_new(path, secrets.token_hex(32))
    key = safe_file(path).read_text(encoding='utf-8').strip()
    if len(key) < 32:
        raise Refused('pfperf.key is damaged.')
    return key.encode('ascii')


def keyed(key, content, length=12):
    text = content if isinstance(content, str) else json.dumps(content, sort_keys=True, default=str)
    return hmac.new(key, text.encode('utf-8'), hashlib.sha256).hexdigest()[:length]


def pseudonym(key, kind, name):
    return None if name is None else '{}-{}'.format(kind, keyed(key, name, 8))


# ---- system -----------------------------------------------------------------
def free_memory_mb():
    """Physical memory available now, or None when it cannot be determined."""
    try:
        class Status(ctypes.Structure):
            _fields_ = [('length', ctypes.c_uint32), ('load', ctypes.c_uint32)] + [
                (n, ctypes.c_uint64) for n in ('total', 'free', 'page_total', 'page_free', 'virtual', 'virtual_free',
                                               'extended')]
        status = Status()
        status.length = ctypes.sizeof(Status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.free / 2 ** 20
    except (AttributeError, OSError):
        pass
    return None


class WindowsProcesses:
    """Own process and its children only: identity (owner and start time) and affinity through kernel32."""

    def __init__(self):
        try:
            self.k, self.a = ctypes.windll.kernel32, ctypes.windll.advapi32
        except AttributeError:
            self.k = self.a = None
        self.available = self.k is not None
        if self.available:
            self.k.OpenProcess.restype = ctypes.c_void_p
            self.k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p

    def table(self):
        """[(pid, parent pid)]"""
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
                found.append((entry.pid, entry.parent))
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

    def identity(self, pid):
        """(owner SID bytes, start time) or None when the process cannot be identified."""
        def read(handle):
            times = [ctypes.c_uint64() for _ in range(4)]
            if not self.k.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
                return None
            token = ctypes.c_void_p()
            if not self.a.OpenProcessToken(handle, 8, ctypes.byref(token)):
                return None
            try:
                buffer, needed = ctypes.create_string_buffer(256), ctypes.c_uint32()
                if not self.a.GetTokenInformation(token, 1, buffer, 256, ctypes.byref(needed)):
                    return None
                sid = ctypes.c_void_p.from_buffer(buffer)
                return ctypes.string_at(sid, self.a.GetLengthSid(sid)), times[0].value
            finally:
                self.k.CloseHandle(token)

        return self._with(pid, 0x1000, read)

    def get_affinity(self, pid):
        def read(handle):
            mine, system = ctypes.c_size_t(), ctypes.c_size_t()
            if not self.k.GetProcessAffinityMask(handle, ctypes.byref(mine), ctypes.byref(system)):
                return None
            return mine.value

        return self._with(pid, 0x1000, read)

    def set_affinity(self, pid, mask):
        return bool(self._with(pid, 0x1200, lambda h: self.k.SetProcessAffinityMask(h, ctypes.c_size_t(mask))))


def bits(mask):
    return bin(mask).count('1')


def family(processes, own):
    """{pid: start} of this process and all its descendants of the same user. Nothing else is looked at."""
    me = processes.identity(own)
    if me is None:
        raise Refused('The own process cannot be identified.')
    found, table = {own: me[1]}, processes.table()
    grew = True
    while grew:
        grew = False
        for pid, parent in table:
            if parent in found and pid not in found:
                other = processes.identity(pid)
                # Same user, and not older than the parent (a reused parent id is no relationship).
                if other and other[0] == me[0] and other[1] >= found[parent]:
                    found[pid] = other[1]
                    grew = True
    return found


def states(processes, own):
    out = []
    for pid, start in family(processes, own).items():
        mask = processes.get_affinity(pid)
        out.append({'pid': pid, 'start': start, 'processors': bits(mask) if mask else None})
    return out


def limit_affinity(processes, own, count, originals):
    """Narrow this process and its workers to `count` of the processors each already has. Never widens.

    originals: {(pid, start): mask before}, filled before every change. Raises Refused when a change fails.
    """
    current = processes.get_affinity(own)
    if not current or count < 1 or count > bits(current):
        raise Refused('{} processors are not within the current limit of PowerFactory.'.format(count))
    target = sum(1 << bit for bit in [b for b in range(64) if current >> b & 1][:count])
    for pid, start in family(processes, own).items():
        before = processes.get_affinity(pid)
        if not before or target & ~before:
            raise Refused('A worker has other processors than PowerFactory; affinity is not changed.')
        originals.setdefault((pid, start), before)
        if not processes.set_affinity(pid, target) or processes.get_affinity(pid) != target:
            raise Refused('The affinity change was not accepted.')


def restore_affinity(processes, originals, own=None):
    """Put the earlier masks back; returns the process ids for which that failed."""
    own = own or os.getpid()
    failed = []
    target = processes.get_affinity(own) if originals else None
    mine = next((mask for (pid, _), mask in originals.items() if pid == own), None)
    if target and mine and target != mine:
        # A worker started during the limitation has inherited it and needs the earlier mask of this process too.
        for pid, start in family(processes, own).items():
            if (pid, start) not in originals and processes.get_affinity(pid) == target:
                originals[(pid, start)] = mine
    for (pid, start), mask in list(originals.items()):
        identity = processes.identity(pid)
        if identity is None or identity[1] != start:
            del originals[(pid, start)]          # the process has ended; its id may belong to another one now
        elif processes.set_affinity(pid, mask) and processes.get_affinity(pid) == mask:
            del originals[(pid, start)]
        else:
            failed.append(pid)
    return failed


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


def all_settings(app, obj):
    """{attribute: value or referenced name} of all input attributes; used for the signature only."""
    try:
        catalogue = json.loads(app.GetAvailableAttributesAsJson(call(obj, 'GetClassName'), '', 1, 'e', 'description'))
        names = sorted({str(a['name']).split(':')[-1] for a in catalogue.get('attributes') or [] if a.get('name')})
    except Exception:
        names = []
    out = {}
    for name in names or STORED_SETTINGS:
        try:
            value = obj.GetAttribute(name)
        except Exception:
            continue
        if scalar(value) is not None:
            out[name] = value
        elif hasattr(value, 'GetClassName'):
            out[name] = full_name(value)
    return out


def rounded(count):
    """Two significant digits: enough to say how large the model is."""
    return int(float('{:.2g}'.format(count)))


def environment(app, case, commands, key, policy):
    """(what is written to disk, {calculation: signature}). Names and settings leave memory only as keyed hashes."""
    project = call(app, 'GetActiveProject')
    elements = {kind: len(call(app, 'GetCalcRelevantObjects', '*.' + kind) or []) for kind in ELEMENT_CLASSES}
    clock = (call(case, 'GetContents', '*.SetTime') or [None])[0]
    scenario = call(app, 'GetActiveScenario')
    model = {'project': full_name(project) if project is not None else None, 'study_case': full_name(case),
             'scenario': full_name(scenario) if scenario is not None else None,
             'variations': sorted(full_name(v) for v in call(app, 'GetActiveNetworkVariations') or []),
             'elements': elements, 'interface': scalar(call(app, 'GetInterfaceVersion')),
             'study_time': [read(clock, 'cDate'), read(clock, 'cTime')] if clock is not None else None}
    info = {'script_version': VERSION, 'python': platform.python_version(), 'os': platform.system(),
            'logical': os.cpu_count(), 'interface_version': model['interface'],
            'project': pseudonym(key, 'P', model['project']), 'study_case': pseudonym(key, 'S', model['study_case']),
            'scenario': pseudonym(key, 'Z', model['scenario']), 'variations': len(model['variations']),
            'elements': {kind: rounded(n) for kind, n in elements.items()}, 'settings': {}, 'workers_configured': None,
            'user_processes': None, 'resource_policy': {'allow_affinity': policy['allow_affinity']}}
    try:
        managers = list(app.GetUserManager().GetParent().GetContents('*.SetParalman', 1) or [])
        if len(managers) == 1:
            info['workers_configured'] = scalar(call(managers[0], 'GetNumSlave'))
    except Exception:
        pass
    try:
        info['user_processes'] = scalar(app.GetUserSettings().GetNumProcesses())
    except Exception:
        pass
    signatures = {}
    for name, objects in commands.items():
        complete = {o.GetClassName(): all_settings(app, o) for o in objects}
        info['settings'][name] = {kind: {a: v for a, v in values.items()
                                         if a in STORED_SETTINGS and isinstance(v, (bool, int, float))}
                                  for kind, values in complete.items()}
        signatures[name] = keyed(key, dict(model, settings=complete))
    return info, signatures


def cell(result, row, column):
    value = result.GetValue(row, column)
    if isinstance(value, (list, tuple)):
        code, value = value
        if code:
            return None
    return value


def result_files(name, commands):
    if name == 'qds':
        found = [commands[-1].GetAttribute('results')]
    elif name == 'sim':
        found = [commands[0].GetAttribute('p_resvar')]
    else:
        root = commands[-1].GetAttribute('p_rescnt')
        found = (list(call(root, 'GetContents', '*.ElmRes') or []) or [root]) if root is not None else []
    return [f for f in found if f is not None]


def read_results(app, name, commands):
    """(values {key: number}, converged) of the last execution. The values stay in memory and are never written.

    converged: 'yes', 'partial' (some time steps or contingencies), or 'unknown' (no flag recorded).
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
                label = '{}|{}|{}'.format(index, full_name(result.GetObject(column)), variable)
                for row in picked_rows:
                    number = cell(result, row, column)
                    if number is not None:
                        values['{}|{}'.format(label, row)] = number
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
    for label, expected in reference.items():
        difference = abs(values[label] - expected)
        worst = max(worst, difference)
        if not difference <= TOLERANCE_ABS + TOLERANCE_REL * abs(expected):
            equal = False
    return 'yes' if equal else 'no', worst


def fingerprint(key, values):
    """One keyed hash over all compared values: tells whether two runs agree without holding any value."""
    if not values:
        return ''
    return keyed(key, sorted((label, round(v, 4) if isinstance(v, float) else v) for label, v in values.items()), 16)


class NotConverged(RuntimeError):
    pass


class LimitReached(RuntimeError):
    pass


def execute(command):
    code = command.Execute()
    if code not in (0, None):
        message = '{} returned code {}'.format(command.GetClassName(), code)
        if command.GetClassName() == 'ComLdf' and code in (1, 2):
            raise NotConverged(message)
        raise Refused(message)


def measure(app, commands, name, mark, check_limits):
    """One repetition. check_limits() runs before every execution; a running Execute() is never interrupted."""
    out = {'init_s': None, 'calc_s': None, 'output_s': None, 'executions': 0, 'status': 'ok', 'converged': 'unknown',
           'message': '', 'values': {}}
    init = calc = 0.0
    mark('begin', '')
    try:
        while out['executions'] < MAX_EXECUTIONS:
            check_limits()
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
    except LimitReached as exc:
        out.update(status='limit', message=str(exc))
        return out
    except Refused as exc:                       # return code of a command
        out.update(status='error', message=str(exc))
        return out
    except Exception as exc:                     # the text may contain object names: only the type is kept
        out.update(status='error', message=type(exc).__name__)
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
        out['message'] = 'results not readable: ' + type(exc).__name__
    finally:
        mark('end', ':output')
    if out['converged'] == 'partial':
        out['status'] = 'partial'
    return out


# ---- run --------------------------------------------------------------------
def monitored_folder(root, policy):
    """The folder of a running monitor named in current.txt, after the same checks as any other path."""
    pointer = root / 'current.txt'
    if not os.path.lexists(str(pointer)):
        return None
    name = safe_file(pointer).read_text(encoding='utf-8-sig').strip()
    folder = approved_path(name, policy)
    if folder.parent != root or not re.fullmatch(r'\d{8}-\d{6}_[0-9a-f]{6}_[A-Za-z0-9_-]+', folder.name):
        raise Refused('current.txt does not point to a measurement folder next to it.')
    beat = folder / 'heartbeat.txt'
    if beat.is_file() and time.time() - safe_file(beat).stat().st_mtime < 200:
        return folder
    return None


def ask_folder(initial):
    """The folder chosen in a dialog; None when cancelled. `initial` when no dialog can be shown."""
    try:
        import tkinter
        from tkinter import filedialog
        window = tkinter.Tk()
    except Exception:
        return initial
    try:
        window.withdraw()
        window.attributes('-topmost', True)
        chosen = filedialog.askdirectory(parent=window, initialdir=str(initial), title='Ausgabeordner für die Messung')
    finally:
        window.destroy()
    return Path(chosen) if chosen else None


def find_commands(app, case):
    commands = {}
    for name in CALCULATIONS:
        found = []
        for kind in COMMANDS[name]:
            objects = case.GetContents('*.' + kind)   # existing commands only: nothing is created
            if not objects:
                app.PrintPlain('{}: no {} in the active study case, skipped.'.format(name, kind))
                break
            found.append(objects[0])
        if len(found) == len(COMMANDS[name]):
            commands[name] = found
    return commands


def check_benchmark_allowed(app, policy):
    project = app.GetActiveProject()
    name = full_name(project) if project is not None else None
    if name is None or name not in policy['approved_test_projects']:
        raise Refused('The active project is not an approved test project. To approve it, add exactly this line to '
                      '"approved_test_projects" in policy.json: {}'.format(json.dumps(name)))
    forbidden = [c for c in CALCULATIONS if c not in policy['allowed_calculations'] or c not in COMMANDS]
    if forbidden:
        raise Refused('Not allowed by policy.json: {}'.format(', '.join(forbidden)))
    if AFFINITY and not policy['allow_affinity']:
        raise Refused('AFFINITY is set but policy.json does not allow affinity changes.')


def resource_check(policy, folder, started):
    free = free_memory_mb()
    if free is None:
        raise LimitReached('free memory cannot be determined')
    if free < policy['min_free_memory_mb']:
        raise LimitReached('less than {} MB memory free'.format(policy['min_free_memory_mb']))
    if shutil.disk_usage(str(folder)).free / 2 ** 20 < policy['min_free_disk_mb']:
        raise LimitReached('less than {} MB free on the drive'.format(policy['min_free_disk_mb']))
    if time.perf_counter() - started > policy['max_pf_benchmark_minutes'] * 60:
        raise LimitReached('time limit of {} minutes reached'.format(policy['max_pf_benchmark_minutes']))


def run_series(app, folder, processes, name, commands, count, info, signature, key, references, check_limits):
    """Warm-up and repetitions of one calculation with one processor limit. False: stop the whole run."""
    own = os.getpid()
    spent = 0.0
    repeats = ([0] if WARMUP else []) + list(range(1, REPEATS + 1))
    for repeat in repeats:
        cold = repeat == repeats[0]
        label = name if count is None else '{}@{}'.format(name, count)

        def mark(event, phase, label=label, measured=bool(repeat)):
            if measured:
                append_row(folder, 'markers.csv', ['epoch', 'event', 'label', 'source'],
                           [time.time(), event, label + phase, 'pf'])

        before = states(processes, own) if processes.available else []
        begin, clock = time.time(), time.perf_counter()
        interrupted = None
        try:
            result = measure(app, commands, name, mark, check_limits)
        except BaseException as exc:   # Ctrl+C / stop from outside: record it, then pass it on
            interrupted = exc
            result = {'init_s': None, 'calc_s': None, 'output_s': None, 'executions': 0, 'status': 'aborted',
                      'converged': 'unknown', 'message': type(exc).__name__, 'values': {}}
        total, end = time.perf_counter() - clock, time.time()
        spent += total
        seen = before + (states(processes, own) if processes.available else [])
        mask = processes.get_affinity(own) if processes.available else None
        actual = bits(mask) if mask else None
        requested = count or actual
        if not seen or any(p['processors'] is None for p in seen):
            check = 'unknown'
        else:
            check = 'yes' if all(p['processors'] == requested for p in seen) else 'no'
        reference = references.get(name)
        equivalent, deviation = compare(reference, result['values'])
        if reference is None and result['status'] == 'ok' and result['values']:
            references[name], equivalent, deviation = result['values'], 'yes', 0.0
        if repeat or result['status'] != 'ok':
            limited = count is not None or bool(actual and actual < (info['logical'] or actual))
            row = {'calculation': name, 'processors': count or actual or info['logical'],
                   'kind': 'affinity' if limited else 'vcpu', 'requested': count, 'affinity_verified': check,
                   'repeat': repeat, 'state': 'cold' if cold else 'warm', 'status': result['status'],
                   'converged': result['converged'], 'equivalent': equivalent, 'max_deviation': deviation,
                   'values_compared': len(result['values']), 'fingerprint': fingerprint(key, result['values']),
                   'init_s': result['init_s'], 'calc_s': result['calc_s'], 'output_s': result['output_s'],
                   'total_s': total, 'executions': result['executions'], 'start_epoch': begin, 'end_epoch': end,
                   'signature': signature, 'message': result['message']}
            append_row(folder, 'timings.csv', TIMING_HEADER, [row[k] for k in TIMING_HEADER])
        app.PrintPlain('{} [{} processors]: repetition {}/{}: {} {}'.format(
            name, requested or '?', repeat, REPEATS, result['status'],
            '' if result['calc_s'] is None else '{:.4f} s per execution'.format(result['calc_s'])))
        if interrupted is not None:
            raise interrupted
        if result['status'] == 'limit':
            app.PrintError('Stopped: {}.'.format(result['message']))
            return False
        if result['status'] in ('error', 'not_converged'):
            app.PrintError('{}: {} - further repetitions skipped.'.format(name, result['message']))
            return True
        if repeat >= 1 and spent + total > MAX_SECONDS:
            app.PrintPlain('{}: time budget of {} s reached after {} repetition(s).'.format(name, MAX_SECONDS, repeat))
            return True
    return True


def run(app, processes=None):
    processes = processes or WindowsProcesses()
    root = None
    try:
        policy = load_policy()
        if MODE not in ('passive', 'benchmark'):
            raise Refused("MODE must be 'passive' or 'benchmark'.")
        case = app.GetActiveStudyCase()
        if case is None:
            raise Refused('Activate a study case first.')
        root = first = approved_folder(os.path.expandvars(policy['approved_output_roots'][0]), policy)
        chosen = ask_folder(first) if CHOOSE_FOLDER else first
        if chosen is None:
            app.PrintPlain('No folder chosen; nothing was done.')
            return None
        root = approved_folder(chosen, policy)
        if MODE == 'benchmark':
            check_benchmark_allowed(app, policy)
        key = secret_key(first)
        folder = monitored_folder(root, policy)
        monitored = folder is not None
        folder = folder or new_folder(root, 'pf')
        if (folder / 'pf.json').exists():
            raise Refused('This recording already holds a PowerFactory run. Restart the monitor.')
        if MODE == 'passive':
            found = {n: [c for k in COMMANDS[n] for c in case.GetContents('*.' + k)[:1]] for n in COMMANDS}
            commands = {n: c for n, c in found.items() if len(c) == len(COMMANDS[n])}
        else:
            commands = find_commands(app, case)
        info, signatures = environment(app, case, commands, key, policy)
        info['mode'], info['warmup'], info['reset_before_each'] = MODE, WARMUP, RESET_BEFORE_EACH
        write_new(folder / 'pf.json', json.dumps(info, indent=2))
        log_event(root, MODE + ' started', folder.name)
        if MODE == 'passive':
            app.PrintPlain('Passive mode: nothing is calculated. Written: {}'.format(folder / 'pf.json'))
            app.PrintPlain('Version {}, interface {}, processors {}, size {}, workers {}'.format(
                VERSION, info['interface_version'], info['logical'], info['elements'], info['workers_configured']))
            app.PrintPlain('Start your calculations in PowerFactory and mark them in the monitor with B and E.'
                           if monitored else 'No monitor is running: start Monitor-PowerFactory.ps1 first.')
            return folder
        started = time.perf_counter()

        def check_limits():
            resource_check(policy, folder, started)

        originals, references = {}, {}
        try:
            for name, objects in commands.items():
                for count in AFFINITY or [None]:
                    check_limits()
                    if count is not None:
                        limit_affinity(processes, os.getpid(), count, originals)
                        log_event(root, 'affinity set', '{} processors'.format(count))
                    keep_on = run_series(app, folder, processes, name, objects, count, info, signatures[name], key,
                                         references, check_limits)
                    failed = restore_affinity(processes, originals)
                    if failed:
                        raise Refused('Affinity could not be restored; restart PowerFactory.')
                    if count is not None:
                        log_event(root, 'affinity restored')
                    if not keep_on:
                        raise LimitReached('resource limit')
        finally:
            if originals and restore_affinity(processes, originals):
                log_event(root, 'affinity NOT restored')
                app.PrintError('Affinity could not be restored; restart PowerFactory.')
        log_event(root, 'benchmark finished', folder.name)
        app.PrintPlain('Files written to: {}'.format(folder))
        return folder
    except (Refused, LimitReached) as exc:
        app.PrintError('Not done: {}'.format(exc))
        if root is not None:
            log_event(root, 'refused', type(exc).__name__)
        return None


if __name__ == '__main__':
    import powerfactory
    run(powerfactory.GetApplication())
