"""Describes toolkit versions: what they are called and which Blender they need."""

import tomllib
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

import bpy

from ..common.constants import MANIFEST_ID, MANIFEST_NAME, SHORT_NAME

# What can go wrong when reading a zip: file missing, not a zip, damaged data,
# password-protected, a required manifest entry missing, or a malformed value.
_ZIP_ERRORS = (OSError, zipfile.BadZipFile, zlib.error, RuntimeError, KeyError, ValueError)


def parse_version(text):
    """Turn "0.0.10" into (0, 0, 10).

    Python compares tuples number by number, so (0, 0, 10) > (0, 0, 9). As text,
    "0.0.10" would come before "0.0.9". Raises ValueError for anything that is
    not whole numbers separated by dots.
    """
    return tuple(int(part) for part in text.split("."))


@dataclass(frozen=True)
class Build:
    """One version of the toolkit, either a zip on disk or an online release."""

    path: Path | None  # None for an online release.
    version: str
    blender_min: str
    blender_max: str  # Empty when the manifest sets no upper limit.

    @classmethod
    def from_manifest(cls, manifest, path=None):
        """Make a Build from manifest values.

        A zip's manifest and an entry in the online release list use the same
        names, so both come through here. Raises KeyError or ValueError if a
        value is missing or malformed.
        """
        build = cls(
            path=path,
            version=str(manifest["version"]),
            blender_min=str(manifest["blender_version_min"]),
            blender_max=str(manifest.get("blender_version_max", "")),
        )
        # Fail here, rather than later, if a version is malformed.
        for text in (build.version, build.blender_min, build.blender_max or "0"):
            parse_version(text)
        return build

    def supports_this_blender(self):
        """Apply the same rule as Blender's installer: min <= running < max."""
        running = bpy.app.version
        if running < parse_version(self.blender_min):
            return False
        return not self.blender_max or running < parse_version(self.blender_max)


def read_zip(path):
    """Return the Build for a zip, or None if it is not a usable toolkit zip."""
    try:
        with zipfile.ZipFile(path) as archive:
            manifest = tomllib.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
        if manifest["id"] != MANIFEST_ID:
            return None  # A different add-on.
        return Build.from_manifest(manifest, path)
    except _ZIP_ERRORS as error:
        # For example a half-finished download, or a zip without a manifest.
        print(f"{SHORT_NAME}: skipped {path.name}: {error}")
        return None


def find_zips(folder):
    """Return every toolkit build in the folder, lowest version first."""
    builds = [read_zip(path) for path in folder.glob("*.zip")]
    return sorted(
        (build for build in builds if build is not None),
        key=lambda build: parse_version(build.version),
    )


def is_intact(build):
    """True if the zip still holds the same build and all its files are readable."""
    if read_zip(build.path) != build:
        return False
    try:
        with zipfile.ZipFile(build.path) as archive:
            # testzip() returns the name of the first damaged file, or None.
            return archive.testzip() is None
    except _ZIP_ERRORS:
        return False


def read_installed_version(manifest_path):
    """Return the version in an installed manifest, or "" if there is none."""
    try:
        return tomllib.loads(manifest_path.read_text(encoding="utf-8"))["version"]
    except (OSError, KeyError, ValueError):
        return ""
