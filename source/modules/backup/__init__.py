"""Backup module: saves lists of what is installed and installs from them.

    installed.py         finds what is installed in this Blender
    plugin_files.py      finds plugin files and matches them to plugins
    repositories.py      saves, compares and restores repositories
    backup_file.py       writes and reads backups
    import_dialog.py     the Import button and its dialog
    jobs.py              the list of things to install, also saved for resuming
    importer.py          installs the jobs one by one, from a timer
    key_dialog.py        the popup that asks for the access key of a repository
    plugin_installer.py  installs one 3rd party plugin
    operators.py         all other buttons
    report.py            the result of an export or import, one row per plugin
    table.py             draws the rows of the report as a table
    logs.py              writes the report to a text file
    online_check.py      looks up versions in online repositories, after an export
    status.py            what the section shows about the last or running action
    settings.py          the saved settings
    panels.py            draws all of it in the Modules tab
"""

import bpy

from . import importer, online_check, table
from .import_dialog import (
    EET_OT_backup_import,
    EET_PG_backup_row,
)
from .key_dialog import EET_OT_backup_answer_key, EET_OT_backup_enter_key
from .operators import (
    EET_OT_backup_add_folder,
    EET_OT_backup_continue,
    EET_OT_backup_discard,
    EET_OT_backup_export,
    EET_OT_backup_remove_folder,
    EET_OT_backup_resume,
)
from .panels import draw_settings
from .settings import EET_PG_backup, EET_PG_backup_folder
from .table import (
    EET_PG_backup_repository_row,
    EET_PG_backup_table,
    EET_PG_backup_table_row,
    EET_UL_backup_repositories,
    EET_UL_backup_table,
)

MODULE_ID = "backup"
LABEL = "Backup"
SETTINGS_CLASS = EET_PG_backup
SETTINGS_ITEM_CLASSES = (EET_PG_backup_folder,)

# Registered only while the module is enabled. The settings classes are not in
# this list because core keeps them registered all the time.
_classes = (
    EET_PG_backup_row,  # Before the import dialog, which stores lists of these.
    EET_PG_backup_table_row,  # Before the table, for the same reason.
    EET_PG_backup_repository_row,
    EET_PG_backup_table,
    EET_UL_backup_table,
    EET_UL_backup_repositories,
    EET_OT_backup_import,
    EET_OT_backup_export,
    EET_OT_backup_add_folder,
    EET_OT_backup_remove_folder,
    EET_OT_backup_continue,
    EET_OT_backup_resume,
    EET_OT_backup_discard,
    EET_OT_backup_enter_key,
    EET_OT_backup_answer_key,
)

_register_classes, _unregister_classes = bpy.utils.register_classes_factory(_classes)


def register():
    _register_classes()
    table.register()
    importer.refresh_unfinished()


def unregister():
    importer.cancel()
    online_check.cancel()
    table.unregister()
    _unregister_classes()
