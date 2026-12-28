"""The Import Backup button and its dialog.

The dialog compares a backup with what is installed and with the files in the
plugin folders. The result is a list of jobs, which importer.py then installs.
"""

from dataclasses import asdict, replace

import bpy
from bpy.props import CollectionProperty, EnumProperty, StringProperty

from . import backup_file, importer, plugin_files
from .installed import LEGACY, find_official_repository, find_plugin, list_installed
from .jobs import Job
from .operators import allow, get_plugin_folders, get_settings
from .settings import CONFLICT_CHOICES, VERSION_CHOICES
from .status import status

# The choices in the dialog's dropdowns. Blender needs the texts to stay in memory
# while a list is shown, so they are kept here.
_backup_choices = []
_file_choices = {}  # {row key: choices}


def _get_backup_choices(self, context):
    return _backup_choices


def _get_file_choices(self, context):
    return _file_choices.get(self.key, [])


class EET_PG_backup_row(bpy.types.PropertyGroup):
    """A row in the dialog: something the user can decide about."""

    # PropertyGroup already has a "name", used here for the text of the row.
    key: StringProperty()  # Which job the row belongs to.
    action: EnumProperty(  # Only used if it is already installed.
        name="Action",
        items=(
            ('SKIP', "Skip", "Leave the installed one as it is"),
            ('REINSTALL', "Reinstall", "Replace an extension with the latest version, or a plugin with a file from your plugin folders"),
        ),
        default='SKIP',
    )
    file: EnumProperty(  # Only used if there are several versions.
        name="Version",
        description="Which version to install",
        items=_get_file_choices,
    )


class EET_OT_backup_import(bpy.types.Operator):
    """Install the extensions and plugins listed in a backup"""

    bl_idname = "eet.backup_import"
    bl_label = "Import Backup"

    # SKIP_SAVE: start fresh each time instead of with the last used value.
    backup_name: EnumProperty(name="Backup", items=_get_backup_choices, options={'SKIP_SAVE'})
    on_conflict: EnumProperty(name="Already Installed", items=CONFLICT_CHOICES, options={'SKIP_SAVE'})
    on_newer: EnumProperty(name="Plugin Versions", items=VERSION_CHOICES, options={'SKIP_SAVE'})
    # Rows for what is already installed, and for plugins with several versions.
    conflicts: CollectionProperty(type=EET_PG_backup_row, options={'SKIP_SAVE'})
    versions: CollectionProperty(type=EET_PG_backup_row, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        settings = get_settings()
        if settings is None:
            return False
        problem = backup_file.folder_problem(settings.backup_folder)
        if not problem and importer.is_running():
            problem = "An import is already running"
        return allow(cls, problem)

    def invoke(self, context, event):
        """Blender calls this on a click. It prepares and shows the dialog."""
        settings = get_settings()
        backups = backup_file.find_backups(settings.backup_folder)
        if not backups:
            self.report({'ERROR'}, "There are no backups in the backup folder")
            return {'CANCELLED'}

        self._backups = {backup.path.name: backup for backup in backups}
        # Each choice is (identifier used in code, label shown, tooltip).
        _backup_choices[:] = [
            (
                backup.path.name,
                f"{backup.created.replace('T', ' ')}, Blender {backup.blender_version}",
                f"Folder: {backup.path.name}",
            )
            for backup in backups
        ]
        self.backup_name = backups[0].path.name  # The newest.
        self.on_conflict = settings.on_conflict
        self.on_newer = settings.on_newer
        # Searched again for each import, as files may have moved since the export.
        self._files = plugin_files.find_files(get_plugin_folders(settings))
        self._load_backup()
        return context.window_manager.invoke_props_dialog(self, width=650, confirm_text="Import")

    def check(self, context):
        """Blender calls this when the user changes something in the dialog."""
        if self.backup_name == self._loaded_name:
            return False
        self._load_backup()
        return True  # Draw the dialog again.

    # --- Comparing ----------------------------------------------------------

    def _load_backup(self):
        """Read the chosen backup and sort its contents into groups."""
        self._loaded_name = self.backup_name
        self._problem = ""
        self._extension_problem = ""
        self._jobs = {}  # {key: Job}, everything that could be installed.
        self._new = []  # Texts for what will be installed.
        self._kept = []  # Installed plugins that can't be reinstalled.
        self._missing = []  # Plugins without a file.
        self._files_by_choice = {}  # {key: {choice identifier: PluginFile}}
        self.conflicts.clear()
        self.versions.clear()
        _file_choices.clear()

        try:
            contents = backup_file.read(self._backups[self.backup_name])
        except backup_file.BackupError as error:
            self._problem = str(error)
            return
        if not contents.extensions and not contents.plugins:
            self._problem = "This backup has no extensions or plugins"
            return
        self._add_extensions(contents.extensions)
        for index, plugin in enumerate(contents.plugins):
            self._add_plugin(f"plugin {index}", plugin)

    def _add_extensions(self, extensions):
        if not extensions:
            return
        self._extension_problem = importer.why_not_ready()
        if self._extension_problem:
            self._left_out = len(extensions)
            return
        copies = list_installed(find_official_repository())
        installed = {copy.info.id: copy.info for copy in copies}
        for extension in extensions:
            key = f"extension {extension.id}"
            self._jobs[key] = Job(**asdict(extension))
            if extension.id in installed:
                self._add_row(self.conflicts, key, f"{extension.name} ({installed[extension.id].version})")
            else:
                self._new.append(extension.name)

    def _add_plugin(self, key, plugin):
        match = plugin_files.match(plugin, self._files)
        installed = find_plugin(plugin.id)
        text = f"{plugin.name} {plugin.version}"

        others = match.others
        if installed:
            text += f" (installed: {installed.info.version})"
            # Only files that replace the installed plugin and are an upgrade. A
            # file with another id or style would be installed next to it.
            others = [
                file for file in others
                if file.info.id.lower() == installed.info.id.lower()
                and (file.info.type == LEGACY) == (installed.info.type == LEGACY)
                and plugin_files.is_newer(file.info.version, installed.info.version)
            ]
        if match.exact or installed:
            others = [file for file in others if plugin_files.is_newer(file.info.version, plugin.version)]

        if not match.exact and not others:
            if installed:
                self._kept.append(f"{plugin.name} {installed.info.version}")
            elif match.only_unsupported:
                self._missing.append(f"{text}: the file is not for this Blender version or system")
            else:
                self._missing.append(f"{text}: no file found")
            return

        # Without an exact match, _choose_file() decides if this one is installed.
        self._jobs[key] = Job(**asdict(plugin), file=str(match.exact.path) if match.exact else "")
        if others:
            self._add_file_choices(key, plugin, match.exact, others)
        if installed:
            self._add_row(self.conflicts, key, text)
        elif others:
            self._add_row(self.versions, key, text)
        else:
            self._new.append(text)

    def _add_file_choices(self, key, plugin, exact, others):
        """Fill the dropdown of a row. The first choice is the default."""
        self._files_by_choice[key] = {str(index): file for index, file in enumerate(others)}
        if exact:
            first = ('BACKUP', f"{plugin.version} (in backup)", str(exact.path))
        else:
            # Never install another version unless the user picks it.
            first = ('SKIP', "Don't install", "Leave this plugin as it is")
        choices = [first]
        for index, file in enumerate(others):
            relation = "newer" if plugin_files.is_newer(file.info.version, plugin.version) else "not newer"
            if (file.info.type == LEGACY) != (plugin.type == LEGACY):
                relation += f", {file.info.type}"  # Say so if the style is different.
            choices.append((str(index), f"{file.info.version} ({relation})", str(file.path)))
        _file_choices[key] = choices

    def _add_row(self, rows, key, text):
        row = rows.add()
        row.name = text
        row.key = key

    # --- What the user chose ------------------------------------------------

    def _choose_action(self, row):
        """Return 'SKIP' or 'REINSTALL' for something that is already installed."""
        return row.action if self.on_conflict == 'ASK' else self.on_conflict

    def _choose_file(self, key, row_choice):
        """Return the identifier of the version to install, or 'SKIP'."""
        if self.on_newer == 'ASK':
            return row_choice
        default = _file_choices[key][0][0]  # 'BACKUP', or 'SKIP' without that file.
        if self.on_newer == 'NEWEST':
            newest = self._files_by_choice[key]["0"]  # Sorted, the newest is first.
            if plugin_files.is_newer(newest.info.version, self._jobs[key].version):
                return "0"
        return default

    # --- Drawing ------------------------------------------------------------

    def draw(self, context):
        """Draws the content of the dialog."""
        layout = self.layout
        layout.prop(self, "backup_name")
        if self._problem:
            layout.label(text=self._problem, icon='ERROR')
            return

        if self._extension_problem:
            box = layout.box()
            box.label(text=f"{self._left_out} extensions from extensions.blender.org are left out:", icon='ERROR')
            box.label(text=self._extension_problem)
        self._draw_texts("To install", self._new, 'IMPORT')
        self._draw_versions()
        self._draw_conflicts()
        self._draw_texts("Already installed, stays as it is", self._kept, 'INFO')
        self._draw_texts("Can't be installed", self._missing, 'ERROR', columns=1)

        column = layout.column(align=True)
        column.label(text="Don't close Blender until the import is finished,", icon='INFO')
        column.label(text="even if a plugin asks you to restart.", icon='BLANK1')

    def _draw_texts(self, title, texts, icon, columns=2):
        if not texts:
            return
        box = self.layout.box()
        box.label(text=f"{title}: {len(texts)}", icon=icon)
        grid = box.grid_flow(columns=columns, even_columns=True)
        for text in texts:
            grid.label(text=text)

    def _draw_versions(self):
        """Plugins for which there are other versions, and which one to install."""
        if not _file_choices:
            return
        box = self.layout.box()
        box.label(text=f"Other plugin versions found: {len(_file_choices)}", icon='QUESTION')
        # Also applies to the already installed plugins below it.
        box.row().prop(self, "on_newer", expand=True)
        for item in self.versions:
            row = box.row()
            row.label(text=item.name)
            self._draw_file_choice(row, item)

    def _draw_file_choice(self, row, item):
        if self.on_newer == 'ASK':
            row.prop(item, "file", text="")
            return
        # Decided for all plugins at once. Show what that means for this one.
        chosen = self._choose_file(item.key, item.file)
        for identifier, label, _tooltip in _file_choices[item.key]:
            if identifier == chosen:
                row.label(text=label)

    def _draw_conflicts(self):
        if not self.conflicts:
            return
        box = self.layout.box()
        box.label(text=f"Already installed: {len(self.conflicts)}", icon='INFO')
        box.row().prop(self, "on_conflict", expand=True)
        for item in self.conflicts:
            row = box.row()
            text = item.name
            if item.key in _file_choices:
                newest = self._files_by_choice[item.key]["0"]
                text += f", newer file: {newest.info.version}"
            row.label(text=text)
            if self.on_conflict == 'ASK':
                row.prop(item, "action", text="")
            if item.key in _file_choices and self._choose_action(item) == 'REINSTALL':
                self._draw_file_choice(row, item)

    # --- Starting -----------------------------------------------------------

    def execute(self, context):
        """Runs when the user confirms the dialog."""
        if self._problem:
            self.report({'ERROR'}, self._problem)
            return {'CANCELLED'}

        jobs = dict(self._jobs)  # A copy. The rows remove or change entries.
        for row in self.conflicts:
            if self._choose_action(row) == 'SKIP':
                del jobs[row.key]
            else:
                jobs[row.key] = replace(jobs[row.key], replace=True)
        for row in (*self.conflicts, *self.versions):
            if row.key not in jobs or row.key not in _file_choices:
                continue
            choice = self._choose_file(row.key, row.file)
            if choice == 'SKIP':
                del jobs[row.key]
            elif choice != 'BACKUP':
                file = self._files_by_choice[row.key][choice]
                # Another version can have another id and style, so take those from
                # the file. Whether to turn it on still comes from the backup.
                jobs[row.key] = replace(
                    jobs[row.key],
                    id=file.info.id,
                    name=file.info.name,
                    version=file.info.version,
                    type=file.info.type,
                    file=str(file.path),
                )

        skipped = len(self._jobs) - len(jobs) + len(self._kept)
        problems = list(self._missing)
        if self._extension_problem:
            problems.append(f"{self._left_out} extensions: {self._extension_problem}")
        if jobs:
            importer.start(list(jobs.values()), skipped, problems)
        else:
            status.show("Nothing to install", [f"Skipped: {skipped}", *problems])
        return {'FINISHED'}
