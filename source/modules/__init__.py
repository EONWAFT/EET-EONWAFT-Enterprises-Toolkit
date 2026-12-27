"""List of all toolkit modules.

Every module folder provides, in its __init__.py:
    MODULE_ID       name used in code; also names its preferences properties
    LABEL           name shown to the user
    SETTINGS_CLASS  PropertyGroup that holds the module's settings
    draw_settings   draws those settings in the Modules tab
    register        adds the module's operators and panels to Blender
    unregister      removes them again

To add a module: create its folder, add it to the import and to MODULES below,
then add its two properties in core/preferences.py.
"""

from . import export, utilities, uv_texture

# The order here is the order of the sections in the Modules tab.
MODULES = (
    utilities,
    uv_texture,
    export,
)
