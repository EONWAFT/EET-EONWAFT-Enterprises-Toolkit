"""The EET General panel. It belongs to core, so it shows with any modules."""

import bpy

from ..common.panels import EETSidebarPanel
from .operators import EET_OT_open_preferences
from .update_ui import draw_update_status


class EET_PT_general(EETSidebarPanel, bpy.types.Panel):
    bl_idname = "EET_PT_general"
    bl_label = "EET General"
    # Lower numbers are drawn first and 0 is the lowest allowed. Modules start at 1.
    bl_order = 0

    def draw(self, context):
        layout = self.layout

        # A row places its buttons side by side. operator() returns the button's
        # properties, so ".tab" sets what this particular button opens.
        row = layout.row(align=True)
        idname = EET_OT_open_preferences.bl_idname
        row.operator(idname, text="Settings", icon='PREFERENCES').tab = 'SETTINGS'
        row.operator(idname, text="Hotkeys", icon='KEYINGSET').tab = 'HOTKEYS'

        draw_update_status(layout)
