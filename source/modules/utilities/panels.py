"""Sidebar panel of the Utilities module."""

import bpy

from ...common.panels import EETSidebarPanel
from .operators import EET_OT_utilities_placeholder


class EET_PT_utilities(EETSidebarPanel, bpy.types.Panel):
    bl_idname = "EET_PT_utilities"
    bl_label = "Utilities"
    # Lower numbers are drawn first. This keeps the panel in place after its
    # module is disabled and enabled again.
    bl_order = 1

    def draw(self, context):
        self.layout.operator(EET_OT_utilities_placeholder.bl_idname)
