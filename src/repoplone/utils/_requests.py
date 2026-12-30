from repoplone import exceptions

import httpx


def get_remote_data(url: str, headers: dict[str, str] | None = None) -> httpx.Response:
    """Get external data from an external url.

    Redirects are followed. Every transport failure, and a URL httpx refuses,
    is raised as a ``RepoPloneExternalException``.

    :param url: The URL to read.
    :param headers: Request headers; defaults to ``Accept: application/json``.
    :returns: The response, with a status code of 200.
    :raises RepoPloneExternalException: if the URL cannot be read or answers
        with another status code.
    """
    headers = headers or {"Accept": "application/json"}
    try:
        response = httpx.get(
            url,
            headers=headers,
            follow_redirects=True,
            timeout=httpx.Timeout(5.0),
        )
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise exceptions.RepoPloneExternalException(
            f"Failed to connect to {url}: {exc}"
        ) from exc
    except httpx.ReadTimeout as exc:
        raise exceptions.RepoPloneExternalException(
            f"Read timeout while connecting to {url}: {exc}"
        ) from exc
    except (httpx.RequestError, httpx.InvalidURL) as exc:
        raise exceptions.RepoPloneExternalException(
            f"Failed to fetch {url}: {exc}"
        ) from exc
    if response.status_code != 200:
        raise exceptions.RepoPloneExternalException(
            f"Failed to fetch {url}: HTTP {response.status_code}"
        )
    return response
