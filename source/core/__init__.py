"""Main plugin logic: start-up, shutdown, preferences, updates and module switching."""

import bpy

from ..modules import MODULES
from . import module_manager, updater
from .operators import (
    EET_OT_check_updates,
    EET_OT_move_module,
    EET_OT_open_preferences,
    EET_OT_rollback,
    EET_OT_update,
)
from .panels import EET_PT_general
from .preferences import EET_AddonPreferences

# Smaller classes that a module's settings class uses in its lists. Most modules
# have none, and then getattr() returns the empty tuple.
_settings_item_classes = [
    item_class
    for module in MODULES
    for item_class in getattr(module, "SETTINGS_ITEM_CLASSES", ())
]

# The preferences class points at each module's settings class, so Blender must
# know the settings classes first. They stay registered while a module is
# disabled, so its settings are kept.
_classes = (
    *_settings_item_classes,
    *(module.SETTINGS_CLASS for module in MODULES),
    EET_AddonPreferences,
    EET_OT_open_preferences,
    EET_OT_move_module,
    EET_OT_check_updates,
    EET_OT_update,
    EET_OT_rollback,
    EET_PT_general,
)

# Builds one function that registers the classes in order, and one that
# unregisters them in reverse order.
_register_classes, _unregister_classes = bpy.utils.register_classes_factory(_classes)


def register():
    _register_classes()
    module_manager.sync_modules()
    updater.register()


def unregister():
    updater.unregister()
    module_manager.unregister_all()
    _unregister_classes()
