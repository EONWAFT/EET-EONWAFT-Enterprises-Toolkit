"""The EET page shown in Edit > Preferences > Add-ons."""

import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty

from ..common.constants import ADDON_ID, ADDON_NAME, VERSION
from ..modules import MODULES, export, utilities, uv_texture
from . import module_manager


def _on_module_toggled(self, context):
    """Blender calls this each time a module tickbox changes."""
    module_manager.sync_modules()


class EET_AddonPreferences(bpy.types.AddonPreferences):
    # Must match the add-on's package name, or Blender won't show this page.
    bl_idname = ADDON_ID

    # Each enum item is (identifier used in code, label shown, tooltip).
    active_tab: EnumProperty(
        name="Tab",
        items=(
            ('SETTINGS', "Settings", "General settings of the toolkit"),
            ('MODULES', "Modules", "Enable modules and change their settings"),
            ('HOTKEYS', "Hotkeys", "Keyboard shortcuts of the toolkit"),
            ('UI', "UI", "Appearance of the toolkit"),
        ),
        default='SETTINGS',
    )

    # Two properties per module: "enable_<MODULE_ID>" is the tickbox and
    # "<MODULE_ID>" holds the module's own settings.
    enable_utilities: BoolProperty(
        name=utilities.LABEL,
        description="Enable the Utilities module",
        default=True,
        update=_on_module_toggled,
    )
    utilities: PointerProperty(type=utilities.SETTINGS_CLASS)

    enable_uv_texture: BoolProperty(
        name=uv_texture.LABEL,
        description="Enable the UV/Texture module",
        default=True,
        update=_on_module_toggled,
    )
    uv_texture: PointerProperty(type=uv_texture.SETTINGS_CLASS)

    enable_export: BoolProperty(
        name=export.LABEL,
        description="Enable the Export module",
        default=True,
        update=_on_module_toggled,
    )
    export: PointerProperty(type=export.SETTINGS_CLASS)

    def draw(self, context):
        """Blender calls this whenever the page needs drawing."""
        layout = self.layout

        # expand=True shows the enum as a row of buttons instead of a dropdown.
        row = layout.row()
        row.prop(self, "active_tab", expand=True)

        if self.active_tab == 'SETTINGS':
            self._draw_settings_tab(layout)
        elif self.active_tab == 'MODULES':
            self._draw_modules_tab(layout)
        elif self.active_tab == 'HOTKEYS':
            self._draw_hotkeys_tab(layout)
        elif self.active_tab == 'UI':
            self._draw_ui_tab(layout)

    def _draw_settings_tab(self, layout):
        layout.label(text=f"{ADDON_NAME} {VERSION}")
        layout.label(text="No general settings yet.")

    def _draw_modules_tab(self, layout):
        for module in MODULES:
            box = layout.box()
            # The property's name is the module label, so this draws both the
            # tickbox and the module name.
            box.prop(self, f"enable_{module.MODULE_ID}")

            # Grey out the settings while the module is disabled.
            column = box.column()
            column.enabled = module_manager.is_enabled(module, self)
            module.draw_settings(column, getattr(self, module.MODULE_ID))

    def _draw_hotkeys_tab(self, layout):
        layout.label(text="No hotkeys yet.")

    def _draw_ui_tab(self, layout):
        layout.label(text="No UI settings yet.")
