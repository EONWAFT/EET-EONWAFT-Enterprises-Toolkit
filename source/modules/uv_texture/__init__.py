"""UV/Texture module."""

import bpy

from .operators import EET_OT_uv_texture_placeholder
from .panels import EET_PT_uv_texture
from .settings import EET_PG_uv_texture, draw_settings

MODULE_ID = "uv_texture"
LABEL = "UV/Texture"
SETTINGS_CLASS = EET_PG_uv_texture

# Registered only while the module is enabled. SETTINGS_CLASS is not in this
# list because core keeps it registered all the time.
_classes = (
    EET_OT_uv_texture_placeholder,
    EET_PT_uv_texture,
)

register, unregister = bpy.utils.register_classes_factory(_classes)
