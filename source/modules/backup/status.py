"""What the Backup section shows about the last or running export or import.

Shown in the section itself, because the user has the Preferences window open and
a popup could appear behind it, in Blender's main window.
"""

from dataclasses import dataclass, field

from ...common.ui import redraw


@dataclass
class Status:
    """Lives in memory only, so it is empty again after a restart."""

    text: str = ""
    details: list[str] = field(default_factory=list)
    icon: str = 'INFO'

    def show(self, text, details=(), icon='INFO'):
        self.text = text
        self.details = list(details)
        self.icon = icon
        redraw()


status = Status()
