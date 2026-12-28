"""Actions of the main plugin: open the preferences, order modules, check,
update, roll back."""

import bpy
from bpy.props import EnumProperty, StringProperty

from ..common.constants import ADDON_ID
from ..common.prefs import get_preferences
from . import module_list, updater
from .installer import schedule_install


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


class EET_OT_move_module(bpy.types.Operator):
    """Move this module in the custom order"""

    bl_idname = "eet.move_module"
    bl_label = "Move Module"
    bl_options = {'INTERNAL'}  # Hidden from search, it needs a module to move.

    module_id: StringProperty(options={'HIDDEN'})
    direction: EnumProperty(
        items=(('UP', "Up", ""), ('DOWN', "Down", "")),
        options={'HIDDEN'},
    )

    def execute(self, context):
        preferences = get_preferences()
        if preferences is None:
            return {'CANCELLED'}
        module_list.move(preferences, self.module_id, self.direction)
        # Blender only notices changes made by hand. This tells it to save the
        # preferences on exit.
        context.preferences.is_dirty = True
        return {'FINISHED'}


class EET_OT_check_updates(bpy.types.Operator):
    """Look for other versions of EET now"""

    bl_idname = "eet.check_updates"
    bl_label = "Check for Updates"

    def execute(self, context):
        updater.check_for_updates()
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
        return context.window_manager.invoke_confirm(
            self,
            event,
            title=f"Roll back to EET {build.version}?",
            message=f"EET {build.version} was made for Blender {build.blender_min} and up.",
            confirm_text="Roll Back",
            icon='WARNING',
        )

    def execute(self, context):
        schedule_install(updater.state.rollback)
        return {'FINISHED'}
