"""Helpers for Blender's extension system, shared by the updater and the modules.

Blender keeps a folder for each repository. Inside it, every installed extension
has its own folder, and ".blender_ext/index.json" is the downloaded list of what
the repository offers.
"""

import json
from pathlib import Path

import bpy


def run_operator(operator, *context, **arguments):
    """Run a Blender operator and return its error message, or "".

    "context" is for Blender's own options, such as 'INVOKE_DEFAULT', which runs
    an operator as if the user had clicked its button.

    Blender's extension installer can fail without raising an error, so also
    check the result on disk.
    """
    try:
        operator(*context, **arguments)
    except RuntimeError as error:  # Raised when the operator reports an error.
        return str(error).strip().removeprefix("Error: ")
    return ""


def start_sync(repository):
    """Ask Blender to download a repository's list, without waiting for it.

    Returns the error message, or "" if the download started.
    """
    # A timer has no window of its own, and this operator needs one.
    window = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=window):
        # 'INVOKE_DEFAULT' makes it run in the background. Without it, Blender
        # would freeze until the download is done.
        return run_operator(bpy.ops.extensions.repo_sync, 'INVOKE_DEFAULT', repo_directory=repository.directory)


def _index_path(repository):
    return Path(repository.directory) / ".blender_ext" / "index.json"


def modified_time(path):
    """When a file was last written, or None if it does not exist."""
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


def index_time(repository):
    """When the downloaded list was written, or None if there is none.

    Blender only replaces the file after a successful download, so a new time
    means that the download worked.
    """
    return modified_time(_index_path(repository))


def read_index(repository):
    """Return the downloaded list. Raises OSError or ValueError if it can't be read."""
    return json.loads(_index_path(repository).read_text(encoding="utf-8"))
