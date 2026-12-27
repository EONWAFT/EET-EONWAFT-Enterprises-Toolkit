"""Settings of the UV/Texture module, shown in the Modules tab of the preferences."""

import bpy


class EET_PG_uv_texture(bpy.types.PropertyGroup):
    """Add the module's settings here as Blender properties."""


def draw_settings(layout, settings):
    """Draw the settings. "settings" is this module's EET_PG_uv_texture data."""
    layout.label(text="No settings yet.")
