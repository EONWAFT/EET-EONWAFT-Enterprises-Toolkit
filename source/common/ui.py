"""Drawing helpers for code that runs from a timer instead of a button."""

import bpy


def redraw():
    """Ask Blender to redraw the editors that show EET."""
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'VIEW_3D', 'PREFERENCES'}:
                area.tag_redraw()


def find_window():
    """Return the window to open a popup in: Preferences, else the main window.

    For code that runs from a timer, which has no window of its own.
    """
    windows = bpy.context.window_manager.windows
    for window in windows:
        if any(area.type == 'PREFERENCES' for area in window.screen.areas):
            return window
    return windows[0]


def show_popup(title, lines, icon='INFO'):
    """Show a popup with one label for each line of text."""

    def draw(self, context):
        for line in lines:
            self.layout.label(text=line)

    # A timer has no window of its own, and a popup needs one.
    window_manager = bpy.context.window_manager
    with bpy.context.temp_override(window=window_manager.windows[0]):
        window_manager.popup_menu(draw, title=title, icon=icon)
