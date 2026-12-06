"""The CI wheel check must fail closed instead of importing the working checkout."""

import subprocess
import zipfile
from pathlib import Path

import pytest
from scripts.check_wheel import _REQUIRED_FILES, check_wheel


def test_wheel_check_rejects_missing_resources(tmp_path: Path) -> None:
    wheel = tmp_path / "missing.whl"
    with zipfile.ZipFile(wheel, "w"):
        pass
    with pytest.raises(ValueError, match="missing required resources"):
        check_wheel(wheel, tmp_path / "unused-release")


def test_wheel_check_rejects_path_traversal(tmp_path: Path) -> None:
    wheel = tmp_path / "unsafe.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for name in _REQUIRED_FILES:
            archive.writestr(name, "fixture")
        archive.writestr("../escape", "not allowed")
    with pytest.raises(ValueError, match="unsafe wheel member"):
        check_wheel(wheel, tmp_path / "unused-release")


def test_wheel_check_cannot_use_source_modules_to_hide_a_broken_wheel(tmp_path: Path) -> None:
    wheel = tmp_path / "no-modules.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for name in _REQUIRED_FILES:
            archive.writestr(name, "fixture")
    with pytest.raises(subprocess.CalledProcessError):
        check_wheel(wheel, tmp_path / "unused-release")
