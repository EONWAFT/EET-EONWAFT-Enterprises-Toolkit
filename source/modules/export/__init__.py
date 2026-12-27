"""Export module."""

import bpy

from .operators import EET_OT_export_placeholder
from .panels import EET_PT_export
from .settings import EET_PG_export, draw_settings

MODULE_ID = "export"
LABEL = "Export"
SETTINGS_CLASS = EET_PG_export

# Registered only while the module is enabled. SETTINGS_CLASS is not in this
# list because core keeps it registered all the time.
_classes = (
    EET_OT_export_placeholder,
    EET_PT_export,
)

register, unregister = bpy.utils.register_classes_factory(_classes)
