"""Actions of the Utilities module. In Blender, a button runs an operator."""

import bpy


class EET_OT_utilities_placeholder(bpy.types.Operator):
    """Placeholder button, does nothing yet"""  # Blender shows this as the tooltip.

    bl_idname = "eet.utilities_placeholder"
    bl_label = "Utilities Placeholder"

    def execute(self, context):
        # Blender calls this when the button is clicked. Tool code goes here.
        return {'FINISHED'}
