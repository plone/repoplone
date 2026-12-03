"""Cover the uv minimum version check, with the command output faked."""

from pathlib import Path
from repoplone.integrations.uv import UV
from subprocess import CompletedProcess

import pytest


def _uv_with_version_output(monkeypatch, returncode: int, stdout: str) -> UV:
    uv = UV(Path("."))

    def fake_run(command, args):
        return CompletedProcess(command, returncode, stdout=stdout, stderr="")

    monkeypatch.setattr(uv, "_run", fake_run)
    return uv


@pytest.mark.parametrize(
    "returncode, stdout, expected",
    [
        pytest.param(0, "uv 0.8.15 (8473ecba1 2025-09-03)\n", True, id="minimum"),
        pytest.param(0, "uv 0.9.0 (abcdef 2025-10-01)\n", True, id="newer"),
        pytest.param(0, "uv 0.8.14 (8473ecba1 2025-09-01)\n", False, id="older"),
        pytest.param(0, "", False, id="no-output"),
        pytest.param(0, "uv not-a-version\n", False, id="unparsable"),
        pytest.param(127, "", False, id="command-failed"),
    ],
)
def test_check_version(monkeypatch, returncode, stdout, expected):
    uv = _uv_with_version_output(monkeypatch, returncode, stdout)
    assert uv.check_version() is expected


def test_run_is_gone():
    """UV.run had no caller; the release path calls build and publish itself."""
    assert not hasattr(UV, "run")
