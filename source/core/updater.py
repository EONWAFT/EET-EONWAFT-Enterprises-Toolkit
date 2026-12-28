"""Checks for other versions of the toolkit and stores the result in "state".

The panels draw from "state", and the buttons install what it holds.

Local folder: reads the zips in the folder, which is instant.
Online: asks Blender to download the release list, then waits for it on a timer,
so that Blender stays usable during the download.
"""

import time
from dataclasses import dataclass
from pathlib import Path

import bpy

from ..common.constants import SHORT_NAME, VERSION
from ..common.prefs import get_preferences
from . import repository
from .builds import Build, find_zips, parse_version


@dataclass
class UpdateState:
    """Result of the last check. Lives in memory only, it is not saved."""

    checked: bool = False  # False before the first check and during a download.
    problem: str = ""  # Why the check could not be done, empty if it was done.
    update: Build | None = None  # Highest version above the running one.
    rollback: Build | None = None  # Highest version below the running one.


@dataclass
class _Download:
    """What _wait_for_download() needs to know about the running download."""

    old_index_time: int | None = None
    gives_up_at: float = 0.0


state = UpdateState()
_download = _Download()


def check_for_updates():
    """Look for other versions with the method chosen in the preferences."""
    _cancel_timer(_wait_for_download)  # A new check replaces a running one.
    state.checked = True
    state.problem = ""
    state.update = None
    state.rollback = None

    preferences = get_preferences()
    if preferences is None:
        state.problem = "EET preferences not found"
    elif preferences.update_method == 'ONLINE':
        _check_online()
    else:
        _check_folder(preferences.update_folder)

    _redraw()


# --- Local folder -----------------------------------------------------------


def _check_folder(folder):
    if not folder:
        state.problem = "Choose an update folder in Settings"
        return
    if not Path(folder).is_dir():
        state.problem = "Update folder not found"
        return

    running = parse_version(VERSION)
    # The list goes from low to high, so the last match is the highest version.
    for build in find_zips(Path(folder)):
        version = parse_version(build.version)
        if version > running and build.supports_this_blender():
            state.update = build
        elif version < running:
            # Kept even if it does not support this Blender, so that the
            # preferences can say so.
            state.rollback = build


# --- Online -----------------------------------------------------------------


def _check_online():
    entry = repository.find()
    just_added = entry is None
    if just_added:
        # Runs when the user picks Online Repository. find() goes by the web
        # address, so an entry that is already there is not added twice.
        repository.add()
        entry = repository.find()

    if not entry.enabled:
        state.problem = "The EET repository is disabled in Blender"
    elif not bpy.app.online_access:
        # The user's choice in Preferences > System. Add-ons must respect it.
        state.problem = "Online access is turned off in Blender"
    else:
        state.checked = False
        _download.old_index_time = repository.index_time(entry)
        timeout = bpy.context.preferences.system.network_timeout
        _download.gives_up_at = time.monotonic() + timeout + 5
        if not just_added:  # Adding it already made Blender start the download.
            _start_download(entry)
        bpy.app.timers.register(_wait_for_download, first_interval=0.5, persistent=True)


def _start_download(entry):
    """Ask Blender to download the release list, without waiting for it."""
    # A timer has no window of its own, and this operator needs one.
    window = bpy.context.window_manager.windows[0]
    try:
        with bpy.context.temp_override(window=window):
            # 'INVOKE_DEFAULT' makes it run in the background. Without it,
            # Blender would freeze until the download is done.
            bpy.ops.extensions.repo_sync('INVOKE_DEFAULT', repo_directory=entry.directory)
    except RuntimeError as error:
        print(f"{SHORT_NAME}: {error}")


def _wait_for_download():
    """Timer: runs every half second until the release list is new, or time is up."""
    entry = repository.find()
    # Blender only replaces the file after a successful download.
    downloaded = entry is not None and repository.index_time(entry) != _download.old_index_time

    if entry is not None and not downloaded and time.monotonic() < _download.gives_up_at:
        return 0.5  # Run again in half a second.

    state.checked = True
    if downloaded:
        release = repository.read_release(entry)
        if release is None:
            state.problem = "No release for this Blender version"
        elif parse_version(release.version) > parse_version(VERSION):
            state.update = release
    else:
        state.problem = "Could not get the release list"
    _redraw()
    return None  # Ends the timer.


# --- Timers and drawing -----------------------------------------------------


def _redraw():
    """Ask Blender to redraw the editors that show the update status."""
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'VIEW_3D', 'PREFERENCES'}:
                area.tag_redraw()


def _run_check():
    check_for_updates()
    # Returning None ends the timer. Returning a number would repeat it.


def _cancel_timer(function):
    if bpy.app.timers.is_registered(function):
        bpy.app.timers.unregister(function)


def schedule_check(delay=0.0):
    """Run a check from a timer, outside the code that asks for it."""
    _cancel_timer(_run_check)
    # persistent=True keeps the timer if a .blend file is opened before it runs,
    # which happens when Blender is started by double-clicking a file.
    bpy.app.timers.register(_run_check, first_interval=delay, persistent=True)


def register():
    # Blender restricts bpy.context while add-ons are loading, so check later.
    schedule_check(delay=0.5)


def unregister():
    _cancel_timer(_run_check)
    _cancel_timer(_wait_for_download)
