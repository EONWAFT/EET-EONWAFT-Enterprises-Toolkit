"""Looks up which versions the online repositories offer, after an export.

Blender downloads the list of each repository in the background, and a timer waits
for it. Blender stays usable meanwhile. The export itself does not wait for this.
"""

import time

import bpy

from ...common.extensions import index_time, read_index, start_sync
from ...common.versions import supports_this_blender
from .plugin_files import is_newer
from .report import UNKNOWN

CHECKING = "checking..."

_steps = None  # The running check, a generator like in importer.py.


def is_running():
    return _steps is not None


def start(rows, on_change):
    """Fill in the available version of each row.

    "rows" is {module name of a repository: {extension id: ReportRow}}.
    "on_change" is called each time a repository is done.
    """
    global _steps
    cancel()  # A new export replaces a running check.
    for repository_rows in rows.values():
        for row in repository_rows.values():
            row.available = CHECKING
    _steps = _check(rows, on_change)
    bpy.app.timers.register(_run_next_step, first_interval=0.1, persistent=True)


def cancel():
    global _steps
    _steps = None
    if bpy.app.timers.is_registered(_run_next_step):
        bpy.app.timers.unregister(_run_next_step)


def _run_next_step():
    global _steps
    if _steps is None:
        return None
    try:
        next(_steps)
    except StopIteration:
        _steps = None
    except Exception:
        _steps = None  # Without this, the Import button would stay greyed out.
        raise
    return 0.5 if is_running() else None


def _check(rows, on_change):
    for module, repository_rows in rows.items():
        problem = yield from _download_list(module)
        versions = {} if problem else read_versions(_find(module))
        for extension_id, row in repository_rows.items():
            row.available = versions.get(extension_id, UNKNOWN)
            if row.available == UNKNOWN:
                note = f"available version unknown: {problem or 'not offered for this Blender version'}"
                # The row can already have a note about a missing file.
                row.note = f"{row.note}; {note}" if row.note else note
        on_change()


def _download_list(module):
    """Wait until the list is downloaded. Returns why it failed, or ""."""
    repository = _find(module)
    if repository is None or not repository.enabled:
        return "the repository is disabled"
    if not bpy.app.online_access:
        return "online access is turned off in Blender"

    old_time = index_time(repository)
    problem = start_sync(repository)
    if problem:
        return problem
    gives_up_at = time.monotonic() + bpy.context.preferences.system.network_timeout + 5
    while time.monotonic() < gives_up_at:
        yield
        # Looked up again each time, because the user may have removed it.
        repository = _find(module)
        if repository is None:
            return "the repository was removed"
        if index_time(repository) != old_time:
            return ""
    return "could not download the repository's list"


def _find(module):
    for repository in bpy.context.preferences.extensions.repos:
        if repository.module == module:
            return repository
    return None


def read_versions(repository):
    """Return {extension id: highest version for this Blender} from the last download."""
    versions = {}
    try:
        for entry in read_index(repository)["data"]:
            if not supports_this_blender(entry["blender_version_min"], entry.get("blender_version_max", "")):
                continue
            if entry["id"] not in versions or is_newer(entry["version"], versions[entry["id"]]):
                versions[entry["id"]] = entry["version"]
    except (OSError, KeyError, TypeError, ValueError):
        return {}
    return versions
