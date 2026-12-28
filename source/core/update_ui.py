"""Update status, drawn both in the EET General panel and in the preferences."""

from ..common.constants import VERSION
from . import updater
from .operators import EET_OT_update


def draw_update_status(layout):
    """Draw the installed version, the message and, if needed, the button."""
    state = updater.state
    column = layout.column()
    column.label(text=f"Installed version: {VERSION}")

    if not state.checked:
        column.label(text="Checking for updates...")
    elif state.problem:
        column.label(text=state.problem, icon='INFO')
    elif state.update:
        column.label(text="A newer version of EET is available!", icon='INFO')
        column.label(text=f"New version: {state.update.version}")
        column.operator(EET_OT_update.bl_idname, icon='IMPORT')
    else:
        column.label(text="EET is up to date!", icon='CHECKMARK')
