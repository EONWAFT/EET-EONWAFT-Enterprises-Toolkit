"""The EET entry in Blender's own list of extension repositories.

Blender calls an online source of extensions a "remote repository": a web
address of an index.json file that lists zips. Blender downloads that file into
the repository's folder, and this file reads the downloaded copy.
"""

import json
from pathlib import Path

import bpy

from ..common.constants import MANIFEST_ID, REPOSITORY_INDEX_URL, REPOSITORY_NAME
from .builds import Build, parse_version


def find():
    """Return EET's entry in Blender's repository list, or None."""
    for repository in bpy.context.preferences.extensions.repos:
        if repository.use_remote_url and repository.remote_url == REPOSITORY_INDEX_URL:
            return repository
    return None


def add():
    """Add EET's entry, as Preferences > Extensions > Repositories > + would.

    If online access is on, Blender also starts downloading the release list.
    """
    bpy.ops.preferences.extension_repo_add(
        name=REPOSITORY_NAME,
        remote_url=REPOSITORY_INDEX_URL,
        type='REMOTE',
        # Blender's own start-up check skips repositories that nothing is
        # installed from yet, and does not run at every start. EET checks itself.
        use_sync_on_startup=False,
    )


def _index_path(repository):
    # Where Blender keeps its downloaded copy of index.json.
    return Path(repository.directory) / ".blender_ext" / "index.json"


def index_time(repository):
    """When the downloaded copy was written, or None if there is none."""
    try:
        return _index_path(repository).stat().st_mtime_ns
    except OSError:
        return None


def read_release(repository):
    """Return the highest release that supports this Blender, or None."""
    try:
        index = json.loads(_index_path(repository).read_text(encoding="utf-8"))
        builds = [
            Build.from_manifest(entry)
            for entry in index["data"]
            if entry["id"] == MANIFEST_ID
        ]
    except (OSError, KeyError, ValueError):
        return None

    return max(
        (build for build in builds if build.supports_this_blender()),
        key=lambda build: parse_version(build.version),
        default=None,
    )
