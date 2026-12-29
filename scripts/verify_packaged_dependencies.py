"""Validate binary dependencies embedded in the packaged executable."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Callable, Sequence

import pefile
from PyInstaller.archive.readers import CArchiveReader


class ArtifactDependencyError(RuntimeError):
    """Raised when bundled binaries cannot satisfy each other's imports."""


def _normalized_name(name: str) -> str:
    return name.replace("/", "\\").casefold()


def _read_import_names(image: bytes, dependency: str) -> set[str]:
    pe = pefile.PE(data=image, fast_load=True)
    pe.parse_data_directories(
        directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]]
    )
    expected = dependency.casefold()
    for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
        if entry.dll.decode(errors="replace").casefold() != expected:
            continue
        return {
            imported.name.decode(errors="replace")
            for imported in entry.imports
            if imported.name is not None
        }
    return set()


def _read_export_names(image: bytes) -> set[str]:
    pe = pefile.PE(data=image, fast_load=True)
    pe.parse_data_directories(
        directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]]
    )
    directory = getattr(pe, "DIRECTORY_ENTRY_EXPORT", None)
    return {
        symbol.name.decode(errors="replace")
        for symbol in getattr(directory, "symbols", [])
        if symbol.name is not None
    }


def validate_artifact(
    artifact: Path,
    *,
    archive_factory: Callable[[str], object] = CArchiveReader,
    import_reader: Callable[[bytes, str], set[str]] = _read_import_names,
    export_reader: Callable[[bytes], set[str]] = _read_export_names,
) -> None:
    artifact = Path(artifact)
    if not artifact.is_file() or artifact.stat().st_size == 0:
        raise ArtifactDependencyError(f"artifact is missing or empty: {artifact}")

    archive = archive_factory(str(artifact))
    names = list(getattr(archive, "toc"))
    by_normalized = {_normalized_name(name): name for name in names}
    qt_name = by_normalized.get(r"pyside6\qt6core.dll")
    if qt_name is None:
        raise ArtifactDependencyError("packaged executable is missing PySide6\\Qt6Core.dll")

    icu_name = next(
        (
            name
            for name in names
            if _normalized_name(name).rsplit("\\", 1)[-1] == "icuuc.dll"
        ),
        None,
    )
    if icu_name is None:
        return

    required = import_reader(getattr(archive, "extract")(qt_name), "icuuc.dll")
    if not required:
        return
    provided = export_reader(getattr(archive, "extract")(icu_name))
    missing = sorted(required - provided)
    if not missing:
        return

    preview = ", ".join(missing[:8])
    suffix = "" if len(missing) <= 8 else f" (+{len(missing) - 8} more)"
    raise ArtifactDependencyError(
        "bundled icuuc.dll is incompatible with PySide6\\Qt6Core.dll; "
        f"missing exports: {preview}{suffix}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", type=Path, default=Path("dist/DesktopCleaner.exe"))
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        validate_artifact(args.artifact)
    except (ArtifactDependencyError, OSError, ValueError) as exc:
        print(f"[artifact-check] {exc}", file=sys.stderr)
        return 1
    print("[artifact-check] Packaged binary dependencies are compatible.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
