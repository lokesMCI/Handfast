"""The reviewed manifests that ship with the SDK."""

from __future__ import annotations

from pathlib import Path

from handfast.core.objects import Manifest
from handfast.guard import load_manifests


def builtin_dir() -> Path:
    here = Path(__file__).parent
    packed = here / "_manifests"
    return packed if packed.is_dir() else here.parents[1] / "manifests"


def builtin_manifests() -> dict[str, Manifest]:
    return load_manifests(builtin_dir())
