"""What the Backup section shows about the last or running export or import.

Shown in the section itself, because the user has the Preferences window open and
a popup could appear behind it, in Blender's main window.
"""

from dataclasses import dataclass, field

from ...common.ui import redraw
from . import logs, table
from .report import Report


@dataclass
class Status:
    """Lives in memory only, so it is empty again after a restart."""

    text: str = ""
    details: list[str] = field(default_factory=list)
    icon: str = 'INFO'
    report: Report | None = None

    def show(self, text, details=(), icon='INFO'):
        """Change the text. The report below it stays."""
        self.text = text
        self.details = list(details)
        self.icon = icon
        redraw()

    def update_report(self, report):
        """Show the report and write its log. Call again after changing it."""
        self.report = report
        logs.write(report)
        table.fill(report)
        redraw()


status = Status()
