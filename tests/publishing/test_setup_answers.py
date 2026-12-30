"""Answers of npm to the trust list and the placeholder: which ones are accepted."""

from repoplone.publishing import setup

import httpx
import json
import pytest


# The same values as the fake registry of conftest.py.
PUBLISH_TOKEN = "npm_PUBLISHSECRET9876543210"  # noqa: S105 a fake token of the fake registry
NAME = "@plone/form-block"
REPO = "plone/form-block"
OTHER = "acme/other"


def _run(settings_obj, ui, **kwargs):
    values = {"repository": REPO, "yes": True}
    values.update(kwargs)
    return setup.run(settings_obj, setup.Options(**values), ui.interaction())


def _item(result) -> setup.Item:
    return next(i for i in result.items if i.package.name == NAME)


def _config(repository: str) -> dict:
    return {
        "type": "github",
        "id": "9",
        "claims": {
            "repository": repository,
            "workflow_ref": {"file": "release.yml"},
            "environment": "release",
        },
    }


@pytest.fixture
def one(settings, make_package):
    return settings([make_package(NAME)])


def test_one_listed_publisher_as_a_single_object_is_read_as_a_list_of_one(
    one, make_npm, ui
):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.trust_body = json.dumps(_config(OTHER)).encode()
    result = _run(one, ui)
    assert not _item(result).failed
    assert npm.delete_calls == []
    assert npm.create_calls == 1
    assert [c["claims"]["repository"] for c in npm.trust] == [REPO]


@pytest.mark.parametrize(
    "body",
    [
        b'{"error": "not allowed"}',
        b"{}",
        b'"a string"',
        b'[{"type": "github", "id": "9", "claims": {}}, 1]',
    ],
)
def test_an_answer_of_another_shape_fails_the_package(one, make_npm, ui, body):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.trust_body = body
    result = _run(one, ui)
    item = _item(result)
    assert item.failed
    assert "unexpected document" in item.detail
    assert npm.create_calls == 0
    assert npm.delete_calls == []


def test_an_empty_answer_means_no_publisher(one, make_npm, ui):
    npm = make_npm()
    npm.serve("1.0.0")
    npm.trust_body = b""
    result = _run(one, ui)
    assert not _item(result).failed
    assert npm.create_calls == 1


def test_a_transport_error_on_the_placeholder_does_not_say_nothing_changed(
    one, make_npm, ui
):
    npm = make_npm()
    npm.publish_error = httpx.ReadTimeout("slow")
    result = _run(one, ui, publish_token=PUBLISH_TOKEN)
    item = _item(result)
    assert item.failed
    assert "not known whether npm accepted the placeholder" in item.detail
    assert "Running the command again is safe" in item.detail
    assert "Nothing was changed" not in item.detail
    assert "refused" not in item.detail
    assert npm.trust == []


def test_a_refused_placeholder_says_nothing_was_changed(one, make_npm, ui):
    npm = make_npm()
    npm.publish_status = 403
    npm.publish_refusal = "forbidden"
    result = _run(one, ui, publish_token=PUBLISH_TOKEN)
    item = _item(result)
    assert item.failed
    assert "npm refused the placeholder" in item.detail
    assert "Nothing was changed" in item.detail
