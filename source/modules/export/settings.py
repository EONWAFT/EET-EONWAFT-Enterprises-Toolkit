"""Settings of the Export module, shown in the Modules tab of the preferences."""

import bpy


class EET_PG_export(bpy.types.PropertyGroup):
    """Add the module's settings here as Blender properties."""


def draw_settings(layout, settings):
    """Draw the settings. "settings" is this module's EET_PG_export data."""
    layout.label(text="No settings yet.")
