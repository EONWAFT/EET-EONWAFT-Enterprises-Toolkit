"""Runs an import: installs the jobs one by one.

Blender can't redraw while Python code runs. The work is therefore cut into
steps, and a timer runs one step at a time. Between steps Blender redraws, so the
Backup section can show the progress. During one install Blender does not respond.
"""

from collections.abc import Generator
from dataclasses import dataclass, field, replace

import bpy

from ...common.constants import SHORT_NAME
from ...common.extensions import index_time, modified_time, read_index, run_operator
from . import jobs as job_file
from . import plugin_installer
from .installed import find_official_repository, find_plugin, list_installed
from .jobs import Job
from .status import status


@dataclass
class _ImportState:
    """The running import. "steps" is None when nothing is running."""

    steps: Generator | None = None
    is_paused: bool = False  # Waiting for the user to click Continue.
    use_pauses: bool = True
    installed: int = 0
    skipped: int = 0
    problems: list[str] = field(default_factory=list)


_state = _ImportState()

# What an interrupted import left behind. Read once, when the module starts.
_unfinished: list[Job] = []


def is_running():
    return _state.steps is not None


def is_paused():
    return _state.is_paused


def get_unfinished():
    return _unfinished


def why_not_ready():
    """Return why extensions.blender.org can't be used now, or "" if it can."""
    repository = find_official_repository()
    if repository is None:
        return "Blender's repository list has no extensions.blender.org"
    if not repository.enabled:
        return "The extensions.blender.org repository is disabled"
    if not bpy.app.online_access:
        return "Online access is turned off in Blender"
    return ""


# --- Starting and stopping --------------------------------------------------


def refresh_unfinished():
    """Look for an interrupted import."""
    global _unfinished
    _unfinished = job_file.load_unfinished()


def discard_unfinished():
    job_file.save_unfinished([])
    refresh_unfinished()


def start(jobs, skipped=0, problems=()):
    """Install the jobs in the background.

    "skipped" and "problems" are what the dialog already left out. They are only
    used for the summary at the end.
    """
    global _state, _unfinished
    _state = _ImportState(skipped=skipped, problems=list(problems))
    _unfinished = []
    status.show("Starting the import...", icon='TIME')
    # Calling a function that contains "yield" does not run it yet. It returns a
    # generator, and each next() runs it up to the following yield.
    _state.steps = _import_steps(jobs)
    # persistent=True keeps the timer if a .blend file is opened meanwhile.
    bpy.app.timers.register(_run_next_step, first_interval=0.1, persistent=True)


def continue_import(use_pauses):
    """End a pause. With use_pauses=False there are no more pauses after it."""
    _state.use_pauses = use_pauses
    _state.is_paused = False


def cancel():
    """Stop after the current step. Called when the module is turned off."""
    if is_running():
        _state.steps = None
        _state.is_paused = False
        status.show("Import stopped", ["The Backup module was turned off."])
    if bpy.app.timers.is_registered(_run_next_step):
        bpy.app.timers.unregister(_run_next_step)


def _run_next_step():
    """Timer: run one step, then ask to be called again until there are none."""
    steps = _state.steps
    if steps is None:
        return None
    if _state.is_paused:
        return 0.2  # Look again in a moment.
    try:
        next(steps)
    except StopIteration:  # The generator reached its end.
        _state.steps = None
    except Exception:
        # Without this, an unexpected error would leave the buttons greyed out.
        _state.steps = None
        refresh_unfinished()
        status.show("Import stopped", ["Unexpected error. Details are in the system console."], icon='ERROR')
        raise  # Blender prints the error to the console and ends the timer.
    return 0.1 if is_running() else None


# --- The steps --------------------------------------------------------------


def _import_steps(jobs):
    job_file.save_unfinished(jobs)

    unavailable = {}
    official_jobs = [job for job in jobs if not job.file]
    if official_jobs:
        status.show("Refreshing the list of extensions...", icon='TIME')
        yield
        unavailable = _find_unavailable(official_jobs)

    for index, job in enumerate(jobs):
        status.show(
            f"Installing {index + 1} of {len(jobs)}: {job.name}",
            ["Don't close Blender until the import is finished."],
            icon='TIME',
        )
        yield

        # Save first that this one was started, in case Blender closes during it.
        job_file.save_unfinished([replace(job, started=True), *jobs[index + 1:]])
        if job.id in unavailable and not job.file:
            was_installed = False
            _state.problems.append(f"{job.name}: {unavailable[job.id]}")
        else:
            was_installed = _run_job(job)
        job_file.save_unfinished(jobs[index + 1:])

        is_last = index == len(jobs) - 1
        if was_installed and job.file and job.enabled and _state.use_pauses and not is_last:
            # Blender doesn't tell add-ons whether another one opened a popup, so
            # let the user say when to go on. _run_next_step() does the waiting.
            _state.is_paused = True
            status.show(
                f"Paused after {job.name} ({index + 1} of {len(jobs)})",
                [
                    "If it opened a popup, answer that first. Then click Continue.",
                    "If it asks for a restart, wait until the import is finished.",
                ],
                icon='PAUSE',
            )
            yield

    _show_summary()


def _find_unavailable(jobs):
    """Refresh the official list. Returns {id: reason} for what can't be installed."""
    problem = why_not_ready()  # Something may have changed since the dialog.
    if not problem:
        repository = find_official_repository()
        old_time = index_time(repository)
        # The installer looks up each download link in this list. It is missing
        # in a new Blender, and may be out of date in an older one.
        run_operator(bpy.ops.extensions.repo_sync, repo_directory=repository.directory)
        if index_time(repository) == old_time:
            problem = "could not download the list of extensions, check your internet connection"
    if problem:
        return {job.id: problem for job in jobs}

    index = read_index(repository)
    available = {entry["id"] for entry in index["data"]}
    unavailable = {job.id: "not available for this Blender version" for job in jobs if job.id not in available}
    for entry in index.get("blocklist", []):
        unavailable[entry["id"]] = "blocked by extensions.blender.org"
    return unavailable


def _find_installed(job):
    """Return the InstalledCopy that this job would replace, or None."""
    if job.file:
        return find_plugin(job.id)
    repository = find_official_repository()
    copies = list_installed(repository) if repository else []
    return next((copy for copy in copies if copy.info.id == job.id), None)


def _run_job(job):
    """Install one job. Returns True if something was installed."""
    # Look at what is there now, not at what was there when the import began. This
    # is what makes it safe to resume.
    installed = _find_installed(job)
    if installed and _is_done(job, installed):
        _state.skipped += 1
        # Blender may have closed after copying the files but before turning it on.
        if job.started and job.enabled and not installed.info.enabled:
            plugin_installer.enable(installed)
        return False

    problem = plugin_installer.install(job) if job.file else _install_official(job, installed)
    if problem:
        _state.problems.append(f"{job.name}: {problem}")
    else:
        _state.installed += 1
    # A plugin with a problem may have opened a popup too.
    return True


def _is_done(job, installed):
    if not job.replace:
        return True  # Already there, and the user did not ask to replace it.
    # A reinstall that was interrupted. For a plugin, the version shows whether the
    # new files are there. An extension from extensions.blender.org gets the latest
    # version, which can't be compared, so that one is simply installed again.
    return job.started and bool(job.file) and installed.info.version == job.version


def _install_official(job, old):
    """Install the latest version. Returns what went wrong, or ""."""
    repository = find_official_repository()
    if repository is None:
        return "the repository was removed"

    old_time = modified_time(old.path) if old else None
    details = run_operator(
        bpy.ops.extensions.package_install,
        repo_directory=repository.directory,
        pkg_id=job.id,
        enable_on_install=job.enabled,
    )
    new = _find_installed(job)
    # Installing always writes the files again, also for the same version.
    if new is None or modified_time(new.path) == old_time:
        # Blender does not pass on the reason when Python starts the install.
        return details or "could not be downloaded or installed"
    if job.enabled and not new.info.enabled:
        return "installed, but could not be enabled"
    return ""


def _show_summary():
    lines = [f"Installed or reinstalled: {_state.installed}", f"Skipped: {_state.skipped}"]
    if _state.problems:
        lines.append(f"Not installed or with problems: {len(_state.problems)}")
        # An error can have several lines, and a label shows only one.
        lines += [line for problem in _state.problems for line in problem.splitlines()]
    if _state.installed:
        lines.append("If a plugin asked for a restart, you can restart Blender now.")
        if not bpy.context.preferences.use_preferences_save:
            lines.append("Save your preferences first, because auto-save is turned off.")
    print(f"{SHORT_NAME} import:", *lines, sep="\n    ")
    status.show("Import finished", lines, icon='ERROR' if _state.problems else 'CHECKMARK')
