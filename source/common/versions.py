"""Compares version numbers."""

import bpy


def parse_version(text):
    """Turn "0.0.10" into (0, 0, 10).

    Python compares tuples number by number, so (0, 0, 10) > (0, 0, 9). As text,
    "0.0.10" would come before "0.0.9". Raises ValueError for anything that is
    not whole numbers separated by dots.
    """
    return tuple(int(part) for part in text.split("."))


def supports_this_blender(blender_min, blender_max=""):
    """Apply the same rule as Blender's installer: min <= running < max.

    An empty blender_max means that there is no upper limit.
    """
    running = bpy.app.version
    if running < parse_version(blender_min):
        return False
    return not blender_max or running < parse_version(blender_max)
