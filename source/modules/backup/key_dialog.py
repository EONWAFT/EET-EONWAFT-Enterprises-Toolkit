"""The popup that asks for the access key of a repository.

The key only passes through here. It goes from the text box to importer.py, which
gives it to Blender's own setting for the repository. EET does not save it or write
it to the log. The operators don't have 'REGISTER' in their bl_options, because
Blender would then show their values in the Info editor.
"""

import bpy
from bpy.props import EnumProperty, StringProperty

from . import importer


def _on_key_typed(self, context):
    """Blender calls this when the text box changes."""
    importer.set_typed_key(self.key)


class EET_OT_backup_enter_key(bpy.types.Operator):
    """Enter the access key of the repository"""

    bl_idname = "eet.backup_enter_key"
    bl_label = "Enter Access Key"
    bl_options = {'INTERNAL'}

    # 'PASSWORD' shows asterisks. SKIP_SAVE: Blender must not remember the value
    # for the next time.
    key: StringProperty(
        name="Access Key",
        description="Paste the access key of this repository",
        subtype='PASSWORD',
        options={'HIDDEN', 'SKIP_SAVE'},
        update=_on_key_typed,
    )

    @classmethod
    def poll(cls, context):
        return importer.get_key_request() is not None

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420, title="Repository Access Key")

    def draw(self, context):
        request = importer.get_key_request()
        if request is None:
            return
        layout = self.layout
        if request.problem:
            layout.label(text=request.problem, icon='ERROR')
        layout.label(text=f"Repository: {request.name}")
        layout.prop(self, "key", icon='LOCKED')

        # template_popup_confirm() makes a button that also closes the popup. With
        # these, Blender leaves out its own OK and Cancel.
        row = layout.row()
        for answer, text in (('CONTINUE', "Continue"), ('LATER', "Later"), ('SKIP_ALL', "Skip All for Now")):
            button = row.row()
            # The highlighted button. The Enter key clicks it too.
            button.active_default = answer == 'CONTINUE'
            button.template_popup_confirm(
                EET_OT_backup_answer_key.bl_idname, text=text, cancel_text=""
            ).answer = answer

    def execute(self, context):
        importer.answer_key('CONTINUE')
        return {'FINISHED'}

    def cancel(self, context):
        """Blender calls this when the popup is closed, for example with Esc."""
        importer.dismiss_key_popup()


class EET_OT_backup_answer_key(bpy.types.Operator):
    bl_idname = "eet.backup_answer_key"
    bl_label = "Access Key"
    bl_options = {'INTERNAL'}

    answer: EnumProperty(
        items=(
            ('CONTINUE', "Continue", "Save the key in Blender's settings for this repository"),
            ('LATER', "Later", "Leave the key of this repository empty"),
            ('SKIP_ALL', "Skip All for Now", "Leave the keys of this and all other repositories empty"),
        ),
        options={'HIDDEN', 'SKIP_SAVE'},
    )

    @classmethod
    def description(cls, context, properties):
        """Gives each button its own tooltip, from the list above."""
        return cls.bl_rna.properties["answer"].enum_items[properties.answer].description

    def execute(self, context):
        importer.answer_key(self.answer)
        return {'FINISHED'}
