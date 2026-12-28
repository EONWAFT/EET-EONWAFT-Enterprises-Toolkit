"""Settings of the Backup module. panels.py draws them in the Modules tab."""

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, StringProperty

# Used here for the default and in the import dialog for a single import.
CONFLICT_CHOICES = (
    ('ASK', "Choose for Each", "Decide for each one in the import dialog"),
    ('SKIP', "Skip All", "Leave what is installed as it is"),
    ('REINSTALL', "Replace All", "Reinstall extensions and plugins, and change repositories to the settings in the backup"),
)

VERSION_CHOICES = (
    ('ASK', "Ask for Each", "Decide for each plugin in the import dialog"),
    ('BACKUP', "Version in Backup", "Install the version in the backup. Leaves out plugins without a file for that version"),
    ('NEWEST', "Newest Found", "Install the newest version in your plugin folders if it is newer than the one in the backup"),
)


class EET_PG_backup_folder(bpy.types.PropertyGroup):
    """One folder in the list of plugin folders."""

    path: StringProperty(
        name="Plugin Folder",
        description="Folder with plugin files. Its subfolders are searched too",
        subtype='DIR_PATH',
    )


class EET_PG_backup(bpy.types.PropertyGroup):
    # 'DIR_PATH' adds the button that opens a folder browser.
    backup_folder: StringProperty(
        name="Backup Folder",
        description="Folder where backups are saved and loaded from",
        subtype='DIR_PATH',
    )
    include_extensions: BoolProperty(
        name="Installed Extensions",
        description="Save the list of extensions installed from extensions.blender.org",
        default=True,
    )
    include_plugins: BoolProperty(
        name="3rd Party Plugins",
        description="Save the list of plugins that are not from extensions.blender.org, without their files or settings",
        default=True,
    )
    include_remote_repositories: BoolProperty(
        name="Online",
        description="Save the online repositories that you added, without their access keys",
        default=True,
    )
    include_local_repositories: BoolProperty(
        name="Local",
        description="Save the local repositories that you added. Only their settings, not the files in them",
        default=True,
    )
    plugin_folders: CollectionProperty(type=EET_PG_backup_folder)
    on_conflict: EnumProperty(
        name="Already Installed",
        description="What the import dialog suggests for extensions, plugins and repositories that are already there",
        items=CONFLICT_CHOICES,
        default='ASK',
    )
    on_newer: EnumProperty(
        name="Plugin Versions",
        description="Which version to install if your plugin folders have a newer one than the backup. The import dialog can change it for one import",
        items=VERSION_CHOICES,
        default='ASK',
    )
