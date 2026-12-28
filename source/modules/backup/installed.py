"""Finds what is installed in this Blender.

Blender has two styles of add-ons:

    Extension      has a blender_manifest.toml and is installed in a repository.
                   Blender loads it as bl_ext.<repository>.<id>.
    Legacy add-on  the older style, a folder or a single .py file with a "bl_info"
                   dictionary in its code. Its id is the folder or file name.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import addon_utils
import bpy

from ...common.constants import MANIFEST_ID, MANIFEST_NAME, SHORT_NAME

OFFICIAL_HOST = "extensions.blender.org"

# Where an extension or plugin came from. Written to backups.
OFFICIAL = "official"
FOLDER = "local folder"  # Installed by hand, from a file.
REMOTE = "remote repository"
LOCAL = "local repository"

SOURCE_LABELS = {
    OFFICIAL: "Blender Extensions",
    FOLDER: "3rd party (Local Folder)",
    REMOTE: "3rd party (Remote Repository)",
    LOCAL: "3rd party (Local Repository)",
}

# The type of legacy add-ons in backups. Extensions use the type in their manifest.
LEGACY = "legacy add-on"


@dataclass(frozen=True)
class Extension:
    """An extension or legacy add-on, as it is written to a backup file."""

    id: str
    name: str
    version: str
    type: str  # "add-on", "theme", "asset-library" or LEGACY.
    enabled: bool
    source: str = FOLDER
    repository: str = ""  # Name of the repository, for the reader of the file.


@dataclass(frozen=True)
class InstalledCopy:
    """An installed Extension, and where it is."""

    info: Extension
    path: Path  # Its manifest, or the Python file with its bl_info.
    repository: str  # The module name of its repository, "" for a legacy add-on.

    @property
    def module_name(self):
        """The name that Blender loads it by."""
        if self.repository:
            return f"bl_ext.{self.repository}.{self.info.id}"
        return self.info.id


# --- Repositories -----------------------------------------------------------


def find_official_repository():
    """Return extensions.blender.org from Blender's repository list, or None.

    Goes by web address, because the user can rename a repository.
    """
    for repository in bpy.context.preferences.extensions.repos:
        if repository.use_remote_url and urlsplit(repository.remote_url).hostname == OFFICIAL_HOST:
            return repository
    return None


def find_local_repository():
    """Return the first repository for extensions installed from disk, or None.

    In a new Blender this is "User Default".
    """
    for repository in bpy.context.preferences.extensions.repos:
        if repository.enabled and not repository.use_remote_url and repository.source == 'USER':
            return repository
    return None


def _find_source(repository):
    if repository == find_official_repository():
        return OFFICIAL
    if repository.use_remote_url:
        return REMOTE
    # Blender's own "User Default" repository, where files are installed by hand.
    return FOLDER if repository.module == "user_default" else LOCAL


# --- Installed extensions and add-ons ---------------------------------------


def _is_enabled(repository, extension_id, extension_type):
    """True if the extension is turned on. Always False for themes."""
    preferences = bpy.context.preferences
    if extension_type == "add-on":
        return f"bl_ext.{repository.module}.{extension_id}" in preferences.addons
    if extension_type == "asset-library":
        library_id = f"{repository.module}.{extension_id}"
        return any(
            library.extension_id == library_id and library.enabled
            for library in preferences.filepaths.asset_libraries
        )
    return False


def list_installed(repository):
    """Return an InstalledCopy for everything installed in the repository."""
    copies = []
    source = _find_source(repository)
    # Each installed extension is a folder that contains a manifest.
    for path in Path(repository.directory).glob(f"*/{MANIFEST_NAME}"):
        try:
            manifest = tomllib.loads(path.read_text(encoding="utf-8"))
            info = Extension(
                id=manifest["id"],
                name=manifest["name"],
                version=manifest["version"],
                type=manifest["type"],
                enabled=_is_enabled(repository, manifest["id"], manifest["type"]),
                source=source,
                repository=OFFICIAL_HOST if source == OFFICIAL else repository.name,
            )
        except (OSError, KeyError, ValueError) as error:
            print(f"{SHORT_NAME}: skipped {path}: {error}")
            continue
        copies.append(InstalledCopy(info, path, repository.module))
    return _sorted_by_name(copies)


def list_plugins():
    """Return an InstalledCopy for each 3rd party plugin.

    That is everything except extensions from extensions.blender.org, add-ons
    that come with Blender, and EET itself.
    """
    official = find_official_repository()
    copies = _list_legacy()
    for repository in bpy.context.preferences.extensions.repos:
        # A 'SYSTEM' repository is read-only and comes with the Blender install.
        if repository.enabled and repository.source == 'USER' and repository != official:
            copies += list_installed(repository)
    return _sorted_by_name([copy for copy in copies if copy.info.id != MANIFEST_ID])


def find_plugin(plugin_id):
    """Return the InstalledCopy of a 3rd party plugin, or None.

    Ignores upper and lower case, because some plugins changed only that when
    they moved from legacy add-on to extension.
    """
    for copy in list_plugins():
        if copy.info.id.lower() == plugin_id.lower():
            return copy
    return None


def _list_legacy():
    # The first add-on folder is the one that comes with Blender.
    bundled_folder = addon_utils.paths()[0]
    copies = []
    # modules() reads the information of every add-on without running its code.
    for module in addon_utils.modules():
        path = Path(module.__file__)
        if module.__name__.startswith("bl_ext.") or path.is_relative_to(bundled_folder):
            continue
        info = read_bl_info(module.bl_info, module.__name__, enabled=module.__name__ in bpy.context.preferences.addons)
        copies.append(InstalledCopy(info, path, repository=""))
    return copies


def read_bl_info(bl_info, addon_id, enabled=False):
    """Make an Extension from a legacy add-on's bl_info dictionary."""
    version = bl_info.get("version", "")
    if isinstance(version, (tuple, list)):  # (1, 2, 3) becomes "1.2.3".
        version = ".".join(str(part) for part in version)
    return Extension(
        id=addon_id,
        name=str(bl_info.get("name", addon_id)),
        version=str(version),
        type=LEGACY,
        enabled=enabled,
    )


def _sorted_by_name(copies):
    return sorted(copies, key=lambda copy: copy.info.name.lower())
