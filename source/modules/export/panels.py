"""Sidebar panel of the Export module."""

import bpy

from ...common.panels import EETSidebarPanel
from .operators import EET_OT_export_placeholder


class EET_PT_export(EETSidebarPanel, bpy.types.Panel):
    bl_idname = "EET_PT_export"
    bl_label = "Export"
    # Lower numbers are drawn first. This keeps the panel in place after its
    # module is disabled and enabled again.
    bl_order = 3

    def draw(self, context):
        self.layout.operator(EET_OT_export_placeholder.bl_idname)
