"""Actions of the Export module. In Blender, a button runs an operator."""

import bpy


class EET_OT_export_placeholder(bpy.types.Operator):
    """Placeholder button, does nothing yet"""  # Blender shows this as the tooltip.

    bl_idname = "eet.export_placeholder"
    bl_label = "Export Placeholder"

    def execute(self, context):
        # Blender calls this when the button is clicked. Tool code goes here.
        return {'FINISHED'}
