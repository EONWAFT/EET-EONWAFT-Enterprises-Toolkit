"""The EET page shown in Edit > Preferences > Add-ons."""

import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty

from ..common.constants import ADDON_ID, REPOSITORY_NAME, REPOSITORY_URL
from ..modules import MODULES, backup, export, utilities, uv_texture
from . import module_list, module_manager, repository, updater
from .installer import INSTALLED_IN
from .operators import EET_OT_check_updates, EET_OT_move_module, EET_OT_rollback
from .update_ui import draw_update_status


def _on_module_toggled(self, context):
    """Blender calls this each time a module is enabled or disabled."""
    module_manager.sync_modules()


def _on_update_source_changed(self, context):
    """Check again when the update method or folder changes."""
    updater.schedule_check()


_EXPAND_TIP = "Show or hide the settings of this module"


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

    # How the Modules tab lists the modules. Blender keeps these when a new
    # version of EET is installed, like all other settings here.
    module_filter: EnumProperty(
        name="Show",
        items=(
            ('ALL', "All", "Show all modules, enabled and disabled"),
            ('ACTIVE', "Active", "Show only the modules that are enabled"),
            ('INACTIVE', "Inactive", "Show only the modules that are disabled"),
        ),
        default='ALL',
    )
    module_sort: EnumProperty(
        name="Sort",
        items=(
            ('CUSTOM', "Custom", "Use your own order, which you change with the arrows"),
            ('ASCENDING', "A to Z", "Sort by name, from A to Z"),
            ('DESCENDING', "Z to A", "Sort by name, from Z to A"),
        ),
        default='CUSTOM',
    )
    # The custom order, as MODULE_IDs separated by commas. See module_list.py.
    module_order: StringProperty(options={'HIDDEN'})

    # Three properties per module: "enable_<MODULE_ID>" is the Enabled button,
    # "expand_<MODULE_ID>" is the arrow that shows or hides the module's section,
    # and "<MODULE_ID>" holds the module's own settings.
    enable_utilities: BoolProperty(
        name=utilities.LABEL,
        description="Enable the Utilities module",
        default=True,
        update=_on_module_toggled,
    )
    expand_utilities: BoolProperty(name=utilities.LABEL, description=_EXPAND_TIP)
    utilities: PointerProperty(type=utilities.SETTINGS_CLASS)

    enable_uv_texture: BoolProperty(
        name=uv_texture.LABEL,
        description="Enable the UV/Texture module",
        default=True,
        update=_on_module_toggled,
    )
    expand_uv_texture: BoolProperty(name=uv_texture.LABEL, description=_EXPAND_TIP)
    uv_texture: PointerProperty(type=uv_texture.SETTINGS_CLASS)

    enable_export: BoolProperty(
        name=export.LABEL,
        description="Enable the Export module",
        default=True,
        update=_on_module_toggled,
    )
    expand_export: BoolProperty(name=export.LABEL, description=_EXPAND_TIP)
    export: PointerProperty(type=export.SETTINGS_CLASS)

    enable_backup: BoolProperty(
        name=backup.LABEL,
        description="Enable the Backup module",
        default=True,
        update=_on_module_toggled,
    )
    expand_backup: BoolProperty(name=backup.LABEL, description=_EXPAND_TIP)
    backup: PointerProperty(type=backup.SETTINGS_CLASS)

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
        self._draw_module_filter(layout)

        modules = module_list.get_visible(self)
        if not modules:
            layout.label(text=f"No {self.module_filter.lower()} modules.")

        for index, module in enumerate(modules):
            box = layout.box()
            is_enabled = module_manager.is_enabled(module, self)
            # The name goes to the left half, the buttons to the right edge.
            header = box.split(factor=0.5)
            self._draw_module_name(header, module, is_enabled)
            buttons = header.row()
            buttons.alignment = 'RIGHT'
            if self.module_sort == 'CUSTOM':
                arrows = buttons.row(align=True)
                self._draw_arrow(arrows, module, 'UP', enabled=index > 0)
                self._draw_arrow(arrows, module, 'DOWN', enabled=index < len(modules) - 1)
            self._draw_enable_button(buttons, module, is_enabled)

            # A disabled module has no registered buttons, so there is nothing
            # to draw for it.
            if is_enabled and getattr(self, f"expand_{module.MODULE_ID}"):
                module.draw_settings(box.column(), getattr(self, module.MODULE_ID))

    def _draw_module_name(self, layout, module, is_enabled):
        """Draw the name, with an arrow if there is a section to expand."""
        row = layout.row()
        row.alignment = 'LEFT'
        if not is_enabled:
            row.label(text=module.LABEL, icon='BLANK1')  # An empty icon as wide as the arrow.
            return
        name = f"expand_{module.MODULE_ID}"
        icon = 'DOWNARROW_HLT' if getattr(self, name) else 'RIGHTARROW'
        # emboss=False draws only the icon and text, so the name can be clicked too.
        row.prop(self, name, icon=icon, emboss=False)

    def _draw_enable_button(self, layout, module, is_enabled):
        button = layout.row()
        # A fixed width, so the button stays the same size when its text changes.
        button.ui_units_x = 4.5
        # toggle=1 draws a button that stays pressed instead of a tickbox.
        button.prop(
            self,
            f"enable_{module.MODULE_ID}",
            text="Enabled" if is_enabled else "Disabled",
            toggle=1,
        )

    def _draw_module_filter(self, layout):
        """Draw the filter and sort buttons on one line."""
        row = layout.row()
        # Keeps each button as small as its text, also in a wide window.
        row.alignment = 'LEFT'

        # prop_enum() draws one choice of an EnumProperty as a button. The tooltip
        # is the text written next to that choice at the top of this class.
        row.label(text="Show:")
        buttons = row.row(align=True)
        buttons.prop_enum(self, "module_filter", 'ALL')
        buttons.prop_enum(self, "module_filter", 'ACTIVE', text="", icon='CHECKBOX_HLT')
        buttons.prop_enum(self, "module_filter", 'INACTIVE', text="", icon='CHECKBOX_DEHLT')

        row.label(text="Sort by:")
        buttons = row.row(align=True)
        buttons.prop_enum(self, "module_sort", 'CUSTOM')
        # Text, because Blender has an icon for A to Z but none for Z to A.
        buttons.prop_enum(self, "module_sort", 'ASCENDING', text="AZ")
        buttons.prop_enum(self, "module_sort", 'DESCENDING', text="ZA")

    def _draw_arrow(self, layout, module, direction, enabled):
        button_row = layout.row(align=True)
        button_row.enabled = enabled
        # The icons are called TRIA_UP and TRIA_DOWN.
        button = button_row.operator(EET_OT_move_module.bl_idname, text="", icon=f"TRIA_{direction}")
        button.module_id = module.MODULE_ID
        button.direction = direction

    def _draw_hotkeys_tab(self, layout):
        layout.label(text="No hotkeys yet.")

    def _draw_ui_tab(self, layout):
        layout.label(text="No UI settings yet.")
