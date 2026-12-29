from __future__ import annotations

from pathlib import Path

import pytest


def test_packaged_qt_dependency_check_accepts_matching_icu_exports(
    tmp_path: Path,
) -> None:
    from scripts.verify_packaged_dependencies import validate_artifact

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")

    class Archive:
        toc = {
            r"PySide6\Qt6Core.dll": object(),
            "icuuc.dll": object(),
        }

        def extract(self, name: str) -> bytes:
            return name.encode("ascii")

    validate_artifact(
        artifact,
        archive_factory=lambda _path: Archive(),
        import_reader=lambda data, dependency: (
            {"ucnv_open", "ucnv_close"}
            if data == rb"PySide6\Qt6Core.dll" and dependency == "icuuc.dll"
            else set()
        ),
        export_reader=lambda data: (
            {"ucnv_open", "ucnv_close", "ucnv_reset"}
            if data == b"icuuc.dll"
            else set()
        ),
    )


def test_packaged_qt_dependency_check_rejects_incompatible_icu_exports(
    tmp_path: Path,
) -> None:
    from scripts.verify_packaged_dependencies import ArtifactDependencyError, validate_artifact

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")

    class Archive:
        toc = {
            r"PySide6\Qt6Core.dll": object(),
            "icuuc.dll": object(),
        }

        def extract(self, name: str) -> bytes:
            return name.encode("ascii")

    with pytest.raises(ArtifactDependencyError, match="ucnv_open"):
        validate_artifact(
            artifact,
            archive_factory=lambda _path: Archive(),
            import_reader=lambda _data, _dependency: {"ucnv_open", "ucnv_close"},
            export_reader=lambda _data: {"ucnv_open_78", "ucnv_close_78"},
        )


def test_packaged_qt_dependency_check_allows_system_icu(tmp_path: Path) -> None:
    from scripts.verify_packaged_dependencies import validate_artifact

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")

    class Archive:
        toc = {r"PySide6\Qt6Core.dll": object()}

        def extract(self, name: str) -> bytes:
            return name.encode("ascii")

    validate_artifact(
        artifact,
        archive_factory=lambda _path: Archive(),
        import_reader=lambda _data, _dependency: {"ucnv_open"},
        export_reader=lambda _data: set(),
    )
