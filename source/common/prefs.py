"""Access to the toolkit's saved preferences from any file."""

import bpy

from .constants import ADDON_ID


def get_preferences():
    """Return the EET preferences, or None if Blender has no entry for the add-on."""
    addon = bpy.context.preferences.addons.get(ADDON_ID)
    return addon.preferences if addon else None
