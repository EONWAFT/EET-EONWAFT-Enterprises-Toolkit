"""Shared base for the toolkit's 3D Viewport panels."""

from .constants import SHORT_NAME


class EETSidebarPanel:
    """Places a panel in the EET tab of the 3D Viewport sidebar (N key).

    Use it next to Blender's own class: class MyPanel(EETSidebarPanel, bpy.types.Panel)
    """

    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = SHORT_NAME
