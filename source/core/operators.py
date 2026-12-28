"""Actions of the main plugin: open the preferences, check, update, roll back."""

import bpy
from bpy.props import StringProperty

from ..common.constants import ADDON_ID
from ..common.prefs import get_preferences
from . import repository, updater
from .builds import parse_version
from .installer import schedule_install

# The first version with an updater. Older ones have no UPDATE EET button.
_FIRST_VERSION_WITH_UPDATER = (0, 0, 2)


class EET_OT_open_preferences(bpy.types.Operator):
    """Open this page of the EET preferences"""

    bl_idname = "eet.open_preferences"
    bl_label = "Open EET Preferences"

    # Which tab to show: an identifier from active_tab in preferences.py.
    tab: StringProperty(default='SETTINGS', options={'HIDDEN'})

    def execute(self, context):
        preferences = get_preferences()
        if preferences is None:
            self.report({'ERROR'}, "EET preferences not found")
            return {'CANCELLED'}

        preferences.active_tab = self.tab
        # Blender's own operator: opens the Preferences window on the Add-ons
        # page and expands the given add-on.
        bpy.ops.preferences.addon_show(module=ADDON_ID)
        return {'FINISHED'}


class EET_OT_check_updates(bpy.types.Operator):
    """Look for other versions of EET now"""

    bl_idname = "eet.check_updates"
    bl_label = "Check for Updates"

    def execute(self, context):
        updater.check_for_updates()
        return {'FINISHED'}


class EET_OT_add_repository(bpy.types.Operator):
    """Add EET to Blender's extension repositories, so Blender can download its releases"""

    bl_idname = "eet.add_repository"
    bl_label = "Add EET Repository"

    def execute(self, context):
        repository.add()
        updater.schedule_check()
        return {'FINISHED'}


class EET_OT_update(bpy.types.Operator):
    """Install the newer version of EET and switch to it"""

    bl_idname = "eet.update"
    bl_label = "UPDATE EET"

    @classmethod
    def poll(cls, context):
        # Blender greys out the button while this is False.
        return updater.state.update is not None

    def execute(self, context):
        schedule_install(updater.state.update)
        return {'FINISHED'}


class EET_OT_rollback(bpy.types.Operator):
    """Go back to the older version of EET found in the update folder"""

    bl_idname = "eet.rollback"
    bl_label = "ROLLBACK EET"

    @classmethod
    def poll(cls, context):
        build = updater.state.rollback
        return build is not None and build.supports_this_blender()

    def invoke(self, context, event):
        """Blender calls this on a click. It asks first, then runs execute()."""
        build = updater.state.rollback
        message = f"EET {build.version} was made for Blender {build.blender_min} and up."
        if parse_version(build.version) < _FIRST_VERSION_WITH_UPDATER:
            message += " It has no updater: to come back, install a newer zip by hand."

        return context.window_manager.invoke_confirm(
            self,
            event,
            title=f"Roll back to EET {build.version}?",
            message=message,
            confirm_text="Roll Back",
            icon='WARNING',
        )

    def execute(self, context):
        schedule_install(updater.state.rollback)
        return {'FINISHED'}
