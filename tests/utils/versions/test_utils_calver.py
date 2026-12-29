from datetime import date
from repoplone.utils.versions import calver

import pytest


TODAY = date.today().strftime("%Y%m%d")


@pytest.mark.parametrize(
    "bump",
    [
        "calver",
    ],
)
def test_bumps(bump: str):
    func = calver.bumps
    result = func()
    assert bump in result


@pytest.mark.parametrize(
    "desired_version,original_version,expected",
    [
        ["calver", f"{TODAY}.1", f"{TODAY}.2"],
        ["calver", "20250605.1", f"{TODAY}.1"],
    ],
)
def test_next_version(desired_version: str, original_version: str, expected: str):
    result = calver.next_version(desired_version, original_version)
    assert result == expected


@pytest.mark.parametrize(
    "original_version",
    ["0.0.0", "1.0", "2026122.1", "20261228.0", "20261228.01", "20261228", "x.1"],
)
def test_next_version_refuses_current_version_not_calver(original_version: str):
    with pytest.raises(calver.InvalidCalverVersion) as exc:
        calver.next_version("calver", original_version)
    assert exc.value.message == (
        f"{original_version} is not a calver version (YYYYMMDD.N)"
    )
