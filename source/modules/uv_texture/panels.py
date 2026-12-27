"""Sidebar panel of the UV/Texture module."""

import bpy

from ...common.panels import EETSidebarPanel
from .operators import EET_OT_uv_texture_placeholder


class EET_PT_uv_texture(EETSidebarPanel, bpy.types.Panel):
    bl_idname = "EET_PT_uv_texture"
    bl_label = "UV/Texture"
    # Lower numbers are drawn first. This keeps the panel in place after its
    # module is disabled and enabled again.
    bl_order = 1

    def draw(self, context):
        self.layout.operator(EET_OT_uv_texture_placeholder.bl_idname)
