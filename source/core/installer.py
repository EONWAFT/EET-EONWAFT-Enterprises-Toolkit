"""Replaces the installed toolkit with another version, without a restart.

Every function here belongs to the version being replaced and keeps running
after the swap. Do not add imports inside the functions: they would load the new
version's files.
"""

import contextlib
from functools import partial
from pathlib import Path

import addon_utils
import bpy

from ..common.constants import ADDON_ID, MANIFEST_ID, MANIFEST_NAME, MANIFEST_PATH, SHORT_NAME, VERSION
from ..common.extensions import run_operator
from ..common.prefs import get_preferences
from ..common.ui import show_popup
from . import repository
from .builds import is_intact, read_installed_version

# "bl_ext.user_default.eet_eonwaft_enterprises_toolkit" -> "user_default", the
# extension repository that EET is installed in.
INSTALLED_IN = ADDON_ID.split(".")[1]


def schedule_install(build):
    """Install the build as soon as the button that asked for it has finished.

    Installing unregisters every EET class, including the operator behind that
    button. Removing an operator while it runs can crash Blender, so the work is
    left to a timer. partial() stores the argument, as timers pass none.
    """
    install = _install_release if build.path is None else _install_zip
    bpy.app.timers.register(partial(install, build), first_interval=0.1)


def _install_zip(build):
    """Install a zip from the update folder.

    Blender's installer turns the old version off, removes its code from memory,
    swaps the files and turns the new version on. The saved preferences stay.
    """
    # The file may have been changed or deleted since the check.
    if not is_intact(build):
        _show_error(f"{build.path.name} is missing, damaged or has changed. Check for updates again.")
        return

    details = run_operator(
        bpy.ops.extensions.package_install_files,
        filepath=str(build.path),
        repo=INSTALLED_IN,
        enable_on_install=True,
    )
    _report_result(build, details)


def _install_release(build):
    """Download and install the current release from the EET repository."""
    entry = repository.find()
    if entry is None or not bpy.app.online_access:
        _show_error("The EET repository or online access was turned off. Check for updates again.")
        return
    directory, module = entry.directory, entry.module

    # Refresh the list first. Its download link only works while that release
    # is the latest one, and a newer one may have come out since the check.
    details = run_operator(bpy.ops.extensions.repo_sync, repo_directory=directory)
    build = repository.read_release(entry) or build

    if module == INSTALLED_IN:
        details = run_operator(
            bpy.ops.extensions.package_install,
            repo_directory=directory,
            pkg_id=MANIFEST_ID,
            enable_on_install=True,
        ) or details
        _report_result(build, details)
    else:
        _move_to_repository(directory, module, build)


def _move_to_repository(directory, module, build):
    """Install the release in the EET repository and remove the copy that is running.

    Blender names an add-on after its repository, so a copy installed from a zip
    and a copy from the EET repository are two add-ons with separate settings.
    This runs once, on the first online update of a copy installed from a zip.
    """
    new_id = f"bl_ext.{module}.{MANIFEST_ID}"

    # 1. Put the new copy on disk, still turned off.
    details = run_operator(
        bpy.ops.extensions.package_install,
        repo_directory=directory,
        pkg_id=MANIFEST_ID,
        enable_on_install=False,
    )
    if read_installed_version(Path(directory) / MANIFEST_ID / MANIFEST_NAME) != build.version:
        _show_error(f"EET {build.version} was not installed.", details)
        return

    # 2. Swap. Both copies use the same class names, so only one can be on.
    # default_set=False keeps the old copy's saved settings for now.
    settings = _read_settings(get_preferences())
    addon_utils.disable(ADDON_ID, default_set=False)
    if addon_utils.enable(new_id, default_set=True) is None:
        addon_utils.enable(ADDON_ID, default_set=True)
        _show_error(f"EET {build.version} could not start. EET {VERSION} is still installed.")
        return

    # 3. Hand over the settings, then remove the old copy.
    _write_settings(bpy.context.preferences.addons[new_id].preferences, settings)
    for old in bpy.context.preferences.extensions.repos:
        if old.module == INSTALLED_IN:
            run_operator(bpy.ops.extensions.package_uninstall, repo_directory=old.directory, pkg_id=MANIFEST_ID)
            break


# --- Settings ---------------------------------------------------------------


def _read_settings(group):
    """Copy settings into a dictionary, with one inside it for each module.

    A PointerProperty is a group of settings, and a CollectionProperty is a list
    of groups. Both are read by calling this function again for each group.
    """
    settings = {}
    for prop in group.bl_rna.properties:
        if not prop.is_runtime:
            continue  # Built into Blender, not declared by EET.
        value = getattr(group, prop.identifier)
        if prop.type == 'POINTER':
            value = _read_settings(value)
        elif prop.type == 'COLLECTION':
            value = [_read_settings(item) for item in value]
        settings[prop.identifier] = value
    return settings


def _write_settings(group, settings):
    """Apply the dictionary. Skips settings that the new version does not have."""
    for name, value in settings.items():
        if not hasattr(group, name):
            continue
        if isinstance(value, dict):
            _write_settings(getattr(group, name), value)
        elif isinstance(value, list):
            collection = getattr(group, name)
            collection.clear()
            for item in value:
                _write_settings(collection.add(), item)
        else:
            # TypeError: the setting exists but no longer accepts this value.
            with contextlib.suppress(TypeError):
                setattr(group, name, value)


# --- Results ----------------------------------------------------------------


def _is_running():
    _enabled_in_preferences, loaded = addon_utils.check(ADDON_ID)
    return loaded


def _report_result(build, details):
    """Show an error if the build is not the one that is now running."""
    # The installer can fail without raising an error, so look at the result.
    installed = read_installed_version(MANIFEST_PATH)
    if installed == VERSION and not _is_running():
        # The files were not replaced, but the old version was already off.
        addon_utils.enable(ADDON_ID, default_set=True)

    if installed != build.version:
        _show_error(f"EET {build.version} was not installed.", details)
    elif not _is_running():
        _show_error(
            f"EET {build.version} was installed but could not start.",
            f"Install another version by hand, for example {VERSION}.",
            details,
        )


def _show_error(*messages):
    """Show a popup, and print the same text to the system console."""
    lines = [line for message in messages for line in message.splitlines() if line]
    print(f"{SHORT_NAME}:", *lines, sep="\n    ")

    show_popup("EET update failed", lines, icon='ERROR')
