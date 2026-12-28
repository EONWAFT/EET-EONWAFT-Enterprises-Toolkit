"""Writes the log files.

    <backup folder>/Backup_01_Blender_5.3.0_2026-12-28/export_log.txt
    <backup folder>/Backup_import_log_2026-12-28_14-30-05.txt

A log is written again each time something changes, so it is also there if Blender
closes halfway through an import.
"""

import re
from datetime import datetime
from pathlib import Path

import bpy

from ...common.constants import SHORT_NAME, VERSION
from .installed import SOURCE_LABELS

EXPORT_LOG_NAME = "export_log.txt"
IMPORT_LOGS_TO_KEEP = 10

# Matches only the names made by new_import_log(). \d{4} means four digits.
_IMPORT_LOG_NAME = re.compile(r"Backup_import_log_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.txt")


def new_import_log(folder):
    """Return the path for a new import log in the user's backup folder, or None."""
    path = Path(bpy.path.abspath(folder)) if folder else None
    if path is None or not path.is_dir():
        return None
    return path / f"Backup_import_log_{datetime.now():%Y-%m-%d_%H-%M-%S}.txt"


def delete_old_import_logs(folder):
    """Keep the newest import logs. Never touches files with any other name."""
    try:
        logs = [
            path for path in Path(bpy.path.abspath(folder)).iterdir()
            if _IMPORT_LOG_NAME.fullmatch(path.name) and path.is_file()
        ]
        # The names contain the date and time, so they sort from old to new.
        for path in sorted(logs, key=lambda path: path.name)[:-IMPORT_LOGS_TO_KEEP]:
            path.unlink()
    except OSError as error:
        print(f"{SHORT_NAME}: could not delete old import logs: {error}")


def write(report):
    """Write the report to its log file. Returns False if that is not possible."""
    if report.log_path is None:
        return False
    try:
        report.log_path.write_text(_make_text(report), encoding="utf-8")
    except OSError as error:
        print(f"{SHORT_NAME}: could not write {report.log_path}: {error}")
        report.log_path = None  # Removes the See Log button.
        return False
    return True


def _make_text(report):
    kind = "import" if report.is_import else "export"
    header = ["Name", "Source", "Backup version", "Available version"]
    table = [[row.name, SOURCE_LABELS[row.source], row.backup_version, row.available] for row in report.rows]
    if report.is_import:
        header.append("Installed")
        for cells, row in zip(table, report.rows):
            cells.append({True: "yes", False: "no", None: "not yet"}[row.installed])

    lines = [
        f"{SHORT_NAME} backup {kind} log",
        f"Written: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"EET {VERSION}, Blender {bpy.app.version_string}",
        f"Result: {report.result}",
        "",
        *report.get_summary(),
        "",
        *_format_table(header, table),
    ]
    if report.repositories:
        header = ["Repository", "Type", "Address or folder"]
        table = [[row.name, row.source, row.location] for row in report.repositories]
        if report.is_import:
            header.append("Result")
            for cells, row in zip(table, report.repositories):
                cells.append(row.result)
        lines += ["", *_format_table(header, table)]
    notes = [f"{row.name}: {row.note}" for row in [*report.rows, *report.repositories] if row.note]
    if notes:
        lines += ["", "Details", "-------", *notes]
    return _remove_secrets("\n".join(lines) + "\n")


def _format_table(header, table):
    """Return the lines of a table with aligned columns."""
    # The width of a column is its longest text. zip(*rows) turns rows into columns.
    widths = [max(len(text) for text in column) for column in zip(header, *table)]
    lines = [header, ["-" * width for width in widths], *table]
    return ["  ".join(text.ljust(width) for text, width in zip(cells, widths)).rstrip() for cells in lines]


def _remove_secrets(text):
    """Cut the parts of web addresses that can hold an access key.

    An error message from Blender can contain an address such as
    https://user:key@example.com/index.json?token=key
    """
    text = re.sub(r"(https?://)[^\s/@]+@", r"\1", text)
    return re.sub(r"(https?://[^\s?#]+)[?#]\S*", r"\1", text)
