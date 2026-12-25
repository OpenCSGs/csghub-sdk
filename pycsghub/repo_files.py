"""Browse repository files without downloading a full snapshot.

Server endpoints (see starhub-server ``api/router/api.go``)::

    GET /api/v1/{type}s/:namespace/:name/tree?path=&ref=
    GET /api/v1/{type}s/:namespace/:name/raw/*file_path?ref=
    GET /api/v1/{type}s/:namespace/:name/last_commit?ref=

Models, spaces, codes, mcps and skills allow anonymous reads for public
repositories. Dataset tree/raw endpoints require login, so pass a token or
set ``CSGHUB_TOKEN`` / the token file for dataset repositories.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import requests

from pycsghub.constants import REPO_TYPE_DATASET, REPO_TYPE_MODEL
from pycsghub.errors import AuthenticationError, RequestError
from pycsghub.utils import (
    build_csg_headers,
    check_repo_type,
    get_endpoint,
    get_repo_url_prefix,
    model_id_to_group_owner_name,
)

logger = logging.getLogger(__name__)

_TIMEOUT = 30


@dataclass
class FileInfo:
    """A single entry returned by the repository tree endpoint."""

    path: str
    size: int = 0
    type: str = ""

    @classmethod
    def from_payload(cls, item: Mapping[str, Any]) -> FileInfo:
        path = item.get("path") or item.get("name") or ""
        try:
            size = int(item.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        return cls(
            path=str(path),
            size=size,
            type=str(item.get("type") or ""),
        )


@dataclass
class CommitInfo:
    """Summary of a repository's last commit."""

    id: str
    message: str
    author: str
    time: str

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> CommitInfo:
        return cls(
            id=str(payload.get("id") or payload.get("sha") or ""),
            message=str(payload.get("message") or ""),
            author=str(
                payload.get("author_name")
                or payload.get("committer_name")
                or payload.get("author")
                or ""
            ),
            time=str(
                payload.get("authored_date")
                or payload.get("committer_date")
                or payload.get("created_at")
                or payload.get("time")
                or ""
            ),
        )


def list_repo_files(
    repo_id: str,
    repo_type: str = REPO_TYPE_MODEL,
    revision: str | None = None,
    path: str | None = None,
    endpoint: str | None = None,
    token: str | None = None,
) -> list[FileInfo]:
    """List files in a repository directory.

    Args:
        repo_id: Repository ID in ``namespace/name`` form.
        repo_type: One of model, dataset, space, code, mcp or skill.
        revision: Branch, tag or commit ref; server default branch when omitted.
        path: Directory path inside the repository; root when omitted.
        endpoint: CSGHub server endpoint; uses ``CSGHUB_DOMAIN`` / default when omitted.
        token: Access token; resolved from ``CSGHUB_TOKEN`` / token file when omitted.

    Returns:
        List of :class:`FileInfo` entries for the requested directory.
    """
    normalized_type = _normalize_repo_type(repo_type)
    namespace, name = _split_repo_id(repo_id)
    logger.debug("list repo files repo_id=%s repo_type=%s revision=%s path=%s", repo_id, normalized_type, revision, path)
    url = _repo_url(
        endpoint=endpoint,
        repo_type=normalized_type,
        namespace=namespace,
        name=name,
        suffix="/tree",
    )
    params: dict[str, str] = {}
    if path:
        params["path"] = path
    if revision:
        params["ref"] = revision
    data = _request_json(
        url,
        params=params,
        token=token,
        repo_type=normalized_type,
    )
    if data is None:
        return []
    if not isinstance(data, list):
        raise RequestError(f"Unexpected tree response from GET {url}: {data!r}")
    return [FileInfo.from_payload(item) for item in data if isinstance(item, Mapping)]


def read_repo_file(
    repo_id: str,
    path_in_repo: str,
    repo_type: str = REPO_TYPE_MODEL,
    revision: str | None = None,
    endpoint: str | None = None,
    token: str | None = None,
) -> bytes:
    """Read a single file from a repository without using the local cache.

    Args:
        repo_id: Repository ID in ``namespace/name`` form.
        path_in_repo: File path inside the repository.
        repo_type: One of model, dataset, space, code, mcp or skill.
        revision: Branch, tag or commit ref; server default branch when omitted.
        endpoint: CSGHUB server endpoint; uses ``CSGHUB_DOMAIN`` / default when omitted.
        token: Access token; resolved from ``CSGHUB_TOKEN`` / token file when omitted.

    Returns:
        The file content as raw ``bytes``; text files can be decoded directly.
    """
    if not path_in_repo:
        raise ValueError("path_in_repo must not be empty")
    normalized_type = _normalize_repo_type(repo_type)
    namespace, name = _split_repo_id(repo_id)
    file_path = quote(path_in_repo.lstrip("/"), safe="/")
    logger.debug(
        "read repo file repo_id=%s repo_type=%s path=%s revision=%s",
        repo_id,
        normalized_type,
        path_in_repo,
        revision,
    )
    url = _repo_url(
        endpoint=endpoint,
        repo_type=normalized_type,
        namespace=namespace,
        name=name,
        suffix=f"/raw/{file_path}",
    )
    params: dict[str, str] = {}
    if revision:
        params["ref"] = revision
    response = _get_response(
        url,
        params=params,
        token=token,
        repo_type=normalized_type,
    )
    try:
        payload = response.json()
    except ValueError:
        return response.content
    if isinstance(payload, dict) and "data" in payload:
        data = payload.get("data")
        if data is None:
            return b""
        if isinstance(data, bytes):
            return data
        if isinstance(data, str):
            return data.encode("utf-8")
        return json.dumps(data).encode("utf-8")
    if isinstance(payload, str):
        return payload.encode("utf-8")
    return response.content


def get_last_commit(
    repo_id: str,
    repo_type: str = REPO_TYPE_MODEL,
    revision: str | None = None,
    endpoint: str | None = None,
    token: str | None = None,
) -> CommitInfo:
    """Get the last commit of a repository ref.

    Args:
        repo_id: Repository ID in ``namespace/name`` form.
        repo_type: One of model, dataset, space, code, mcp or skill.
        revision: Branch, tag or commit ref; server default branch when omitted.
        endpoint: CSGHub server endpoint; uses ``CSGHUB_DOMAIN`` / default when omitted.
        token: Access token; resolved from ``CSGHUB_TOKEN`` / token file when omitted.

    Returns:
        A :class:`CommitInfo` with commit id, message, author and time.
    """
    normalized_type = _normalize_repo_type(repo_type)
    namespace, name = _split_repo_id(repo_id)
    logger.debug("get last commit repo_id=%s repo_type=%s revision=%s", repo_id, normalized_type, revision)
    url = _repo_url(
        endpoint=endpoint,
        repo_type=normalized_type,
        namespace=namespace,
        name=name,
        suffix="/last_commit",
    )
    params: dict[str, str] = {}
    if revision:
        params["ref"] = revision
    data = _request_json(
        url,
        params=params,
        token=token,
        repo_type=normalized_type,
    )
    if not isinstance(data, Mapping):
        raise RequestError(f"Unexpected last_commit response from GET {url}: {data!r}")
    return CommitInfo.from_payload(data)


def _normalize_repo_type(repo_type: str | None) -> str:
    if repo_type is None:
        return REPO_TYPE_MODEL
    check_repo_type(repo_type)
    return repo_type


def _split_repo_id(repo_id: str) -> tuple[str, str]:
    if not repo_id or not isinstance(repo_id, str):
        raise ValueError("repo_id must be a non-empty string like 'namespace/name'")
    namespace, name = model_id_to_group_owner_name(repo_id)
    if not namespace or not name:
        raise ValueError("repo_id must be in the form 'namespace/name'")
    return namespace, name


def _repo_url(
    *,
    endpoint: str | None,
    repo_type: str,
    namespace: str,
    name: str,
    suffix: str,
) -> str:
    base = get_endpoint(endpoint=endpoint)
    prefix = get_repo_url_prefix(repo_type=repo_type)
    return (
        f"{base}/api/v1/{prefix}/"
        f"{quote(namespace, safe='')}/{quote(name, safe='')}{suffix}"
    )


def _request_json(
    url: str,
    *,
    params: Mapping[str, str],
    token: str | None,
    repo_type: str,
) -> Any:
    response = _get_response(url, params=params, token=token, repo_type=repo_type)
    if response.status_code == 204 or not response.content:
        return None
    try:
        payload = response.json()
    except ValueError:
        raise RequestError(f"Invalid JSON response from GET {url}: {response.text[:500]}")
    if isinstance(payload, dict) and "data" in payload:
        return payload.get("data")
    if isinstance(payload, dict) and payload.get("msg") and "data" not in payload:
        return None
    return payload


def _get_response(
    url: str,
    *,
    params: Mapping[str, str],
    token: str | None,
    repo_type: str,
) -> requests.Response:
    headers = build_csg_headers(token=token)
    logger.debug("GET %s params=%s", url, params)
    response = requests.get(
        url,
        headers=headers,
        params=params,
        timeout=_TIMEOUT,
    )
    if response.status_code in (401, 403):
        if repo_type == REPO_TYPE_DATASET:
            auth_hint = " Dataset tree and raw endpoints require login; pass a valid token."
        else:
            auth_hint = " The CSGHUB token is missing, invalid, or lacks permission."
        raise AuthenticationError(
            f"Authentication failed (HTTP {response.status_code}) for GET {url}:"
            f"{auth_hint} Server response: {_error_detail(response)}"
        )
    if response.status_code >= 400:
        raise RequestError(
            f"GET {url} failed with HTTP {response.status_code}: {_error_detail(response)}"
        )
    return response


def _error_detail(response: requests.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict):
            msg = body.get("msg") or body.get("message")
            if msg:
                return str(msg)
        return str(body)
    except ValueError:
        return (getattr(response, "text", "") or "").strip()[:500] or "<empty response>"
