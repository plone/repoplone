"""Build the placeholder release that creates a package on npm.

npm only accepts a trusted publisher for a package that exists, so a package
that is not on npm yet gets a placeholder: the smallest valid package, a
``package.json`` and a ``README.md``. npm's own temporary ``0.0.0-stage``
version is not made here: npm creates it while it holds back a first version.
"""

from repoplone.publishing._provider import Provider
from repoplone.publishing._types import Target

import base64
import gzip
import hashlib
import io
import json
import tarfile


PLACEHOLDER_VERSION = "0.0.0"
# npm packs every file with this date, so tarballs are reproducible.
PACK_MTIME = 499162500  # 1985-10-26T08:15:00Z
README = """# {name}

This is a placeholder release, published to create the package on npm so that
trusted publishing can be configured for it.

The real releases are published from {url} by GitHub Actions.
"""


def manifest(name: str, version: str, url: str) -> dict[str, object]:
    """Return the ``package.json`` of the placeholder.

    :param name: Package name.
    :param version: Placeholder version.
    :param url: Web address of the repository that will publish.
    :returns: The manifest.
    """
    return {
        "name": name,
        "version": version,
        "description": f"Placeholder for {name}, to set up trusted publishing.",
        "repository": {"type": "git", "url": f"git+{url}.git"},
    }


def _add_file(archive: tarfile.TarFile, path: str, data: bytes) -> None:
    """Add a file with the fixed metadata of npm packs.

    :param archive: The tarball being written.
    :param path: Path inside the tarball.
    :param data: Content of the file.
    """
    info = tarfile.TarInfo(name=path)
    info.size = len(data)
    info.mtime = PACK_MTIME
    info.mode = 0o644
    info.uname = info.gname = ""
    archive.addfile(info, io.BytesIO(data))


def tarball(name: str, version: str, url: str) -> bytes:
    """Pack the placeholder as an npm tarball.

    :param name: Package name.
    :param version: Placeholder version.
    :param url: Web address of the repository that will publish.
    :returns: The gzipped tarball.
    """
    package_json = json.dumps(manifest(name, version, url), indent=2) + "\n"
    readme = README.format(name=name, url=url)
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        _add_file(archive, "package/package.json", package_json.encode())
        _add_file(archive, "package/README.md", readme.encode())
    return gzip.compress(raw.getvalue(), mtime=0)


def publish_document(
    name: str,
    target: Target,
    provider: Provider,
    registry: str,
    version: str = PLACEHOLDER_VERSION,
    tag: str = "latest",
) -> dict[str, object]:
    """Return the JSON document to ``PUT`` to the registry to publish.

    :param name: Package name.
    :param target: The workflow that will publish the real releases.
    :param provider: Publishing provider, for the repository address.
    :param registry: Registry URL, such as ``https://registry.npmjs.org``.
    :param version: Placeholder version.
    :param tag: Dist-tag for the version.
    :returns: The publish document.
    """
    url = provider.repository_url(target)
    data = tarball(name, version, url)
    version_manifest = manifest(name, version, url)
    tarball_name = f"{name.rsplit('/', 1)[-1]}-{version}.tgz"
    tarball_url = f"{registry.rstrip('/')}/{name}/-/{tarball_name}"
    integrity = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
    version_manifest |= {
        "_id": f"{name}@{version}",
        "readme": README.format(name=name, url=url),
        "dist": {
            "integrity": integrity,
            # SHA-1 is the digest npm still records next to the integrity.
            "shasum": hashlib.sha1(data, usedforsecurity=False).hexdigest(),
            "tarball": tarball_url,
        },
    }
    return {
        "_id": name,
        "name": name,
        "description": version_manifest["description"],
        "dist-tags": {tag: version},
        "versions": {version: version_manifest},
        "access": "public",
        "_attachments": {
            tarball_name: {
                "content_type": "application/octet-stream",
                "data": base64.b64encode(data).decode(),
                "length": len(data),
            }
        },
    }
