"""Cover the uv minimum version check, with the command output faked."""

from pathlib import Path
from repoplone.integrations.uv import UV
from repoplone.integrations.uv import skipped_upload_warnings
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


SKIPPED = (
    "warning: `hello.plone-1.1.0-py3-none-any.whl` has a non-normalized filename "
    "(expected `hello_plone-1.1.0-py3-none-any.whl`), skipping"
)


def _uv_publishing(monkeypatch, returncode: int, stderr: str) -> UV:
    uv = UV(Path("."))

    def fake_run(command, args):
        return CompletedProcess(command, returncode, stdout="", stderr=stderr)

    monkeypatch.setattr(uv, "_run", fake_run)
    return uv


def test_publish_passes_when_uv_uploads_every_file(monkeypatch):
    uv = _uv_publishing(monkeypatch, 0, "Uploading hello_plone-1.1.0.tar.gz\n")
    assert uv.publish() is True


def test_publish_fails_when_uv_skips_a_file(monkeypatch):
    """uv exits 0 in this case: the warning is the only sign of the skip."""
    uv = _uv_publishing(monkeypatch, 0, SKIPPED + "\n")
    with pytest.raises(RuntimeError) as error:
        uv.publish()
    message = str(error.value)
    assert "skipped 1 file(s)" in message
    assert "has a non-normalized filename" in message
    assert message.endswith(", skipping")


def test_publish_reports_every_skipped_file(monkeypatch):
    second = SKIPPED.replace("hello.plone-1.1.0-py3", "hello.plone-1.1.0.tar")
    uv = _uv_publishing(monkeypatch, 0, SKIPPED + "\n" + second + "\n")
    with pytest.raises(RuntimeError, match="skipped 2 file"):
        uv.publish()


def test_publish_still_fails_on_a_non_zero_exit(monkeypatch):
    uv = _uv_publishing(monkeypatch, 1, "error: upload refused\n")
    with pytest.raises(RuntimeError, match="UV publish failed"):
        uv.publish()


@pytest.mark.parametrize(
    "output",
    [
        "Uploading hello_plone-1.1.0.tar.gz\n",
        "warning: deprecated option, see the docs\n",
        "skipping this step\n",
    ],
)
def test_skipped_upload_warnings_ignores_other_output(output):
    assert skipped_upload_warnings(output) == []


def test_skipped_upload_warnings_returns_the_warning_text():
    assert skipped_upload_warnings(SKIPPED) == [SKIPPED.removeprefix("warning: ")]
