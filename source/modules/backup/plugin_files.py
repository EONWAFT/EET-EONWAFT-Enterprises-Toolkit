"""Finds plugin files in the user's plugin folders and matches them to plugins.

The id and version are read from inside each file, never from its name. The code
in the files is only read as text here, it is not run.
"""

import ast
import os
import platform
import re
import sys
import tomllib
import warnings
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import bpy

from ...common.constants import MANIFEST_NAME, SHORT_NAME
from ...common.versions import supports_this_blender
from .installed import LEGACY, Extension, read_bl_info

# What can go wrong with a file: missing, not a zip, damaged, password-protected,
# an unknown compression, a missing or malformed entry, or invalid Python code.
_FILE_ERRORS = (
    OSError, zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError,
    KeyError, TypeError, ValueError, AttributeError, SyntaxError,
)


@dataclass(frozen=True)
class PluginFile:
    """A zip or .py file that Blender can install, and the plugin inside it."""

    path: Path
    info: Extension
    is_supported: bool  # False if it is for another Blender version or system.


@dataclass(frozen=True)
class Match:
    """The files found for one plugin."""

    exact: PluginFile | None = None  # Same id, version and style.
    others: list[PluginFile] = field(default_factory=list)  # Other versions or style.
    only_unsupported: bool = False  # There are files, but none for this Blender.


# --- Searching folders ------------------------------------------------------

# Remembers what was in each file, so that only new and changed files are opened
# the next time: {path: ((time changed, size), [PluginFile, ...])}
_cache = {}


def find_files(folders):
    """Return a PluginFile for each plugin in the folders and their subfolders."""
    found = {}  # A dictionary, so overlapping folders don't give duplicates.
    for folder in folders:
        for path in _walk(bpy.path.abspath(folder)):
            found[path] = _read_cached(path)
    return [plugin_file for files in found.values() for plugin_file in files]


def _walk(folder):
    """Give the path of every .zip and .py file, one at a time."""
    for directory, subfolders, names in os.walk(folder):
        # Changing this list in place tells os.walk() what to skip: hidden folders
        # such as .git, and Python's own cache.
        subfolders[:] = [name for name in subfolders if not name.startswith(".") and name != "__pycache__"]
        # A folder with an __init__.py is one unpacked plugin, so its .py files
        # are parts of it and can't be installed by themselves.
        is_unpacked = "__init__.py" in names
        for name in names:
            ending = Path(name).suffix.lower()
            if ending == ".zip" or (ending == ".py" and not is_unpacked):
                yield Path(directory, name)


def _read_cached(path):
    try:
        stat = path.stat()
        state = (stat.st_mtime_ns, stat.st_size)
        if path not in _cache or _cache[path][0] != state:
            read = _read_zip if path.suffix.lower() == ".zip" else _read_python_file
            _cache[path] = (state, read(path))
        return _cache[path][1]
    except _FILE_ERRORS as error:
        print(f"{SHORT_NAME}: skipped {path}: {error}")
        return []


# --- Reading files ----------------------------------------------------------


def _read_zip(path):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        # As Blender does: a zip with a manifest is an extension, also if there is
        # a bl_info in it. The manifest is at the top or inside one folder.
        manifests = [name for name in names if name.split("/")[-1] == MANIFEST_NAME and name.count("/") <= 1]
        if manifests:
            if len(manifests) > 1 and MANIFEST_NAME not in manifests:
                return []  # Several extensions in one zip, Blender refuses it.
            manifest_name = min(manifests, key=len)
            return [_read_manifest(path, tomllib.loads(archive.read(manifest_name).decode("utf-8")))]

        # A legacy zip contains folders with an __init__.py, or loose .py files.
        # Blender uses the name of the folder or file as the add-on's id.
        plugin_files = []
        for name in names:
            parts = name.split("/")
            if len(parts) == 2 and parts[1] == "__init__.py":
                addon_id = parts[0]
            elif len(parts) == 1 and name.endswith(".py") and name != "__init__.py":
                addon_id = name.removesuffix(".py")
            else:
                continue
            plugin_files += _read_legacy(path, archive.read(name), addon_id)
        return plugin_files


def _read_python_file(path):
    return _read_legacy(path, path.read_bytes(), path.stem)


def _read_manifest(path, manifest):
    platforms = manifest.get("platforms") or [_this_platform()]
    is_supported = _this_platform() in platforms and supports_this_blender(
        manifest["blender_version_min"], manifest.get("blender_version_max", "")
    )
    info = Extension(
        id=manifest["id"],
        name=manifest["name"],
        version=manifest["version"],
        type=manifest["type"],
        enabled=False,  # Only has a meaning for installed plugins.
    )
    return PluginFile(path, info, is_supported)


def _this_platform():
    """Return this system the way manifests write it, for example "windows-x64"."""
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, sys.platform)
    machine = platform.machine().lower()
    machine = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64"}.get(machine, machine)
    return f"{system}-{machine}"


def _read_legacy(path, code, addon_id):
    """Return a list with one PluginFile, or an empty one if there is no bl_info."""
    if b"bl_info" not in code:
        return []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # Harmless remarks about older code.
        # ast.parse() turns code into a tree of its parts without running it.
        tree = ast.parse(code)
    for statement in tree.body:
        if not isinstance(statement, ast.Assign):
            continue
        if any(isinstance(target, ast.Name) and target.id == "bl_info" for target in statement.targets):
            # literal_eval() only accepts plain values, such as text and numbers.
            bl_info = ast.literal_eval(statement.value)
            # A legacy add-on has no upper limit, and Blender only warns if it
            # was made for a newer version.
            return [PluginFile(path, read_bl_info(bl_info, addon_id), is_supported=True)]
    return []


# --- Matching ---------------------------------------------------------------


def match(plugin, files):
    """Find the files for a plugin. "plugin" is an Extension."""
    related = [
        file for file in files
        if file.info.id.lower() == plugin.id.lower() or file.info.name.lower() == plugin.name.lower()
    ]
    # Newest version first, and the newest file first for the same version.
    supported = sorted(
        (file for file in related if file.is_supported),
        key=lambda file: (_version_key(file.info.version), _modified(file.path)),
        reverse=True,
    )

    exact = None
    others = {}
    for file in supported:
        # Legacy or not has to be the same too. The two styles are installed in
        # different places, so mixing them could install a plugin twice.
        same_style = (file.info.type == LEGACY) == (plugin.type == LEGACY)
        if same_style and file.info.id == plugin.id and file.info.version == plugin.version:
            exact = exact or file
        else:
            # setdefault() keeps the first file when there are several copies.
            others.setdefault((file.info.id, file.info.version, file.info.type), file)
    return Match(exact, list(others.values()), only_unsupported=bool(related) and not supported)


def find_newest_version(match):
    """Return the newest version among the files for a plugin, "" if there are none."""
    newest = ""
    for file in [match.exact, *match.others]:
        if file and (not newest or is_newer(file.info.version, newest)):
            newest = file.info.version
    return newest


def is_newer(version, other):
    """True if "version" is a higher version number than "other"."""
    return _version_key(version) > _version_key(other)


def _version_key(version):
    """The numbers in a version, for comparing. "1.10.0-beta2" gives (1, 10).

    Leaves out what follows a "-" or "+", and zeros at the end, so that 1.10 and
    1.10.0 count as the same version.
    """
    numbers = [int(number) for number in re.findall(r"\d+", re.split(r"[-+]", version)[0])]
    while numbers and numbers[-1] == 0:
        numbers.pop()
    return tuple(numbers)


def _modified(path):
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0
