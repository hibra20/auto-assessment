"""Reading PowerFactory objects: attributes, names, keys, classes and grids."""

from __future__ import annotations

from ..config import LOG_VALUE_LENGTH, MAX_DIAGNOSTIC_LENGTH
from ..values import clip_text, finite_number
from ..settings import current_setting


def safe_attr(obj, name, default=None):
    try:
        value = getattr(obj, name)
        return default if value is None else value
    except Exception:
        return default


def object_key(obj):
    try:
        value = obj.GetFullName()
        if value:
            return str(value)
    except Exception:
        pass
    return str(safe_attr(obj, 'loc_name', 'unknown'))


def object_name(obj):
    value = safe_attr(obj, 'loc_name', '')
    return str(value) if value else object_key(obj).rsplit('\\', 1)[-1]


def object_id(obj):
    return object_name(obj)


def object_description(obj):
    value = safe_attr(obj, 'desc', '')
    if isinstance(value, (list, tuple)):
        return ' '.join((str(item) for item in value if item))
    return str(value or '')


def class_name(obj):
    try:
        return str(obj.GetClassName())
    except Exception:
        return ''


def element_grid_name(obj):
    """Name of the grid an element belongs to; '' when it has none.

    PowerFactory shows the grid as the attribute "Grid" (cpGrid). Where that is
    not readable, the ElmNet folder in the element's own path is used.
    """
    grid = safe_attr(obj, 'cpGrid')
    if grid is not None and not isinstance(grid, (str, int, float, bool)):
        name = object_name(grid)
        if name:
            return name
    for part in reversed(object_key(obj).split('\\')):
        if part.endswith('.ElmNet'):
            return part[:-len('.ElmNet')]
    return ''


# PowerFactory classes that hold equipment as a station: the nearest one in an element's path names its station.
STATION_CLASSES = ('ElmSubstat', 'ElmTrfstat', 'ElmSite')


def element_location(obj):
    """'Grid / Station' of an element for the report, 'Grid' without a station, '-' without either.

    Several elements may share a name (two substations each with a 'TR1'); the location tells them apart. The
    station is the nearest ElmSubstat, ElmTrfstat or ElmSite in the element's path, else its cpSubstat (an element
    of a variant lies in an expansion stage, not in its station).
    """
    station = ''
    for part in reversed(object_key(obj).split('\\')[:-1]):
        name, _, kind = part.rpartition('.')
        if kind in STATION_CLASSES and name:
            station = name
            break
    if not station:
        found = safe_attr(obj, 'cpSubstat')
        if found is not None and not isinstance(found, (str, int, float, bool)):
            station = object_name(found)
    parts = [part for part in (element_grid_name(obj), station) if part]
    return ' / '.join(parts) if parts else '-'


def grid_in_scope(grid_name):
    """Whether equipment of this grid is assessed: the grids chosen under "Equipment in the report", else every grid."""
    grids = current_setting('monitoring_grids')
    return grid_name in grids if grids else True


def grid_scope_text():
    """How the assessed equipment is chosen, for log and report."""
    grids = current_setting('monitoring_grids')
    if grids:
        return 'elements in the grid{} {}'.format('s' if len(grids) > 1 else '', ', '.join(grids))
    return 'all elements'


def element_in_scope(obj):
    return grid_in_scope(element_grid_name(obj))


def return_code(value):
    """Normalize a PowerFactory return code; None means success, invalid codes remain unknown."""
    if value is None:
        return 0.0
    if isinstance(value, (tuple, list)):
        if not value:
            return None
        value = value[0]
    if isinstance(value, (tuple, list)):
        return None
    return finite_number(value)


def nominal_voltage(obj):
    """Nominal voltage in kV of the element or of the terminal it connects to."""
    candidates = [obj]
    for attribute in ('bus1', 'bus2', 'bushv', 'buslv', 'busmv'):
        cubicle = safe_attr(obj, attribute)
        terminal = safe_attr(cubicle, 'cterm') if cubicle else None
        if terminal:
            candidates.append(terminal)
    for item in candidates:
        nominal = finite_number(safe_attr(item, 'uknom'))
        if nominal is not None and nominal > 0:
            return nominal
    return None


def voltage_level(obj):
    nominal = nominal_voltage(obj)
    return '{:g} kV'.format(nominal) if nominal is not None else ''


def is_dc_terminal(obj):
    """ElmTerm.systype 1 marks a DC terminal; its voltage is no AC magnitude."""
    return class_name(obj) == 'ElmTerm' and finite_number(safe_attr(obj, 'systype')) == 1.0


def is_internal_node(obj):
    """ElmTerm.iUsage 2 marks an internal node: a connection point inside a station (an imported connectivity node,
    a point between breaker and disconnector). It carries the voltage of its busbar, so it is not assessed on its own
    and would only repeat the busbar's values."""
    return class_name(obj) == 'ElmTerm' and finite_number(safe_attr(obj, 'iUsage')) == 2.0


def _contents(obj, pattern):
    try:
        return list(obj.GetContents(pattern) or [])
    except Exception:
        return []


PROJECT_FOLDERS = ('IntPrjfolder', 'IntFolder')


def objects_in_folders(root, kind, leave_out=()):
    """Every object of class `kind` in `root` and the folders below it.

    Unlike GetContents(..., 1) it does not look into the grids, study cases and results themselves: that loads the whole
    model and can block PowerFactory for a long time in a large project. `leave_out`: folders that hold none.
    """
    found, waiting, seen = [], [root], {object_key(folder) for folder in leave_out}
    while waiting:
        folder = waiting.pop()
        key = object_key(folder)
        if key in seen:
            continue
        seen.add(key)
        found += [item for item in folder.GetContents('*.' + kind) or [] if class_name(item) == kind]
        for name in PROJECT_FOLDERS:
            waiting += [item for item in folder.GetContents('*.' + name) or [] if class_name(item) == name]
    return found


def _call_without_or_with_zero(method):
    try:
        return method()
    except TypeError:
        return method(0)


def _declared_attributes(obj):
    """Name and value of every attribute the object itself declares."""
    names = []
    for getter_name in ("GetAttributes", "GetAttributeNames"):
        getter = safe_attr(obj, getter_name)
        if not callable(getter):
            continue
        try:
            returned = _call_without_or_with_zero(getter)
        except Exception:
            continue
        names = sorted({str(item).strip() for item in returned or ()
                        if str(item).strip()})
        if names:
            break
    described = []
    for name in names:
        value = safe_attr(obj, name)
        if callable(value):
            continue
        described.append("{}={}".format(
            name, clip_text(value, LOG_VALUE_LENGTH) if value is not None else ""))
    return described


def describe_object_api(obj):
    """Report which callables and parameters a PowerFactory object exposes."""
    methods = []
    parameters = []
    try:
        names = sorted(dir(obj))
    except Exception:
        names = []
    for name in names:
        if name.startswith("_"):
            continue
        member = safe_attr(obj, name)
        if member is None:
            continue
        target = methods if callable(member) else parameters
        target.append(name)
    parts = [
        "class={}".format(class_name(obj) or "unknown"),
        "methods: {}".format(", ".join(methods) or "none visible"),
        "parameters: {}".format(", ".join(parameters) or "none visible"),
    ]
    declared = _declared_attributes(obj)
    if declared:
        parts.append("declared attributes: {}".format(", ".join(declared)))
    return clip_text("; ".join(parts), MAX_DIAGNOSTIC_LENGTH)


def _same_object(left, right):
    if left is right:
        return True
    if left is None or right is None:
        return False
    return object_key(left) == object_key(right)


def _as_objects(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [item for item in value if item is not None]
    return [value]


def attribute_label(obj, attribute):
    """PowerFactory's own label of an attribute (GetAttributeDescription), '' when it gives none."""
    describe = getattr(obj, "GetAttributeDescription", None)
    if not callable(describe):
        return ""
    try:
        text = describe(attribute)
    except Exception:
        return ""
    return str(text).strip() if isinstance(text, str) else ""


def _read_setting(obj, attribute):
    try:
        return True, getattr(obj, attribute)
    except Exception:
        getter = getattr(obj, "GetAttribute", None)
        if callable(getter):
            try:
                return True, getter(attribute)
            except Exception:
                pass
    return False, None


def _format_setting_value(value):
    if type(value) is bool:
        return "true" if value else "false"
    numeric = finite_number(value)
    if numeric is not None:
        return "{:g}".format(numeric)
    if class_name(value):
        return "'{}' ({})".format(object_name(value), class_name(value))
    if isinstance(value, (list, tuple)):
        return "[{}]".format(
            ", ".join(_format_setting_value(item) for item in value))
    return str(value)


def _set_scalar_attribute(obj, attribute, value):
    try:
        setattr(obj, attribute, value)
    except Exception:
        setter = getattr(obj, "SetAttribute", None)
        if not callable(setter):
            return False
        try:
            setter(attribute, value)
        except Exception:
            return False
    found, restored = _read_setting(obj, attribute)
    if not found:
        return False
    left = finite_number(restored)
    right = finite_number(value)
    if left is not None and right is not None:
        return left == right
    return restored == value


def delete_object(obj):
    """Delete `obj`; False when PowerFactory refuses it, by an exception or by a return value other than 0."""
    try:
        return return_code(obj.Delete()) == 0.0
    except Exception:
        return False


def _same_setting(current, original):
    left, right = finite_number(current), finite_number(original)
    return left == right if left is not None and right is not None else current == original
