"""Actions of the Backup module, except the import dialog."""

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from ...common.prefs import get_preferences
from . import backup_file, importer, plugin_files
from .installed import find_official_repository, list_installed, list_plugins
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
        if not problem and not (settings.include_extensions or settings.include_plugins):
            problem = "Tick at least one element to back up"
        if not problem and importer.is_running():
            problem = "Wait until the import is finished"
        return allow(cls, problem)

    def execute(self, context):
        settings = get_settings()
        extensions = plugins = None  # None leaves a part out of the backup.
        if settings.include_extensions:
            repository = find_official_repository()
            copies = list_installed(repository) if repository else []
            extensions = [copy.info for copy in copies]
        if settings.include_plugins:
            plugins = [copy.info for copy in list_plugins()]
        if not extensions and not plugins:
            self.report({'ERROR'}, "None of the ticked elements are installed, so there is nothing to back up")
            return {'CANCELLED'}

        try:
            path = backup_file.write(settings.backup_folder, extensions, plugins)
        except OSError as error:
            self.report({'ERROR'}, f"Could not save the backup: {error.strerror}")
            return {'CANCELLED'}

        lines = [f"Folder: {path.name}"]
        if extensions is not None:
            lines.append(f"Extensions: {len(extensions)}")
        if plugins is not None:
            lines += self._describe_plugins(plugins, get_plugin_folders(settings))
        status.show("Backup saved", lines, icon='CHECKMARK')
        return {'FINISHED'}

    def _describe_plugins(self, plugins, folders):
        """Say which plugins have a file now, while the user can still find it."""
        files = plugin_files.find_files(folders)
        missing = []
        for plugin in plugins:
            match = plugin_files.match(plugin, files)
            if match.exact:
                continue
            line = f"    {plugin.name} {plugin.version}"
            if match.others:
                line += " (found: " + ", ".join(file.info.version for file in match.others) + ")"
            elif match.only_unsupported:
                line += " (found, but not for this Blender version or system)"
            missing.append(line)

        lines = [f"3rd party plugins: {len(plugins)}, with a matching file: {len(plugins) - len(missing)}"]
        if missing:
            lines += ["No file with the same version in your plugin folders:", *missing]
        return lines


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
        importer.start(importer.get_unfinished())
        return {'FINISHED'}


class EET_OT_backup_discard(bpy.types.Operator):
    """Forget the interrupted import. What is already installed stays"""

    bl_idname = "eet.backup_discard"
    bl_label = "Discard"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        importer.discard_unfinished()
        return {'FINISHED'}
