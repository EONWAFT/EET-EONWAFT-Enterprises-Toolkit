"""Names and values used across the toolkit."""

import tomllib
from pathlib import Path

from .. import __package__ as _root_package

# The add-on's full package name. Blender decides it at install time, for example
# "bl_ext.user_default.eet_eonwaft_enterprises_toolkit", so it is never typed by hand.
# str() tells the code checker that this is always text, never None.
ADDON_ID = str(_root_package)

ADDON_NAME = "EET - EONWAFT Enterprises Toolkit"
SHORT_NAME = "EET"

REPOSITORY_URL = "https://github.com/EONWAFT/EET-EONWAFT-Enterprises-Toolkit"

# The list of releases that Blender reads. GitHub always points this address at
# the files of the latest release. .github/workflows/release.yml uploads it.
REPOSITORY_INDEX_URL = f"{REPOSITORY_URL}/releases/latest/download/index.json"

# The name shown in Blender's list of repositories.
REPOSITORY_NAME = "EONWAFT Enterprises"

MANIFEST_NAME = "blender_manifest.toml"

# __file__ is this file. Its parent is common, and the parent of that is the
# add-on's root folder, where the manifest is.
MANIFEST_PATH = Path(__file__).parent.parent / MANIFEST_NAME

with MANIFEST_PATH.open("rb") as _manifest_file:
    _manifest = tomllib.load(_manifest_file)

# Read once, when Blender loads the add-on. This stays the version of the running
# code, even after an update has replaced the manifest on disk.
VERSION = _manifest["version"]

# The add-on's id without Blender's prefix: "eet_eonwaft_enterprises_toolkit".
MANIFEST_ID = _manifest["id"]
