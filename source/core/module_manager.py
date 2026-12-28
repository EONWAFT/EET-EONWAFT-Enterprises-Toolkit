"""Turns modules on and off to match the Enabled buttons in the preferences."""

from ..common.prefs import get_preferences
from ..modules import MODULES

# Modules whose operators and panels are currently registered in Blender.
_active_modules = []


def is_enabled(module, preferences):
    """Read the module's Enabled button, e.g. preferences.enable_utilities."""
    return getattr(preferences, f"enable_{module.MODULE_ID}")


def sync_modules():
    """Register newly enabled modules and unregister newly disabled ones."""
    preferences = get_preferences()

    for module in MODULES:
        # With no stored preferences, fall back to the default: enabled.
        wanted = preferences is None or is_enabled(module, preferences)
        active = module in _active_modules

        if wanted and not active:
            module.register()
            _active_modules.append(module)
        elif active and not wanted:
            module.unregister()
            _active_modules.remove(module)


def unregister_all():
    """Unregister every active module, last registered first."""
    while _active_modules:
        _active_modules.pop().unregister()
