"""Actions of the UV/Texture module. In Blender, a button runs an operator."""

import bpy


class EET_OT_uv_texture_placeholder(bpy.types.Operator):
    """Placeholder button, does nothing yet"""  # Blender shows this as the tooltip.

    bl_idname = "eet.uv_texture_placeholder"
    bl_label = "UV/Texture Placeholder"

    def execute(self, context):
        # Blender calls this when the button is clicked. Tool code goes here.
        return {'FINISHED'}
