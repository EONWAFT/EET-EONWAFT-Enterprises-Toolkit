"""Entry point. Blender imports this file, then calls register() when the add-on
is enabled and unregister() when it is disabled. The real work happens in core."""

from . import core


def register():
    core.register()


def unregister():
    core.unregister()
