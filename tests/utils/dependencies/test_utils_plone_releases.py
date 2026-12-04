"""Find the latest Plone release on dist.plone.org, with PyPI as the fallback.

The HTTP layer is faked: a URL that the test does not list fails the test, so
no test reaches the network.
"""

from repoplone import exceptions
from repoplone.utils.dependencies import constraints as const_utils
from repoplone.utils.dependencies import versions as versions_utils

import pytest
import requests


DIST_URL = "https://dist.plone.org/release/"
PYPI_CMFPLONE = "https://pypi.org/pypi/Products.CMFPlone/json"
PYPI_KITCONCEPT = "https://pypi.org/pypi/kitconcept.intranet/json"


class FakeResponse:
    def __init__(self, status: int = 200, text: str = "", data=None):
        self.status_code = status
        self.text = text
        self._data = data

    def json(self):
        return self._data


def pypi_answer(*releases: str) -> FakeResponse:
    return FakeResponse(data={"releases": {release: [] for release in releases}})


class FakeHTTP:
    """Canned answers by URL. Every request is recorded in ``calls``."""

    def __init__(self):
        self.routes: dict[str, object] = {}
        self.calls: list[str] = []

    def __call__(self, url, **kwargs):
        self.calls.append(url)
        if url not in self.routes:
            raise AssertionError(f"unexpected request to {url}")
        answer = self.routes[url]
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def fake_http(monkeypatch) -> FakeHTTP:
    # Clear the caches the lookups use; a name that does not exist on main is skipped.
    for name in ("pypi_package_versions", "plone_release_versions"):
        if func := getattr(versions_utils, name, None):
            func.cache_clear()
    http = FakeHTTP()
    monkeypatch.setattr(requests, "get", http)
    return http


@pytest.fixture
def listing_html(get_resource_file) -> str:
    return get_resource_file("plone_release_listing.html").read_text()


def test_latest_plone_is_read_from_dist_plone_org(fake_http, listing_html):
    """The listing has 6.2.2.1 and PyPI only 6.2.2: dist.plone.org wins."""
    fake_http.routes[DIST_URL] = FakeResponse(text=listing_html)
    fake_http.routes[PYPI_CMFPLONE] = pypi_answer("6.2.0", "6.2.2")

    latest = versions_utils.python_latest_package_version("Products.CMFPlone")

    assert latest == "6.2.2.1"
    assert PYPI_CMFPLONE not in fake_http.calls


def test_dev_pre_and_unparsable_folders_are_ignored():
    html = (
        '<a href="../">../</a>\n'
        '<a href="6.3-dev/">6.3-dev/</a>\n'
        '<a href="6.2.3rc1/">6.2.3rc1/</a>\n'
        '<a href="6.2.2a1/">6.2.2a1/</a>\n'
        '<a href="6.2-latest/">6.2-latest/</a>\n'
        '<a href="3-latest/">3-latest/</a>\n'
        '<a href="pip-resolver-test/">pip-resolver-test/</a>\n'
        '<a href="6.2.2/">6.2.2/</a>\n'
    )
    assert versions_utils.parse_plone_release_listing(html) == ["6.2.2"]


def test_unreachable_dist_plone_org_falls_back_to_pypi(fake_http):
    fake_http.routes[DIST_URL] = requests.ConnectTimeout("timed out")
    fake_http.routes[PYPI_CMFPLONE] = pypi_answer("6.1.0", "6.2.0")

    assert versions_utils.python_latest_package_version("Products.CMFPlone") == "6.2.0"


def test_dist_plone_org_error_status_falls_back_to_pypi(fake_http):
    fake_http.routes[DIST_URL] = FakeResponse(status=503)
    fake_http.routes[PYPI_CMFPLONE] = pypi_answer("6.1.0", "6.2.0")

    assert versions_utils.python_latest_package_version("Products.CMFPlone") == "6.2.0"


def test_listing_without_a_final_release_falls_back_to_pypi(fake_http):
    fake_http.routes[DIST_URL] = FakeResponse(
        text='<a href="6.3-dev/">6.3-dev/</a>\n<a href="6.3.0rc1/">6.3.0rc1/</a>\n'
    )
    fake_http.routes[PYPI_CMFPLONE] = pypi_answer("6.1.0", "6.2.0")

    assert versions_utils.python_latest_package_version("Products.CMFPlone") == "6.2.0"


def test_other_python_packages_keep_the_pypi_lookup(fake_http):
    fake_http.routes[PYPI_KITCONCEPT] = pypi_answer("1.0.0a17", "1.0.0b15")

    latest = versions_utils.python_latest_package_version("kitconcept.intranet")

    assert latest == "1.0.0b15"
    assert fake_http.calls == [PYPI_KITCONCEPT]


def test_upgrade_takes_a_dist_only_version_from_its_constraints_url(
    fake_http, listing_html, monkeypatch
):
    """6.2.2.1 is not on PyPI; the upgrade pins it and reads its constraints.txt."""
    fake_http.routes[DIST_URL] = FakeResponse(text=listing_html)
    fake_http.routes[PYPI_CMFPLONE] = pypi_answer("6.2.0", "6.2.2")
    resolved = []

    def fake_resolve(url, *args, **kwargs):
        resolved.append(url)
        return ({}, ["Products.CMFPlone==6.2.2.1", "requests==2.0"])

    monkeypatch.setattr(const_utils, "resolve_dependencies", fake_resolve)

    constraints, upstream = const_utils.fetch_package_constraints(
        "Products.CMFPlone", "6.2.2.1", {}
    )

    assert resolved == ["https://dist.plone.org/release/6.2.2.1/constraints.txt"]
    assert "Products.CMFPlone==6.2.2.1" in upstream
    assert "requests==2.0" in constraints


def test_version_on_neither_source_is_refused(fake_http):
    fake_http.routes[DIST_URL] = requests.ConnectTimeout("timed out")
    fake_http.routes[PYPI_CMFPLONE] = pypi_answer("6.2.0")

    with pytest.raises(RuntimeError, match=r"6\.2\.2\.1 not available"):
        const_utils.fetch_package_constraints("Products.CMFPlone", "6.2.2.1", {})


def test_unreadable_listing_raises_external_exception(fake_http):
    fake_http.routes[DIST_URL] = FakeResponse(status=500)

    with pytest.raises(exceptions.RepoPloneExternalException):
        versions_utils.plone_release_versions()
