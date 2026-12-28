"""The Import Backup button and its dialog.

The dialog compares a backup with what is installed and with the files in the
plugin folders. The result is a list of jobs, which importer.py then installs.
"""

from dataclasses import asdict, replace

import bpy
from bpy.props import CollectionProperty, EnumProperty, StringProperty

from . import backup_file, importer, online_check, plugin_files, repositories
from .installed import LEGACY, REMOTE, find_official_repository, find_plugin, list_installed
from .jobs import Job
from .operators import allow, get_plugin_folders, get_settings
from .report import NOT_FOUND, ReportRow
from .settings import CONFLICT_CHOICES, VERSION_CHOICES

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
            ('REINSTALL', "Replace", "Reinstall an extension or plugin, or change a repository to the settings in the backup"),
        ),
        default='SKIP',
    )
    file: EnumProperty(  # Only used if there are several versions.
        name="Version",
        description="Which version to install",
        items=_get_file_choices,
    )


class EET_OT_backup_import(bpy.types.Operator):
    """Restore the repositories in a backup and install its extensions and plugins"""

    bl_idname = "eet.backup_import"
    bl_label = "Import Backup"

    # SKIP_SAVE: start fresh each time instead of with the last used value.
    backup_name: EnumProperty(name="Backup", items=_get_backup_choices, options={'SKIP_SAVE'})
    on_conflict: EnumProperty(name="Already Installed", items=CONFLICT_CHOICES, options={'SKIP_SAVE'})
    on_newer: EnumProperty(name="Plugin Versions", items=VERSION_CHOICES, options={'SKIP_SAVE'})
    # Rows for what is already installed, and for plugins with several versions.
    conflicts: CollectionProperty(type=EET_PG_backup_row, options={'SKIP_SAVE'})
    versions: CollectionProperty(type=EET_PG_backup_row, options={'SKIP_SAVE'})
    # Rows for repositories that are already there, but with other settings.
    repository_conflicts: CollectionProperty(type=EET_PG_backup_row, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        settings = get_settings()
        if settings is None:
            return False
        problem = backup_file.folder_problem(settings.backup_folder)
        if not problem and importer.is_running():
            problem = "An import is already running"
        if not problem and online_check.is_running():
            problem = "Wait until the online versions are checked"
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
                f"{backup.path.name} ({backup.created[11:16]})",  # Hour and minute.
                f"Made with Blender {backup.blender_version}",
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
        self._rows = {}  # {key: ReportRow}, everything in the backup.
        self._new = []  # Texts for what will be installed.
        self._kept = []  # Installed plugins that can't be reinstalled.
        self._missing = []  # Plugins without a file.
        self._files_by_choice = {}  # {key: {choice identifier: PluginFile}}
        self.conflicts.clear()
        self.versions.clear()
        self.repository_conflicts.clear()
        self._plans = {}  # {name of a repository: Plan}
        _file_choices.clear()

        try:
            contents = backup_file.read(self._backups[self.backup_name])
        except backup_file.BackupError as error:
            self._problem = str(error)
            return
        if not contents.extensions and not contents.plugins and not contents.repositories:
            self._problem = "This backup is empty"
            return
        for entry in contents.repositories:
            self._add_repository(entry)
        self._add_extensions(contents.extensions)
        for index, plugin in enumerate(contents.plugins):
            self._add_plugin(f"plugin {index}", plugin)

    def _add_repository(self, entry):
        plan = repositories.make_plan(entry)
        self._plans[entry.name] = plan
        if plan.differences:
            text = f"Repository {entry.name}, different: {', '.join(plan.differences)}"
            self._add_row(self.repository_conflicts, entry.name, text)

    def _find_in_repository(self, plugin):
        """Return the version that the plugin's repository has, or "".

        For a remote repository, the version is only known after the import has
        refreshed its list.
        """
        plan = self._plans.get(plugin.repository)
        if plugin.source == REMOTE:
            if plan or repositories.find_module(plugin.repository, REMOTE):
                return "not checked"
        elif plan and not plan.existing and plan.entry.enabled:
            # A folder on this computer that already contains the plugin. Adding
            # the repository is enough, there is nothing to copy.
            return repositories.find_version_in_folder(plan.entry, plugin.id)
        return ""

    def _add_plugin_from_repository(self, key, plugin, available):
        installed = find_plugin(plugin.id)
        self._rows[key] = row = ReportRow(plugin.name, plugin.source, plugin.version, available)
        if not installed:
            self._jobs[key] = Job(**asdict(plugin), backup_version=plugin.version)
            self._new.append(f"{plugin.name} (from {plugin.repository})")
            return
        row.note = f"already installed (version {installed.info.version}), skipped"
        text = f"{plugin.name} {plugin.version} (installed: {installed.info.version})"
        if plugin.source == REMOTE:
            self._jobs[key] = Job(**asdict(plugin), backup_version=plugin.version)
            self._add_row(self.conflicts, key, text)
        else:
            self._kept.append(f"{plugin.name} {installed.info.version}")
            row.installed = row.was_present = True

    def _add_extensions(self, extensions):
        if not extensions:
            return
        for extension in extensions:
            row = ReportRow(extension.name, extension.source, extension.version, "not checked")
            self._rows[f"extension {extension.id}"] = row
        repository = find_official_repository()
        copies = list_installed(repository) if repository else []
        installed = {copy.info.id: copy.info for copy in copies}

        self._extension_problem = importer.why_not_ready()
        if self._extension_problem:
            self._left_out = len(extensions)
            for extension in extensions:
                row = self._rows[f"extension {extension.id}"]
                row.installed = row.was_present = extension.id in installed
                row.note = f"left out: {self._extension_problem}"
            return
        for extension in extensions:
            key = f"extension {extension.id}"
            self._jobs[key] = Job(**asdict(extension), backup_version=extension.version)
            if extension.id in installed:
                self._rows[key].note = f"already installed (version {installed[extension.id].version}), skipped"
                self._add_row(self.conflicts, key, f"{extension.name} ({installed[extension.id].version})")
            else:
                self._new.append(extension.name)

    def _add_plugin(self, key, plugin):
        available = self._find_in_repository(plugin)
        if available:
            self._add_plugin_from_repository(key, plugin, available)
            return

        match = plugin_files.match(plugin, self._files)
        installed = find_plugin(plugin.id)
        text = f"{plugin.name} {plugin.version}"

        available = plugin_files.find_newest_version(match) or NOT_FOUND
        row = ReportRow(plugin.name, plugin.source, plugin.version, available)
        self._rows[key] = row
        others = match.others
        if installed:
            row.note = f"already installed (version {installed.info.version}), skipped"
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
                row.installed = True
                row.was_present = True
                return
            row.installed = False
            row.note = "no file found in the plugin folders"
            if match.only_unsupported:
                row.note = "the file is not for this Blender version or system"
            self._missing.append(f"{text}: {row.note}")
            return

        # Without an exact match, _choose_file() decides if this one is installed.
        self._jobs[key] = Job(
            **asdict(plugin),
            backup_version=plugin.version,
            file=str(match.exact.path) if match.exact else "",
        )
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
        self._draw_repositories()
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

    def _draw_repositories(self):
        plans = self._plans.values()
        self._draw_texts(
            "Repositories to add",
            [plan.entry.name for plan in plans if not plan.existing],
            'IMPORT',
        )
        self._draw_texts(
            "Repositories that are already there with the same settings, skipped",
            [plan.entry.name for plan in plans if plan.existing and not plan.differences],
            'INFO',
        )
        if any(plan.entry.needs_access_key for plan in plans if not plan.existing):
            self.layout.label(text="Access keys are not in the backup. The import asks for them.", icon='INFO')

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
        count = len(self.conflicts) + len(self.repository_conflicts)
        if not count:
            return
        box = self.layout.box()
        box.label(text=f"Already in this Blender: {count}", icon='INFO')
        box.row().prop(self, "on_conflict", expand=True)
        for item in self.repository_conflicts:
            row = box.row()
            row.label(text=item.name)
            if self.on_conflict == 'ASK':
                row.prop(item, "action", text="")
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
                del jobs[row.key]  # The note in the report already says why.
                self._rows[row.key].installed = True
                self._rows[row.key].was_present = True
            else:
                jobs[row.key] = replace(jobs[row.key], replace=True)
        for row in (*self.conflicts, *self.versions):
            if row.key not in jobs or row.key not in _file_choices:
                continue
            choice = self._choose_file(row.key, row.file)
            if choice == 'SKIP':
                is_installed = jobs[row.key].replace
                del jobs[row.key]
                self._rows[row.key].installed = is_installed
                self._rows[row.key].was_present = is_installed
                if not is_installed:
                    self._rows[row.key].note = "only other versions were found, and none was chosen"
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

        for row in self.repository_conflicts:
            self._plans[row.key].replace = self._choose_action(row) == 'REINSTALL'

        # A note about what was already installed is only for what is skipped.
        for key in jobs:
            self._rows[key].note = ""
        # Also without jobs, for the report and the log.
        folder = get_settings().backup_folder
        importer.start(jobs, self._rows, self.backup_name, folder, list(self._plans.values()))
        return {'FINISHED'}
