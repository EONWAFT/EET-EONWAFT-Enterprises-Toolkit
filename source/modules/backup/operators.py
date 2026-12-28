"""Actions of the Backup module, except the import dialog."""

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from ...common.prefs import get_preferences
from . import backup_file, importer, logs, online_check, plugin_files, repositories
from .installed import (
    FOLDER,
    LOCAL,
    OFFICIAL,
    REMOTE,
    find_official_repository,
    list_installed,
    list_plugins,
)
from .report import NOT_FOUND, Report, ReportRow
from .status import status


def get_settings():
    preferences = get_preferences()
    return preferences.backup if preferences else None


def get_plugin_folders(settings):
    return [folder.path for folder in settings.plugin_folders if folder.path]


def allow(operator, problem):
    """For poll(): grey out the button if there is a problem, and say why.

    Blender shows the message in the button's tooltip.
    """
    if problem:
        operator.poll_message_set(problem)
    return not problem


class EET_OT_backup_export(bpy.types.Operator):
    """Save the ticked elements as a new backup in the backup folder"""

    bl_idname = "eet.backup_export"
    bl_label = "Export Backup"

    @classmethod
    def poll(cls, context):
        settings = get_settings()
        if settings is None:
            return False
        problem = backup_file.folder_problem(settings.backup_folder)
        if not problem and not (
            settings.include_extensions
            or settings.include_plugins
            or settings.include_remote_repositories
            or settings.include_local_repositories
        ):
            problem = "Tick at least one element to back up"
        if not problem and importer.is_running():
            problem = "Wait until the import is finished"
        return allow(cls, problem)

    def execute(self, context):
        settings = get_settings()
        extensions = plugins = None  # None leaves a part out of the backup.
        if settings.include_extensions:
            repository = find_official_repository()
            extensions = list_installed(repository) if repository else []
        if settings.include_plugins:
            plugins = list_plugins()
        entries = [
            entry for entry in map(repositories.make_entry, repositories.list_custom())
            if (settings.include_remote_repositories and entry.source == REMOTE)
            or (settings.include_local_repositories and entry.source == LOCAL)
        ]
        if not extensions and not plugins and not entries:
            self.report({'ERROR'}, "Blender has none of the ticked elements, so there is nothing to back up")
            return {'CANCELLED'}

        try:
            path = backup_file.write(
                settings.backup_folder,
                None if extensions is None else [copy.info for copy in extensions],
                None if plugins is None else [copy.info for copy in plugins],
                entries or None,
            )
        except OSError as error:
            self.report({'ERROR'}, f"Could not save the backup: {error.strerror}")
            return {'CANCELLED'}
        self._show_report(path, extensions or [], plugins or [], entries, settings)
        return {'FINISHED'}

    def _show_report(self, path, extensions, plugins, entries, settings):
        """Fill in and show the report.

        "extensions" and "plugins" contain InstalledCopy objects, and "entries"
        contains RepositoryEntry objects.
        """
        report = Report(False, path.name, result="Finished", log_path=path / logs.EXPORT_LOG_NAME)
        report.repositories = [repositories.make_row(entry) for entry in entries]
        files = plugin_files.find_files(get_plugin_folders(settings))
        without_file = 0
        online = {}  # What to look up online, see online_check.py.

        for copy in [*extensions, *plugins]:
            extension = copy.info
            row = ReportRow(extension.name, extension.source, extension.version)
            report.rows.append(row)
            if extension.source in {OFFICIAL, REMOTE}:
                # setdefault() adds an empty dictionary the first time.
                online.setdefault(copy.repository, {})[extension.id] = row
            if extension.source == LOCAL:
                row.available = extension.version  # It is installed in there.
            if extension.source == OFFICIAL:
                continue

            # An import can get this one from its repository.
            if extension.source == REMOTE and settings.include_remote_repositories:
                continue

            # The others come from the plugin folders, so say it now if there is no
            # file, while the user can still find it.
            match = plugin_files.match(extension, files)
            if not match.exact:
                without_file += 1
                row.note = self._describe_missing(match)
            if extension.source == FOLDER:
                row.available = plugin_files.find_newest_version(match) or NOT_FOUND

        lines = []
        if without_file:
            lines.append(f"{without_file} plugins have no file with the same version in your plugin folders.")
        status.show("Backup saved", lines, icon='CHECKMARK')
        if online:
            online_check.start(online, on_change=lambda: status.update_report(report))
        status.update_report(report)

    def _describe_missing(self, match):
        text = "no file with the same version in the plugin folders"
        if match.others:
            return f"{text}, found: " + ", ".join(file.info.version for file in match.others)
        if match.only_unsupported:
            return f"{text} for this Blender version or system"
        return text


class EET_OT_backup_add_folder(bpy.types.Operator):
    """Add a folder with plugin files. Its subfolders are searched too"""

    bl_idname = "eet.backup_add_folder"
    bl_label = "Add Plugin Folder"

    # The file browser stores the chosen folder in a property with this name.
    directory: StringProperty(subtype='DIR_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    # Shows only folders in the file browser.
    filter_folder: BoolProperty(default=True, options={'HIDDEN'})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        settings = get_settings()
        if self.directory in get_plugin_folders(settings):
            self.report({'INFO'}, "This folder is already in the list")
            return {'CANCELLED'}
        settings.plugin_folders.add().path = self.directory
        # Tells Blender to save the preferences on exit.
        context.preferences.is_dirty = True
        return {'FINISHED'}


class EET_OT_backup_remove_folder(bpy.types.Operator):
    """Remove this folder from the list. The folder itself is not deleted"""

    bl_idname = "eet.backup_remove_folder"
    bl_label = "Remove Plugin Folder"
    bl_options = {'INTERNAL'}  # Hidden from search, it needs a folder to remove.

    index: IntProperty(options={'HIDDEN'})

    def execute(self, context):
        get_settings().plugin_folders.remove(self.index)
        context.preferences.is_dirty = True
        return {'FINISHED'}


class EET_OT_backup_continue(bpy.types.Operator):
    """Go on with the next plugin"""

    bl_idname = "eet.backup_continue"
    bl_label = "Continue"
    bl_options = {'INTERNAL'}

    use_pauses: BoolProperty(default=True, options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        """Gives the two buttons that use this operator their own tooltip."""
        if properties.use_pauses:
            return "Install the next plugin, and pause again after it"
        return "Install all other plugins without pausing. Popups may then open on top of each other"

    def execute(self, context):
        importer.continue_import(self.use_pauses)
        return {'FINISHED'}


class EET_OT_backup_resume(bpy.types.Operator):
    """Install what is left of the interrupted import. Skips what is already installed"""

    bl_idname = "eet.backup_resume"
    bl_label = "Resume Import"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        importer.resume(get_settings().backup_folder)
        return {'FINISHED'}


class EET_OT_backup_discard(bpy.types.Operator):
    """Forget the interrupted import. What is already installed stays"""

    bl_idname = "eet.backup_discard"
    bl_label = "Discard"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        importer.discard_unfinished()
        return {'FINISHED'}
