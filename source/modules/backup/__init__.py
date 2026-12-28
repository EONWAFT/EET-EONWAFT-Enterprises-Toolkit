"""Backup module: saves lists of what is installed and installs from them.

    installed.py         finds what is installed in this Blender
    plugin_files.py      finds plugin files and matches them to plugins
    backup_file.py       writes and reads backups
    import_dialog.py     the Import button and its dialog
    jobs.py              the list of things to install, also saved for resuming
    importer.py          installs the jobs one by one, from a timer
    plugin_installer.py  installs one 3rd party plugin
    operators.py         all other buttons
    status.py            the text about the last or running export or import
    settings.py          the saved settings
    panels.py            draws all of it in the Modules tab
"""

import bpy

from . import importer
from .import_dialog import (
    EET_OT_backup_import,
    EET_PG_backup_row,
)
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

MODULE_ID = "backup"
LABEL = "Backup"
SETTINGS_CLASS = EET_PG_backup
SETTINGS_ITEM_CLASSES = (EET_PG_backup_folder,)

# Registered only while the module is enabled. The settings classes are not in
# this list because core keeps them registered all the time.
_classes = (
    EET_PG_backup_row,  # Before the import dialog, which stores lists of these.
    EET_OT_backup_import,
    EET_OT_backup_export,
    EET_OT_backup_add_folder,
    EET_OT_backup_remove_folder,
    EET_OT_backup_continue,
    EET_OT_backup_resume,
    EET_OT_backup_discard,
)

_register_classes, _unregister_classes = bpy.utils.register_classes_factory(_classes)


def register():
    _register_classes()
    importer.refresh_unfinished()


def unregister():
    importer.cancel()
    _unregister_classes()
