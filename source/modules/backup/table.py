"""The tables in the Breakdown of the report.

Blender's scrolling list, a UIList, can only show a CollectionProperty. The rows of
the report are therefore copied into one. It is stored in Blender's window manager,
the usual place for data that belongs to the interface and is not saved.
"""

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, CollectionProperty, IntProperty, PointerProperty, StringProperty

from .installed import SOURCE_LABELS

# The longest a list gets before it scrolls.
_MAX_ROWS = 10

_HEADERS = ("Add-On", "Source", "Backup Version", "Available Version", "Installed")
_WIDTHS = (30, 28, 16, 16, 10)  # Compared to each other, not in pixels.
_REPOSITORY_HEADERS = ("Repository", "Type", "Address or Folder", "Result")
_REPOSITORY_WIDTHS = (25, 20, 43, 12)

# The report that is shown now, to fill the table again after a file is opened.
_shown = None


class EET_PG_backup_table_row(bpy.types.PropertyGroup):
    """One row. "name" is already part of every PropertyGroup."""

    source: StringProperty()
    backup_version: StringProperty()
    available: StringProperty()
    installed: StringProperty()  # "yes", "no" or "" if not known yet.


class EET_PG_backup_repository_row(bpy.types.PropertyGroup):
    source: StringProperty()
    location: StringProperty()
    result: StringProperty()


class EET_PG_backup_table(bpy.types.PropertyGroup):
    rows: CollectionProperty(type=EET_PG_backup_table_row)
    active_index: IntProperty(name="Row")
    repositories: CollectionProperty(type=EET_PG_backup_repository_row)
    active_repository: IntProperty(name="Row")
    is_import: BoolProperty()  # Only an import has the Installed and Result columns.
    is_expanded: BoolProperty(name="Breakdown", description="Show or hide the details")


class EET_UL_backup_table(bpy.types.UIList):
    """Draws the rows. Blender does the scrolling, and the search below the list."""

    def draw_item(self, context, layout, data, item, icon, active_data, active_property, index):
        cells = _make_cells(layout, _WIDTHS, data.is_import)
        cells[0].label(text=item.name)
        cells[1].label(text=item.source)
        cells[2].label(text=item.backup_version)
        cells[3].label(text=item.available)
        if len(cells) == 5 and item.installed:
            cells[4].label(text=item.installed, icon='CHECKMARK' if item.installed == "yes" else 'X')


class EET_UL_backup_repositories(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_property, index):
        cells = _make_cells(layout, _REPOSITORY_WIDTHS, data.is_import)
        # zip() stops at the shorter one, so without a Result column it is left out.
        for cell, text in zip(cells, (item.name, item.source, item.location, item.result)):
            cell.label(text=text)


def _make_cells(layout, widths, with_last):
    """Divide a line into columns. Each split() cuts one column off the rest."""
    widths = widths if with_last else widths[:-1]
    left = sum(widths)
    cells = []
    for width in widths[:-1]:
        split = layout.split(factor=width / left)
        cells.append(split.row())
        layout = split.row()
        left -= width
    return [*cells, layout]


def draw(layout, report):
    """Draw the Breakdown row, and the tables if it is expanded."""
    table = bpy.context.window_manager.eet_backup_table
    row = layout.row()
    row.alignment = 'LEFT'
    arrow = 'DOWNARROW_HLT' if table.is_expanded else 'RIGHTARROW'
    row.prop(table, "is_expanded", icon=arrow, emboss=False)
    if not table.is_expanded:
        return

    if table.rows:
        _draw_table(layout, table, "EET_UL_backup_table", "rows", "active_index", _HEADERS, _WIDTHS)
    if table.repositories:
        _draw_table(
            layout, table, "EET_UL_backup_repositories", "repositories", "active_repository",
            _REPOSITORY_HEADERS, _REPOSITORY_WIDTHS,
        )


def _draw_table(layout, table, list_class, rows_name, index_name, headers, widths):
    column = layout.column(align=True)
    for cell, text in zip(_make_cells(column.row(), widths, table.is_import), headers):
        cell.label(text=text)
    rows = min(len(getattr(table, rows_name)), _MAX_ROWS)
    column.template_list(list_class, "", table, rows_name, table, index_name, rows=rows, maxrows=_MAX_ROWS)


def fill(report):
    """Copy the rows of the report into the tables."""
    global _shown
    _shown = report
    table = bpy.context.window_manager.eet_backup_table
    table.is_import = report.is_import
    table.rows.clear()
    for report_row in report.rows:
        row = table.rows.add()
        row.name = report_row.name
        row.source = SOURCE_LABELS[report_row.source]
        row.backup_version = report_row.backup_version
        row.available = report_row.available
        row.installed = {True: "yes", False: "no", None: ""}[report_row.installed]
    table.repositories.clear()
    for report_row in report.repositories:
        row = table.repositories.add()
        row.name = report_row.name
        row.source = report_row.source.capitalize()
        row.location = report_row.location
        row.result = report_row.result


@persistent  # Keeps the function in the list below when a .blend file is opened.
def _on_file_opened(*_arguments):
    # Opening a .blend file can replace the window manager.
    if _shown is not None:
        fill(_shown)


def register():
    bpy.types.WindowManager.eet_backup_table = PointerProperty(type=EET_PG_backup_table)
    bpy.app.handlers.load_post.append(_on_file_opened)


def unregister():
    bpy.app.handlers.load_post.remove(_on_file_opened)
    del bpy.types.WindowManager.eet_backup_table
