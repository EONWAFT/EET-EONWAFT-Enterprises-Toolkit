"""Runs an import: installs the jobs one by one.

Blender can't redraw while Python code runs. The work is therefore cut into
steps, and a timer runs one step at a time. Between steps Blender redraws, so the
Backup section can show the progress. During one install Blender does not respond.
"""

from collections.abc import Generator
from dataclasses import dataclass, field, replace

import bpy

from ...common.extensions import index_time, modified_time, read_index, run_operator
from ...common.ui import find_window
from . import jobs as job_file
from . import logs, online_check, plugin_installer, repositories
from .installed import LOCAL, OFFICIAL, REMOTE, find_official_repository, find_plugin, list_installed
from .jobs import Job
from .report import UNKNOWN, Report, ReportRow
from .status import status


@dataclass
class KeyRequest:
    """A repository that needs an access key, while the popup asks for it."""

    module: str
    name: str
    problem: str = ""  # Shown in the popup, for example that a key did not work.
    typed_key: str = field(default="", repr=False)  # repr=False: never printed.
    answer: str = ""  # 'CONTINUE', 'LATER', 'SKIP_ALL' or 'EMPTY'.
    is_dismissed: bool = False  # The popup was closed without a button.


@dataclass
class _ImportState:
    """The running import. "steps" is None when nothing is running."""

    steps: Generator | None = None
    is_paused: bool = False  # Waiting for the user to click Continue.
    use_pauses: bool = True
    key_request: KeyRequest | None = None
    skip_keys: bool = False  # The user clicked Skip All for Now.
    asked: set[str] = field(default_factory=set)  # Modules of repositories asked about.
    refreshed: set[str] = field(default_factory=set)  # Modules with an up-to-date list.
    report: Report = field(default_factory=lambda: Report(is_import=True, folder=""))


@dataclass
class _Lookup:
    """What a repository offers, after refreshing its list."""

    problem: str = ""  # Why nothing can be installed from it.
    waiting_for: str = ""  # The same, but the user can solve it and then resume.
    is_key_refused: bool = False  # It has a key, but the list can't be downloaded.
    versions: dict[str, str] = field(default_factory=dict)  # {extension id: version}
    unavailable: dict[str, str] = field(default_factory=dict)  # {extension id: reason}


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


def resume(folder):
    """Go on with the interrupted import."""
    jobs = {str(index): replace(job, waiting_for="") for index, job in enumerate(_unfinished)}
    rows = {
        key: ReportRow(job.name, job.source, job.backup_version or job.version, job.version if job.file else UNKNOWN)
        for key, job in jobs.items()
    }
    start(jobs, rows, "rest of an interrupted import", folder)


def start(jobs, rows, backup_name, folder, plans=()):
    """Install the jobs in the background.

    "jobs" is {key: Job} and "rows" is {key: ReportRow}. There can be more rows than
    jobs: the dialog has already filled in the ones that are not installed.
    "folder" is the backup folder, where the log goes. "plans" says what to do with
    the repositories in the backup.
    """
    global _state, _unfinished
    report = Report(
        is_import=True,
        folder=backup_name,
        rows=list(rows.values()),
        repositories=[plan.row for plan in plans],
        log_path=logs.new_import_log(folder),
    )
    _state = _ImportState(report=report)
    _unfinished = []
    status.show("Starting the import...", icon='TIME')
    status.update_report(report)
    if report.log_path:
        logs.delete_old_import_logs(folder)
    # Calling a function that contains "yield" does not run it yet. It returns a
    # generator, and each next() runs it up to the following yield.
    _state.steps = _import_steps(list(jobs.values()), [rows[key] for key in jobs], plans)
    # persistent=True keeps the timer if a .blend file is opened meanwhile.
    bpy.app.timers.register(_run_next_step, first_interval=0.1, persistent=True)


def continue_import(use_pauses):
    """End a pause. With use_pauses=False there are no more pauses after it."""
    _state.use_pauses = use_pauses
    _state.is_paused = False


# --- Access keys, called by the popup in key_dialog.py ------------------------


def get_key_request():
    return _state.key_request


def set_typed_key(key):
    if _state.key_request:
        _state.key_request.typed_key = key


def dismiss_key_popup():
    if _state.key_request:
        _state.key_request.is_dismissed = True


def answer_key(answer):
    """Save the typed key if the answer is 'CONTINUE', and let the import go on."""
    request = _state.key_request
    if request is None or request.answer:
        return
    key = request.typed_key.strip()  # Copied text often has a space or line end.
    request.typed_key = ""
    if answer == 'CONTINUE':
        if key:
            repositories.set_access_key(request.module, key)
        else:
            answer = 'EMPTY'
    request.answer = answer


# --- Stopping and the timer -------------------------------------------------


def cancel():
    """Stop after the current step. Called when the module is turned off."""
    if is_running():
        _state.steps = None
        _state.is_paused = False
        _state.key_request = None
        _finish("Import stopped", "The Backup module was turned off")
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
    except Exception as error:
        # Without this, an unexpected error would leave the buttons greyed out.
        _state.steps = None
        _state.key_request = None
        refresh_unfinished()
        _finish("Import stopped", f"Unexpected error: {error}", icon='ERROR')
        raise  # Blender prints the error to the console and ends the timer.
    return 0.1 if is_running() else None


# --- The steps --------------------------------------------------------------


def _import_steps(jobs, rows, plans):
    """Install each job and fill in its row of the report."""
    # First the repositories, because plugins can come from them.
    modules = repositories.restore(plans)
    jobs = [replace(job, module=_find_module(job, modules)) for job in jobs]
    job_file.save_unfinished(jobs)
    status.update_report(_state.report)
    yield from _ask_for_missing_keys(plans, modules, jobs)

    lookups = {}  # {module name of a repository: _Lookup}
    for job, row in zip(jobs, rows):
        if job.file or job.source == LOCAL:
            continue
        if job.module not in lookups:
            name = job.repository or "extensions.blender.org"
            status.show(f"Refreshing the list of {name}...", icon='TIME')
            yield
            wanted = [other for other in jobs if not other.file and other.module == job.module]
            lookup = _look_up(job, wanted)
            if lookup.is_key_refused and job.module not in _state.asked:
                # An older key that no longer works.
                if (yield from _ask_until_it_works(job.module, _KEY_PROBLEM)):
                    lookup = _look_up(job, wanted)
            lookups[job.module] = lookup
        row.available = lookups[job.module].versions.get(job.id, UNKNOWN)

    waiting = []  # Jobs that need something from the user first.
    for index, (job, row) in enumerate(zip(jobs, rows)):
        status.show(
            f"Installing {index + 1} of {len(jobs)}: {job.name}",
            ["Don't close Blender until the import is finished."],
            icon='TIME',
        )
        yield

        remaining = [*waiting, *jobs[index + 1:]]
        # Save first that this one was started, in case Blender closes during it.
        job_file.save_unfinished([replace(job, started=True), *remaining])
        lookup = _Lookup() if job.file else lookups.get(job.module, _Lookup())
        problem = lookup.waiting_for or lookup.problem or lookup.unavailable.get(job.id, "")
        if problem:
            was_installed = False
            row.installed = False
            row.note = problem
            if lookup.waiting_for:
                waiting.append(replace(job, waiting_for=problem))
                remaining.append(waiting[-1])
        else:
            was_installed = _run_job(job, row)
        job_file.save_unfinished(remaining)
        status.update_report(_state.report)

        is_last = index == len(jobs) - 1
        if was_installed and job.source != OFFICIAL and job.enabled and _state.use_pauses and not is_last:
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

    refresh_unfinished()  # The waiting jobs, for the Resume button.
    _show_summary()


# --- Repositories -----------------------------------------------------------

# Blender does not tell add-ons why a download failed, so name all likely reasons.
_KEY_PROBLEM = "Could not open this repository. Check the key and your internet connection."


def _ask_for_missing_keys(plans, modules, jobs):
    """Show the popup for each repository that needs a key and has none."""
    plan_of = {modules[plan.entry.name]: plan for plan in plans if plan.entry.name in modules}
    # A resumed import has no plans, so also look at what the jobs need.
    needed = [*plan_of, *(job.module for job in jobs if job.source == REMOTE and not job.file)]
    for module in dict.fromkeys(needed):  # Drops the duplicates.
        if not repositories.is_key_missing(module):
            continue
        yield from _ask_until_it_works(module)
        plan = plan_of.get(module)
        if plan is None:
            continue
        if repositories.is_key_missing(module):
            repositories.add_note(plan.row, "enter its access key again")
        else:
            repositories.add_note(plan.row, "its access key was entered during the import")
            # A shortened address can miss a key too, so keep naming that one.
            plan.row.needs_key = plan.entry.is_url_cut
        status.update_report(_state.report)


def _ask_until_it_works(module, problem=""):
    """Ask for a key and try it. Returns False if the user leaves it for later."""
    _state.asked.add(module)
    while not _state.skip_keys:
        repository = repositories.find(module)
        if repository is None:
            return False
        name = repository.name
        answer = yield from _show_key_popup(KeyRequest(module, name, problem))
        if answer == 'EMPTY':
            problem = "Paste a key first, or click Later."
            continue
        if answer != 'CONTINUE':
            _state.skip_keys = answer == 'SKIP_ALL'
            return False

        status.show(f"Checking the access key of {name}...", icon='TIME')
        yield
        repository = repositories.find(module)
        if repository is None:
            return False
        if not repository.enabled or not bpy.app.online_access:
            return True  # The key is saved, but can't be tried now.
        if _refresh_list(repository):
            return True
        problem = _KEY_PROBLEM
    return False


def _show_key_popup(request):
    """Open the popup and wait for the answer."""
    _state.key_request = request
    status.show(f"Waiting for the access key of {request.name}", icon='LOCKED')
    # Called by its name, because key_dialog.py already imports this file.
    with bpy.context.temp_override(window=find_window()):
        run_operator(bpy.ops.eet.backup_enter_key, 'INVOKE_DEFAULT')

    steps_since_dismissed = 0
    while not request.answer:
        yield
        # Blender may report the popup as closed just before it runs the button
        # that was clicked. Wait a few steps before treating it as Later.
        if request.is_dismissed:
            steps_since_dismissed += 1
            if steps_since_dismissed > 3:
                answer_key('LATER')
    _state.key_request = None
    return request.answer


def _refresh_list(repository):
    """Download the list of a repository. Returns False if that failed."""
    if repository.module in _state.refreshed:
        return True
    old_time = index_time(repository)
    # The installer looks up each download link in this list. It is missing in a
    # new Blender, and may be out of date in an older one.
    run_operator(bpy.ops.extensions.repo_sync, repo_directory=repository.directory)
    if index_time(repository) == old_time:
        return False
    _state.refreshed.add(repository.module)
    return True


def _find_module(job, modules):
    """Return the module name of the repository that a job belongs to, or ""."""
    if job.source == OFFICIAL:
        official = find_official_repository()
        return official.module if official else ""
    if job.source not in {REMOTE, LOCAL}:
        return ""
    if job.repository in modules:
        return modules[job.repository]
    # A resumed import has no plans, but already found the module the first time.
    if job.module and repositories.find(job.module):
        return job.module
    return repositories.find_module(job.repository, job.source)


def _look_up(job, jobs):
    """Refresh the list of a job's repository. "jobs" is everything from that one."""
    repository = repositories.find(job.module) if job.module else None
    if job.source == OFFICIAL:
        problem = why_not_ready()  # Something may have changed since the dialog.
        if problem:
            return _Lookup(problem)
    elif repository is None:
        return _Lookup(f"the repository {job.repository} is not in Blender")
    elif not repository.enabled:
        return _Lookup(waiting_for=f"Enable the repository {repository.name}")
    elif not bpy.app.online_access:
        return _Lookup(waiting_for="Turn on online access in Blender")
    elif repository.use_access_token and not repository.access_token:
        return _Lookup(waiting_for=f"Enter the access key of the repository {repository.name}")

    if not _refresh_list(repository):
        if repository.use_access_token:
            return _Lookup(
                waiting_for=f"Check the access key and address of the repository {repository.name}",
                is_key_refused=True,
            )
        return _Lookup(f"could not download the list of {repository.name}, check your internet connection")

    try:
        index = read_index(repository)
        offered = {entry["id"] for entry in index["data"]}
        blocked = {entry["id"] for entry in index.get("blocklist", [])}
    except (OSError, KeyError, TypeError, ValueError) as error:
        return _Lookup(f"the list of {repository.name} can't be read: {error}")
    unavailable = {other.id: "not available for this Blender version" for other in jobs if other.id not in offered}
    unavailable.update({extension_id: f"blocked by {repository.name}" for extension_id in blocked})
    return _Lookup(versions=online_check.read_versions(repository), unavailable=unavailable)


# --- Installing one job -----------------------------------------------------


def _find_installed(job):
    """Return the InstalledCopy that this job would replace, or None."""
    if job.source != OFFICIAL:
        return find_plugin(job.id)
    repository = find_official_repository()
    copies = list_installed(repository) if repository else []
    return next((copy for copy in copies if copy.info.id == job.id), None)


def _run_job(job, row):
    """Install one job. Returns True if an install was done or tried."""
    # Look at what is there now, not at what was there when the import began. This
    # is what makes it safe to resume.
    installed = _find_installed(job)
    if installed and _is_done(job, installed):
        row.installed = True
        row.was_present = True
        row.note = f"already installed (version {installed.info.version}), skipped"
        # It can be off if it came with a restored local repository, or if Blender
        # closed after copying the files.
        if job.enabled and not installed.info.enabled:
            problem = plugin_installer.enable(installed)
            if problem:
                row.note += f". Could not be enabled: {problem}"
        return False

    problem = plugin_installer.install(job) if job.file else _install_from_repository(job, installed)
    new = _find_installed(job)
    # After a failed reinstall, the old version can still be there. That does not
    # count as installed.
    row.installed = new is not None and (not problem or installed is None)
    row.note = problem or f"installed version {job.version if job.file else new.info.version}"
    if problem and new is not None and installed is not None:
        row.note += f" (version {new.info.version} is in Blender now)"
    # A plugin with a problem may have opened a popup too.
    return True


def _is_done(job, installed):
    if not job.replace:
        return True  # Already there, and the user did not ask to replace it.
    # A reinstall that was interrupted. For a plugin, the version shows whether the
    # new files are there. A repository gives the latest version, which
    # can't be compared, so that one is simply installed again.
    return job.started and bool(job.file) and installed.info.version == job.version


def _install_from_repository(job, old):
    """Install the latest version. Returns what went wrong, or ""."""
    if job.source == LOCAL:
        return "not found in the folder of its local repository"
    repository = repositories.find(job.module)
    if repository is None:
        return "the repository was removed"
    if old and old.repository != repository.module:
        # Both would then be installed next to each other.
        return "already installed in another way, remove that one first"

    old_time = modified_time(old.path) if old else None
    # A timer has no window of its own, and a plugin may expect one.
    window = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=window):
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
    rows = _state.report.rows
    has_problems = not all(row.installed for row in rows) or any(
        row.result == "not added" for row in _state.report.repositories
    )
    lines = []
    if has_problems:
        lines.append("Not everything was restored. The log says why.")
    if any(row.installed and not row.was_present for row in rows):
        lines.append("If a plugin asked for a restart, you can restart Blender now.")
        if not bpy.context.preferences.use_preferences_save:
            lines.append("Save your preferences first, because auto-save is turned off.")
    status.show("Import finished", lines, icon='ERROR' if has_problems else 'CHECKMARK')
    _state.report.result = "Finished"
    status.update_report(_state.report)


def _finish(text, reason, icon='INFO'):
    """End an import that could not be completed."""
    status.show(text, [reason], icon=icon)
    _state.report.result = f"{text}: {reason}"
    status.update_report(_state.report)
