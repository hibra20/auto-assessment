"""Version of the tool and fingerprint of the installed files."""

from __future__ import annotations

import hashlib
import os

PUBLISHER_VERSION = '9.1.10'


def script_identity():
    """'outage_assessment · sha256 1a2b3c4d': the package folder and the start of the SHA-256 over path, length and
    content of its Python files. It tells two copies apart even when someone forgot to raise PUBLISHER_VERSION, and
    shows a copy with a missing file; 'script file not readable' otherwise."""
    try:
        root = os.path.dirname(os.path.abspath(__file__))
        files = {}
        for folder, folders, names in os.walk(root):
            folders[:] = [name for name in folders if name != '__pycache__']
            for name in names:
                if name.endswith('.py'):
                    path = os.path.join(folder, name)
                    files[os.path.relpath(path, root).replace(os.sep, '/')] = path
        digest = hashlib.sha256()
        for name in sorted(files):
            with open(files[name], 'rb') as stream:
                content = stream.read()
            digest.update('{} {}\n'.format(name, len(content)).encode('utf-8'))
            digest.update(content)
        return '{} · sha256 {}'.format(os.path.basename(root), digest.hexdigest()[:8])
    except Exception:
        return 'script file not readable'


SCRIPT_IDENTITY = script_identity()
# The version in every log line and in the failure report, so that any copied part of a log names its script.
VERSION_TEXT = '{} ({})'.format(PUBLISHER_VERSION, SCRIPT_IDENTITY)
