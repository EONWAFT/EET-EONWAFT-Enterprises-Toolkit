"""Drawing helpers for code that runs from a timer instead of a button."""

import bpy


def redraw():
    """Ask Blender to redraw the editors that show EET."""
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'VIEW_3D', 'PREFERENCES'}:
                area.tag_redraw()


def show_popup(title, lines, icon='INFO'):
    """Show a popup with one label for each line of text."""

    def draw(self, context):
        for line in lines:
            self.layout.label(text=line)

    # A timer has no window of its own, and a popup needs one.
    window_manager = bpy.context.window_manager
    with bpy.context.temp_override(window=window_manager.windows[0]):
        window_manager.popup_menu(draw, title=title, icon=icon)
