"""Names and values used across the toolkit."""

import tomllib
from pathlib import Path

# The add-on's full package name. Blender decides it at install time, for example
# "bl_ext.user_default.eonwaft_enterprises_toolkit", so it is never typed by hand.
from .. import __package__ as ADDON_ID

ADDON_NAME = "EONWAFT Enterprises Toolkit"
SHORT_NAME = "EET"

# __file__ is this file. Its parent is common, and the parent of that is the
# add-on's root folder, where the manifest is.
_MANIFEST_PATH = Path(__file__).parent.parent / "blender_manifest.toml"

with _MANIFEST_PATH.open("rb") as _manifest_file:
    VERSION = tomllib.load(_manifest_file)["version"]
