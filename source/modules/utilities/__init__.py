"""Utilities module."""

import bpy

from .operators import EET_OT_utilities_placeholder
from .panels import EET_PT_utilities
from .settings import EET_PG_utilities, draw_settings

MODULE_ID = "utilities"
LABEL = "Utilities"
SETTINGS_CLASS = EET_PG_utilities

# Registered only while the module is enabled. SETTINGS_CLASS is not in this
# list because core keeps it registered all the time.
_classes = (
    EET_OT_utilities_placeholder,
    EET_PT_utilities,
)

register, unregister = bpy.utils.register_classes_factory(_classes)
