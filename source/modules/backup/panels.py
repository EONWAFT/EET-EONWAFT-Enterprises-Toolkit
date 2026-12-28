"""Draws the Backup section in the Modules tab of the preferences.

This module has no panel in the 3D Viewport: everything is in this section.
"""

import bpy

from . import backup_file, importer
from .import_dialog import EET_OT_backup_import
from .operators import (
    EET_OT_backup_add_folder,
    EET_OT_backup_continue,
    EET_OT_backup_discard,
    EET_OT_backup_export,
    EET_OT_backup_remove_folder,
    EET_OT_backup_resume,
)
from .status import status


def draw_settings(layout, settings):
    """Draw the section. "settings" is this module's EET_PG_backup data."""
    row = layout.row(align=True)
    row.operator(EET_OT_backup_export.bl_idname, icon='EXPORT')
    row.operator(EET_OT_backup_import.bl_idname, icon='IMPORT')

    layout.prop(settings, "backup_folder")
    problem = backup_file.folder_problem(settings.backup_folder)
    if problem:
        layout.label(text=problem, icon='INFO')

    _draw_online_problem(layout)
    _draw_unfinished(layout)
    _draw_status(layout)
    _draw_elements(layout.box(), settings)
    _draw_plugin_folders(layout.box(), settings)

    box = layout.box()
    box.label(text="Backup Import Settings")
    box.label(text="If something is already installed:")
    box.row().prop(settings, "on_conflict", expand=True)
    box.label(text="If there is a newer version of a plugin than in the backup:")
    box.row().prop(settings, "on_newer", expand=True)


def _draw_online_problem(layout):
    problem = importer.why_not_ready()
    if not problem:
        return
    layout.label(text=f"Extensions can't be imported: {problem}", icon='INFO')
    if not bpy.app.online_access:
        # Blender's own button: opens the page with "Allow Online Access".
        layout.operator("extensions.userpref_show_online", text="Open Network Settings", icon='INTERNET')


def _draw_unfinished(layout):
    jobs = importer.get_unfinished()
    if not jobs or importer.is_running():
        return
    box = layout.box()
    box.label(text=f"An import was interrupted, {len(jobs)} left to install", icon='ERROR')
    row = box.row()
    row.operator(EET_OT_backup_resume.bl_idname, icon='PLAY')
    row.operator(EET_OT_backup_discard.bl_idname, icon='X')


def _draw_status(layout):
    if not status.text:
        return
    box = layout.box()
    box.label(text=status.text, icon=status.icon)
    for line in status.details:
        box.label(text=line)
    if importer.is_paused():
        row = box.row()
        idname = EET_OT_backup_continue.bl_idname
        row.operator(idname, icon='PLAY').use_pauses = True
        row.operator(idname, text="Continue Without Pauses", icon='FF').use_pauses = False


def _draw_elements(layout, settings):
    layout.label(text="Elements to Back Up")
    layout.prop(settings, "include_extensions")
    layout.prop(settings, "include_plugins")

    # Placeholders. They are labels that look like empty tickboxes, not settings,
    # so they can't be ticked and nothing is saved for them. To build one, give it
    # a BoolProperty in settings.py and a file in backup_file.py.
    layout.separator()
    layout.label(text="Not available yet, these are not backed up:", icon='INFO')
    planned = layout.column(align=True)
    planned.enabled = False  # Drawn in grey.
    planned.label(text="Repositories")
    _draw_planned(planned, "Online", indent=True)
    _draw_planned(planned, "Local", indent=True)
    for name in ("Blender Preferences", "Hotkeys", "Startup File", "Theme"):
        _draw_planned(planned, name)


def _draw_plugin_folders(layout, settings):
    layout.label(text="3rd Party Plugin Folders")
    layout.label(text="Searched for plugin .zip and .py files, including subfolders:")
    for index, folder in enumerate(settings.plugin_folders):
        row = layout.row(align=True)
        row.prop(folder, "path", text="")
        row.operator(EET_OT_backup_remove_folder.bl_idname, text="", icon='X').index = index
    layout.operator(EET_OT_backup_add_folder.bl_idname, icon='ADD')


def _draw_planned(layout, name, indent=False):
    row = layout.row()
    if indent:
        row.separator(factor=2.0)
    row.label(text=name, icon='CHECKBOX_DEHLT')
