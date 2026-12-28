"""Saves and restores the extension repositories that the user added to Blender.

A remote repository has a web address, a local one is only a folder. Access keys
are never saved, so the user has to enter them again after an import.
"""

import os
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import bpy

from ...common.constants import MANIFEST_NAME
from .installed import LOCAL, REMOTE, find_official_repository
from .report import RepositoryRow


@dataclass(frozen=True)
class RepositoryEntry:
    """One repository, as it is written to repositories.json."""

    name: str
    source: str  # REMOTE or LOCAL.
    module: str  # Blender's internal name for it. Its folder can have the same name.
    remote_url: str
    is_url_cut: bool  # The address had a part that can hold an access key.
    use_custom_directory: bool
    custom_directory: str
    enabled: bool
    use_sync_on_startup: bool
    use_cache: bool
    needs_access_key: bool


# The settings that are compared with an existing repository, and their names.
_COMPARED = {
    "name": "name",
    "source": "type",
    "remote_url": "address",
    "use_custom_directory": "folder",
    "custom_directory": "folder",
    "enabled": "enabled",
    "use_sync_on_startup": "check for updates on startup",
    "use_cache": "clean files after install",
    "needs_access_key": "requires access key",
}


@dataclass
class Plan:
    """What an import does with one repository. Made by the import dialog."""

    entry: RepositoryEntry
    row: RepositoryRow
    existing: str = ""  # Module of the repository that it matches, "" if none.
    differences: tuple[str, ...] = ()
    replace: bool = False  # Change the existing one to the settings in the backup.


# --- Saving -----------------------------------------------------------------


def list_custom():
    """Return the repositories that don't come with Blender."""
    official = find_official_repository()
    return [
        repository for repository in bpy.context.preferences.extensions.repos
        if repository.source == 'USER' and repository != official and repository.module != "user_default"
    ]


def make_entry(repository):
    """Copy the settings of a repository, without its access key."""
    url, is_url_cut = _cut_url(repository.remote_url) if repository.use_remote_url else ("", False)
    use_custom_directory = repository.use_custom_directory
    return RepositoryEntry(
        name=repository.name,
        source=REMOTE if repository.use_remote_url else LOCAL,
        module=repository.module,
        remote_url=url,
        is_url_cut=is_url_cut,
        use_custom_directory=use_custom_directory,
        # Without a custom folder, Blender chooses one inside its own folder. That
        # is different for each install, so it is not saved.
        custom_directory=repository.custom_directory if use_custom_directory else "",
        enabled=repository.enabled,
        use_sync_on_startup=repository.use_sync_on_startup,
        use_cache=repository.use_cache,
        needs_access_key=repository.use_access_token,
    )


def _cut_url(url):
    """Remove the parts of an address that can hold a key. Returns (url, was cut).

    For example https://user:key@example.com/index.json?token=key
    """
    parts = urlsplit(url)
    host = parts.netloc.rpartition("@")[2]
    if host == parts.netloc and not parts.query and not parts.fragment:
        return url, False
    return urlunsplit((parts.scheme, host, parts.path, "", "")), True


def read_entry(data):
    """Make a RepositoryEntry from a dictionary in repositories.json."""
    # KeyError if a setting is missing, TypeError if it is of the wrong kind.
    entry = RepositoryEntry(**{field.name: data[field.name] for field in fields(RepositoryEntry)})
    for field in fields(RepositoryEntry):
        if not isinstance(getattr(entry, field.name), field.type):
            raise TypeError(field.name)
    if entry.source not in {REMOTE, LOCAL} or not entry.module.isidentifier():
        raise ValueError(entry.name)
    return entry


def make_row(entry):
    location = entry.remote_url or entry.custom_directory or "Blender's own folder"
    row = RepositoryRow(entry.name, entry.source, location)
    if entry.needs_access_key or entry.is_url_cut:
        row.needs_key = True
        row.note = _describe_key(entry)
    return row


def _describe_key(entry):
    notes = []
    if entry.needs_access_key:
        notes.append("its access key is not in the backup")
    if entry.is_url_cut:
        notes.append("its address was shortened, because the removed part can hold an access key")
    return "; ".join(notes)


# --- Comparing --------------------------------------------------------------


def make_plan(entry):
    """Compare a repository in a backup with the ones in this Blender."""
    plan = Plan(entry, RepositoryRow(entry.name, entry.source, make_row(entry).location))
    existing = _find_match(entry)
    if existing is not None:
        current = make_entry(existing)
        plan.existing = existing.module
        # A dictionary keeps the order and drops the second "folder".
        plan.differences = tuple(dict.fromkeys(
            label for name, label in _COMPARED.items()
            if _comparable(getattr(entry, name)) != _comparable(getattr(current, name))
        ))
    return plan


def _comparable(value):
    # normcase() ignores the difference between C:\Plugins and c:/plugins on
    # Windows. rstrip() ignores a slash at the end.
    return os.path.normcase(value).rstrip("\\/") if isinstance(value, str) else value


def _find_match(entry):
    """Return the repository with the same address or folder, else the same name."""
    same_name = None
    for repository in list_custom():
        current = make_entry(repository)
        place = current.remote_url or current.custom_directory
        if place and _comparable(place) == _comparable(entry.remote_url or entry.custom_directory):
            return repository
        if current.name.lower() == entry.name.lower():
            same_name = repository
    return same_name


def find(module):
    """Return the repository with this module name, or None."""
    for repository in bpy.context.preferences.extensions.repos:
        if repository.module == module:
            return repository
    return None


def find_module(name, source):
    """Return the module name of a repository with this name, or ""."""
    for repository in list_custom():
        if repository.name == name and repository.use_remote_url == (source == REMOTE):
            return repository.module
    return ""


def find_version_in_folder(entry, extension_id):
    """Return the version of an extension in a local repository's folder, or ""."""
    if not entry.use_custom_directory:
        return ""
    path = Path(bpy.path.abspath(entry.custom_directory), extension_id, MANIFEST_NAME)
    try:
        return str(tomllib.loads(path.read_text(encoding="utf-8"))["version"])
    except (OSError, KeyError, ValueError):
        return ""


# --- Access keys ------------------------------------------------------------


def is_key_missing(module):
    """True if the repository requires an access key and has none."""
    repository = find(module)
    return repository is not None and repository.use_access_token and not repository.access_token


def set_access_key(module, key):
    """Save the key in Blender's own setting for the repository."""
    repository = find(module)
    if repository is not None:
        repository.access_token = key
        # Tells Blender to save the preferences on exit.
        bpy.context.preferences.is_dirty = True


# --- Restoring --------------------------------------------------------------


def restore(plans):
    """Add or change the repositories and fill in the rows of the report.

    Returns {name in the backup: module name in this Blender}. Blender can change
    the module name if another repository already uses it.
    """
    modules = {}
    for plan in plans:
        try:
            repository = _restore_one(plan)
        except (RuntimeError, TypeError, ValueError) as error:
            plan.row.result = "not added"
            plan.row.note = str(error)
            continue
        if repository is None:
            continue
        modules[plan.entry.name] = repository.module
        if repository.use_access_token and not repository.access_token:
            plan.row.needs_key = True  # importer.py asks for it next.
    if any(plan.row.result in {"added", "replaced"} for plan in plans):
        # Tells Blender to save the preferences on exit.
        bpy.context.preferences.is_dirty = True
    return modules


def _restore_one(plan):
    entry, row = plan.entry, plan.row
    existing = find(plan.existing) if plan.existing else None
    if existing is not None and not plan.replace:
        row.result = "skipped"
        if plan.differences:
            row.note = "kept as it is, different from the backup: " + ", ".join(plan.differences)
        else:
            row.note = "already there with the same settings"
        return existing

    folder = entry.custom_directory
    if entry.use_custom_directory and not Path(bpy.path.abspath(folder)).is_dir():
        if entry.source == LOCAL:
            row.result = "not added"
            row.note = f"folder not found on this computer: {folder}"
            return None
        # The files of a remote repository can be downloaded to any folder.
        folder = ""
        add_note(row, f"uses Blender's own folder, because this one was not found: {entry.custom_directory}")

    if existing is None:
        row.result = "added"
        repository = bpy.context.preferences.extensions.repos.new(
            name=entry.name,
            module=entry.module,
            custom_directory=folder,
            remote_url=entry.remote_url,
            source='USER',
        )
        is_new_address = True
    else:
        row.result = "replaced"
        repository = existing
        repository.name = entry.name
        is_new_address = _cut_url(repository.remote_url)[0] != entry.remote_url
        if is_new_address:
            # Never send the key of one server to another.
            repository.access_token = ""
            repository.remote_url = entry.remote_url
        repository.use_remote_url = entry.source == REMOTE
        repository.custom_directory = folder
        repository.use_custom_directory = bool(folder)

    repository.use_access_token = entry.needs_access_key
    repository.use_sync_on_startup = entry.use_sync_on_startup
    repository.use_cache = entry.use_cache
    repository.enabled = entry.enabled
    if entry.is_url_cut and is_new_address:
        add_note(row, "check its address, the part that can hold an access key was not saved")
        row.needs_key = True
    return repository


def add_note(row, note):
    row.note = f"{row.note}; {note}" if row.note else note
