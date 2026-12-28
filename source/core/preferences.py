"""The EET page shown in Edit > Preferences > Add-ons."""

import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty

from ..common.constants import ADDON_ID, REPOSITORY_NAME, REPOSITORY_URL
from ..modules import MODULES, export, utilities, uv_texture
from . import module_manager, repository, updater
from .installer import INSTALLED_IN
from .operators import EET_OT_check_updates, EET_OT_rollback
from .update_ui import draw_update_status


def _on_module_toggled(self, context):
    """Blender calls this each time a module tickbox changes."""
    module_manager.sync_modules()


def _on_update_source_changed(self, context):
    """Check again when the update method or folder changes."""
    updater.schedule_check()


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

    update_method: EnumProperty(
        name="Update From",
        items=(
            ('LOCAL', "Local Folder", "Use zips that you save in a folder"),
            ('ONLINE', "Online Repository", "Get new releases from GitHub"),
        ),
        default='LOCAL',
        update=_on_update_source_changed,
    )
    # 'DIR_PATH' adds the button that opens a folder browser.
    update_folder: StringProperty(
        name="Update Folder",
        description="Folder where you save the EET zip files",
        subtype='DIR_PATH',
        update=_on_update_source_changed,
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
        # Always first. Other general settings go below this box.
        self._draw_updates(layout.box())

    def _draw_updates(self, layout):
        row = layout.row()
        row.label(text="Updates")
        row.operator(EET_OT_check_updates.bl_idname, icon='FILE_REFRESH')

        draw_update_status(layout)

        layout.separator()
        layout.row().prop(self, "update_method", expand=True)

        if self.update_method == 'LOCAL':
            layout.prop(self, "update_folder")
            self._draw_rollback(layout)
        else:
            self._draw_online(layout)

    def _draw_online(self, layout):
        entry = repository.find()
        if entry is not None:  # None until the first online check adds it.
            layout.label(text=f"Blender repository: {REPOSITORY_NAME}", icon='CHECKMARK')
            if entry.module != INSTALLED_IN:
                layout.label(text="The first online update moves EET into this repository.")
                layout.label(text="Your settings are kept.")

        if not bpy.app.online_access:
            # Blender's own button: opens the page with "Allow Online Access".
            layout.operator("extensions.userpref_show_online", text="Open Network Settings", icon='INTERNET')

        button = layout.operator("wm.url_open", text="Open GitHub Releases", icon='URL')
        button.url = f"{REPOSITORY_URL}/releases"

    def _draw_rollback(self, layout):
        build = updater.state.rollback
        if build is None:
            found = "No older version found"
        elif build.supports_this_blender():
            found = f"Found version {build.version}"
        else:
            found = f"Version {build.version} does not support this Blender"

        row = layout.row()
        row.operator(EET_OT_rollback.bl_idname, icon='LOOP_BACK')
        row.label(text=found)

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
