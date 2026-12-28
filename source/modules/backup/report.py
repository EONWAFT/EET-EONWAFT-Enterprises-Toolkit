"""The report of an export or import: one row for each extension and plugin.

The Backup section shows a summary and a table of it, and logs.py writes it to a
text file.
"""

from dataclasses import dataclass, field
from pathlib import Path

from .installed import OFFICIAL

UNKNOWN = "unknown"
NOT_FOUND = "not found"


@dataclass
class ReportRow:
    """One extension or plugin."""

    name: str
    source: str  # One of the sources in installed.py.
    backup_version: str
    available: str = ""  # The version at the source, or a text such as UNKNOWN.
    installed: bool | None = None  # Is it in this Blender now? None: not known yet.
    was_present: bool = False  # It was already installed, and was left as it is.
    note: str = ""  # What happened, or why it was not installed. For the log.


@dataclass
class RepositoryRow:
    """One repository."""

    name: str
    source: str  # REMOTE or LOCAL.
    location: str  # Its web address or folder.
    result: str = ""  # "added", "replaced", "skipped" or "not added". Only for an import.
    needs_key: bool = False  # The user has to enter an access key again.
    note: str = ""


@dataclass
class Report:
    """The result of one export or import."""

    is_import: bool
    folder: str  # The name of the backup's folder.
    rows: list[ReportRow] = field(default_factory=list)
    repositories: list[RepositoryRow] = field(default_factory=list)
    result: str = "Not finished"
    log_path: Path | None = None  # None if the log could not be saved.

    def count_extensions(self):
        return sum(row.source == OFFICIAL for row in self.rows)

    def count_plugins(self):
        return len(self.rows) - self.count_extensions()

    def get_summary(self):
        """Return the lines that are always visible."""
        lines = [
            f"Folder: {self.folder}",
            f"Extensions: {self.count_extensions()}  |  Plugins: {self.count_plugins()}"
            f"  |  Repositories: {len(self.repositories)}",
        ]
        if self.is_import:
            present = sum(row.was_present for row in self.rows)
            installed = sum(bool(row.installed) and not row.was_present for row in self.rows)
            line = f"Successfully installed: {installed} of {len(self.rows)}"
            if present:
                line += f" ({present} already installed)"
            lines.append(line)

        names = ", ".join(row.name for row in self.repositories if row.needs_key)
        if names and self.is_import:
            lines.append(f"Enter the access key again for: {names}")
        elif names:
            lines.append(f"Access keys are not saved. After an import, enter them again for: {names}")
        return lines
