"""Writes and reads backups.

Every export makes a new folder inside the backup folder, with one file for each
element. All .json files are text and can be opened in any text editor:

    Backup_01_Blender_5.3.0_2026-12-28/
        export_log.txt   the report of the export, see logs.py
        backup.json      when and where the backup was made, and what is in it
        extensions.json  the extensions installed from extensions.blender.org
        plugins.json     the 3rd party plugins, only a list and not their files
        repositories.json  the repositories that the user added, without access keys

Later elements get their own file here. Some will be plain copies of Blender's own
files, such as the startup file. Never write repository access keys to a backup.
"""

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from functools import partial
from pathlib import Path

import bpy

from ...common.constants import SHORT_NAME, VERSION
from .installed import FOLDER, LEGACY, OFFICIAL, SOURCE_LABELS, Extension
from .repositories import RepositoryEntry, read_entry

INFO_NAME = "backup.json"
EXTENSIONS_NAME = "extensions.json"
PLUGINS_NAME = "plugins.json"
REPOSITORIES_NAME = "repositories.json"

FILE_FORMAT = "eet-setup-backup"

# Raise this only when an older EET could no longer read a backup correctly.
# Version 1 was the single file made by EET 0.0.6.
FORMAT_VERSION = 2


class BackupError(Exception):
    """The backup can't be used. The text says why and is shown to the user."""


@dataclass(frozen=True)
class BackupInfo:
    """The contents of a backup.json, and the folder it is in."""

    path: Path
    format_version: int
    blender_version: str
    created: str  # For example "2026-12-28T14:30:05".


@dataclass(frozen=True)
class BackupContents:
    """What is in a backup. Parts that were not backed up are empty."""

    extensions: list[Extension] = field(default_factory=list)
    plugins: list[Extension] = field(default_factory=list)
    repositories: list[RepositoryEntry] = field(default_factory=list)


def folder_problem(folder):
    """Return why the backup folder can't be used, or "" if it can."""
    if not folder:
        return "Choose a backup folder first"
    if not Path(bpy.path.abspath(folder)).is_dir():
        return "Backup folder not found"
    return ""


# --- Writing ----------------------------------------------------------------


def write(folder, extensions, plugins, repositories):
    """Save a new backup and return its folder. Raises OSError if that fails.

    Pass None for a part that should not be in the backup.
    """
    now = datetime.now()
    blender_version = ".".join(str(part) for part in bpy.app.version)
    parent = Path(bpy.path.abspath(folder))
    # :02 writes the number with at least two digits.
    path = parent / f"Backup_{_next_number(parent):02}_Blender_{blender_version}_{now:%Y-%m-%d}"
    path.mkdir()

    contents = []
    if extensions is not None:
        # asdict() turns an Extension into a dictionary.
        _write_json(path / EXTENSIONS_NAME, [asdict(extension) for extension in extensions])
        contents.append(EXTENSIONS_NAME)
    if plugins is not None:
        _write_json(path / PLUGINS_NAME, [asdict(plugin) for plugin in plugins])
        contents.append(PLUGINS_NAME)
    if repositories is not None:
        _write_json(path / REPOSITORIES_NAME, [asdict(entry) for entry in repositories])
        contents.append(REPOSITORIES_NAME)

    # Written last. A backup that was interrupted has no backup.json, so the
    # import does not offer it.
    _write_json(path / INFO_NAME, {
        "format": FILE_FORMAT,
        "format_version": FORMAT_VERSION,
        "eet_version": VERSION,
        "blender_version": blender_version,
        "created": now.isoformat(timespec="seconds"),
        "contents": contents,
    })
    return path


def _next_number(parent):
    """Return one more than the highest number of the backups in the folder."""
    matches = [re.match(r"Backup_(\d+)_", path.name) for path in parent.iterdir() if path.is_dir()]
    return max((int(match[1]) for match in matches if match), default=0) + 1


def _write_json(path, data):
    # ensure_ascii=False keeps letters such as "é" readable in the file.
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# --- Reading ----------------------------------------------------------------


def find_backups(folder):
    """Return a BackupInfo for each backup in the folder, newest first."""
    backups = []
    for path in Path(bpy.path.abspath(folder)).glob(f"*/{INFO_NAME}"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data["format"] != FILE_FORMAT:
                continue  # Some other program's backup.json.
            backups.append(BackupInfo(
                path=path.parent,
                format_version=int(data["format_version"]),
                blender_version=str(data["blender_version"]),
                created=str(data["created"]),
            ))
        except (OSError, KeyError, TypeError, ValueError) as error:
            print(f"{SHORT_NAME}: skipped {path}: {error}")
    # Dates written as year-month-day sort correctly as text.
    return sorted(backups, key=lambda backup: backup.created, reverse=True)


def read(backup):
    """Return the BackupContents. Raises BackupError if the backup can't be used."""
    if backup.format_version > FORMAT_VERSION:
        raise BackupError("Made by a newer version of EET. Update EET first")
    return BackupContents(
        extensions=_read_list(backup.path / EXTENSIONS_NAME, partial(_read_extension, OFFICIAL)),
        plugins=_read_list(backup.path / PLUGINS_NAME, partial(_read_extension, FOLDER)),
        repositories=_read_list(backup.path / REPOSITORIES_NAME, read_entry),
    )


def _read_list(path, read_item):
    """Read one file. "read_item" is the function that reads one entry of the list."""
    try:
        return [read_item(entry) for entry in json.loads(path.read_text(encoding="utf-8"))]
    except FileNotFoundError:
        return []  # This part was not backed up.
    except OSError as error:
        raise BackupError(f"Could not open {path.name}: {error.strerror}") from error
    except (KeyError, TypeError, ValueError) as error:
        raise BackupError(f"{path.name} is damaged or was edited incorrectly") from error


def _read_extension(default_source, entry):
    # Backups made before EET 0.0.10 don't have a source.
    source = entry.get("source", default_source)
    if source not in SOURCE_LABELS:
        raise ValueError(source)
    extension = Extension(
        id=str(entry["id"]),
        name=str(entry["name"]),
        version=str(entry["version"]),
        type=str(entry["type"]),
        enabled=bool(entry["enabled"]),
        source=source,
        repository=str(entry.get("repository", "")),
    )
    # Extension ids can only have letters, digits and underscores. Anything else
    # did not come from EET. The id of a legacy add-on is a folder name, which can
    # have other characters. EET only compares it and never uses it as a path.
    if extension.type != LEGACY and not extension.id.isidentifier():
        raise ValueError(extension.id)
    return extension
