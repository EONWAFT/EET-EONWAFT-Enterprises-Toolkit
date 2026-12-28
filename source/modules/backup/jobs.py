"""The list of things to install, and its copy on disk.

While an import runs, the part that is not done yet is saved to a file. If Blender
is closed or crashes, EET finds that file at the next start and offers to resume.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import bpy

from ...common.constants import ADDON_ID, SHORT_NAME
from .installed import FOLDER


@dataclass(frozen=True)
class Job:
    """One extension or plugin to install."""

    id: str
    name: str
    version: str
    type: str
    enabled: bool  # Turn it on after installing.
    source: str = FOLDER
    repository: str = ""
    backup_version: str = ""  # Differs from version if the user chose another one.
    file: str = ""  # The plugin's file. Empty means: from its repository.
    module: str = ""  # Module name of its repository, filled in when the import runs.
    waiting_for: str = ""  # What the user has to do before it can be installed.
    replace: bool = False  # The user chose to reinstall it.
    started: bool = False  # Blender was closed while this one was being installed.


def _progress_path(create=False):
    # Blender's folder for files that belong to an extension. It is separate for
    # each Blender install and stays when EET is updated.
    return Path(bpy.utils.extension_path_user(ADDON_ID, create=create)) / "unfinished_import.json"


def save_unfinished(jobs):
    """Write the jobs that are left, or remove the file if there are none."""
    try:
        if jobs:
            path = _progress_path(create=True)
            path.write_text(json.dumps([asdict(job) for job in jobs], indent=2), encoding="utf-8")
        else:
            _progress_path().unlink(missing_ok=True)
    except OSError as error:
        # The import itself can go on, only resuming would not work.
        print(f"{SHORT_NAME}: could not save the import progress: {error}")


def load_unfinished():
    """Return the jobs left by an interrupted import, or an empty list."""
    try:
        # ** passes the entries of the dictionary as named arguments.
        return [Job(**entry) for entry in json.loads(_progress_path().read_text(encoding="utf-8"))]
    except FileNotFoundError:
        return []
    except (OSError, TypeError, ValueError) as error:
        print(f"{SHORT_NAME}: could not read the import progress: {error}")
        return []
