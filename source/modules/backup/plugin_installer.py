"""Installs one 3rd party plugin from its file."""

import sys
import traceback
from pathlib import Path

import addon_utils
import bpy

from ...common.extensions import modified_time, run_operator
from .installed import LEGACY, LOCAL, find_local_repository, find_plugin


def install(job):
    """Install the plugin and check the result. Returns what went wrong, or ""."""
    if not Path(job.file).is_file():
        return f"file not found: {job.file}"

    old = find_plugin(job.id)
    if old and (old.info.type == LEGACY) != (job.type == LEGACY):
        # Both would then be installed next to each other.
        return f"already installed as {old.info.type}, remove that one first"
    old_time = modified_time(old.path) if old else None

    # A timer has no window of its own. Plugins may expect one, for example to
    # show a popup.
    window = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=window):
        details = _install_legacy(job, old) if job.type == LEGACY else _install_extension(job, old)

    new = find_plugin(job.id)
    # Installing always writes the files again, also for the same version.
    if new is None or new.info.version != job.version or modified_time(new.path) == old_time:
        return details or "could not be installed"
    if job.enabled and not new.info.enabled:
        return f"installed, but could not be enabled. {details}".strip()
    return ""


def enable(copy):
    """Turn on an installed add-on. Returns the error message, or ""."""
    errors = []

    def handle_error(error):
        traceback.print_exc()
        errors.append(str(error))

    addon_utils.enable(copy.module_name, default_set=True, handle_error=handle_error)
    return errors[0] if errors else ""


def _install_extension(job, old):
    # Replace a plugin where it is, so that it doesn't get a second copy.
    if old:
        repository = old.repository
    elif job.source == LOCAL and job.module:
        repository = job.module  # Back into the local repository that it was in.
    else:
        local = find_local_repository()
        if local is None:
            return "Blender has no local repository to install into"
        repository = local.module
    return run_operator(
        bpy.ops.extensions.package_install_files,
        filepath=job.file,
        repo=repository,
        enable_on_install=job.enabled,
    )


def _install_legacy(job, old):
    was_enabled = old is not None and old.info.enabled
    if was_enabled:
        # default_set=False keeps the plugin's saved settings.
        addon_utils.disable(old.info.id, default_set=False)
        _forget_code(old.info.id)

    # Blender's installer types the plugin's name into the search box of the
    # Add-ons page, which would hide EET there. Put everything back afterwards.
    window_manager = bpy.context.window_manager
    view = bpy.context.preferences.view
    search = window_manager.addon_search
    category = window_manager.addon_filter
    enabled_only = view.show_addons_enabled_only
    try:
        details = run_operator(bpy.ops.preferences.addon_install, filepath=job.file, overwrite=True)
    finally:
        window_manager.addon_search = search
        window_manager.addon_filter = category
        view.show_addons_enabled_only = enabled_only

    # Also after a failed install, to turn the old version on again.
    copy = find_plugin(job.id)
    if copy and (job.enabled or was_enabled):
        details = enable(copy) or details
    return details


def _forget_code(module_name):
    """Remove a plugin's code from memory, so that Python loads the new files."""
    for name in list(sys.modules):
        if name == module_name or name.startswith(module_name + "."):
            del sys.modules[name]
