"""Account self-service helpers: ``whoami`` and personal access token management.

The functions share the same token resolution as the rest of the SDK: pass
``token=`` explicitly or let :func:`pycsghub.utils.get_token_to_send` pick up
``CSGHUB_TOKEN`` / the token file.

Server endpoints (see starhub-server ``api/router/api.go``)::

    GET    /hf/api/whoami-v2
    GET    /api/v1/user/:username/access-tokens
    POST   /api/v1/user/:username/access-tokens
    PUT    /api/v1/user/:username/access-tokens/:id
    PATCH  /api/v1/user/:username/access-tokens/:id/status
    POST   /api/v1/user/:username/access-tokens/:id/refresh
    DELETE /api/v1/user/:username/access-tokens/:id

The server only returns the full secret once, on create and on refresh. Every
other response masks it, so callers must persist the value immediately.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Union
from urllib.parse import quote

import requests

from pycsghub.errors import AuthenticationError, RequestError
from pycsghub.utils import build_csg_headers, get_endpoint

logger = logging.getLogger(__name__)

_TIMEOUT = 30
_UNSET = object()

ExpiryInput = Union[str, datetime, None]


def whoami(token: Optional[str] = None, endpoint: Optional[str] = None) -> Dict[str, Any]:
    """Return the account information for the current token.

    The result is the server payload, e.g. ``{"name": "...", "email": "...",
    "auth": {...}}``. An invalid or expired token raises
    :class:`pycsghub.errors.AuthenticationError` with a clear message.
    """
    data = _request("GET", "/hf/api/whoami-v2", token=token, endpoint=endpoint)
    if not isinstance(data, dict):
        raise RequestError(f"Unexpected whoami response: {data!r}")
    return data


def list_access_tokens(
    username: Optional[str] = None,
    token: Optional[str] = None,
    endpoint: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """List the caller's personal access tokens (secrets are masked)."""
    user = _resolve_username(username=username, token=token, endpoint=endpoint)
    data = _request(
        "GET",
        _tokens_path(user),
        token=token,
        endpoint=endpoint,
    )
    if not isinstance(data, list):
        raise RequestError(f"Unexpected access token list response: {data!r}")
    return data


def create_access_token(
    name: str,
    username: Optional[str] = None,
    token: Optional[str] = None,
    endpoint: Optional[str] = None,
    expired_at: ExpiryInput = None,
) -> Dict[str, str]:
    """Create a personal access token and return ``{"token": secret}``.

    The full secret is disclosed only in this response. Save it immediately;
    the server never shows it again.
    """
    if not name:
        raise ValueError("token name must not be empty")
    user = _resolve_username(username=username, token=token, endpoint=endpoint)
    body = {"name": name, "expired_at": _normalize_expiry(expired_at)}
    data = _request(
        "POST",
        _tokens_path(user),
        token=token,
        endpoint=endpoint,
        json_body=body,
    )
    if not isinstance(data, dict) or not data.get("token"):
        raise RequestError(f"Create token response did not contain a secret: {data!r}")
    return data


def update_access_token(
    token_id: Union[int, str],
    name: Optional[str] = None,
    expired_at: Union[str, datetime, None, object] = _UNSET,
    username: Optional[str] = None,
    token: Optional[str] = None,
    endpoint: Optional[str] = None,
) -> None:
    """Update a token's name and/or expiration without changing its secret.

    Omit ``expired_at`` to leave it unchanged; pass ``None`` to clear it.
    """
    body: Dict[str, Any] = {}
    if name is not None:
        body["name"] = name
    if expired_at is not _UNSET:
        body["expired_at"] = _normalize_expiry(expired_at)
    if not body:
        raise ValueError("at least one of name or expired_at must be provided")
    user = _resolve_username(username=username, token=token, endpoint=endpoint)
    _request(
        "PUT",
        _tokens_path(user, token_id),
        token=token,
        endpoint=endpoint,
        json_body=body,
    )


def set_access_token_status(
    token_id: Union[int, str],
    active: bool,
    username: Optional[str] = None,
    token: Optional[str] = None,
    endpoint: Optional[str] = None,
) -> None:
    """Enable or disable a token without changing its value."""
    user = _resolve_username(username=username, token=token, endpoint=endpoint)
    _request(
        "PATCH",
        _tokens_path(user, token_id, "/status"),
        token=token,
        endpoint=endpoint,
        json_body={"is_active": bool(active)},
    )


def refresh_access_token(
    token_id: Union[int, str],
    username: Optional[str] = None,
    token: Optional[str] = None,
    endpoint: Optional[str] = None,
) -> Dict[str, str]:
    """Rotate a token and return the new secret as ``{"token": secret}``.

    The old secret stops working immediately. Save the new one now.
    """
    user = _resolve_username(username=username, token=token, endpoint=endpoint)
    data = _request(
        "POST",
        _tokens_path(user, token_id, "/refresh"),
        token=token,
        endpoint=endpoint,
    )
    if not isinstance(data, dict) or not data.get("token"):
        raise RequestError(f"Refresh token response did not contain a secret: {data!r}")
    return data


def delete_access_token(
    token_id: Union[int, str],
    username: Optional[str] = None,
    token: Optional[str] = None,
    endpoint: Optional[str] = None,
) -> None:
    """Delete a token permanently."""
    user = _resolve_username(username=username, token=token, endpoint=endpoint)
    _request(
        "DELETE",
        _tokens_path(user, token_id),
        token=token,
        endpoint=endpoint,
    )


def _resolve_username(
    username: Optional[str],
    token: Optional[str],
    endpoint: Optional[str],
) -> str:
    """Use the explicit username or resolve it from ``whoami()``."""
    if username:
        return username
    info = whoami(token=token, endpoint=endpoint)
    name = info.get("name")
    if not name or not isinstance(name, str):
        raise RequestError(f"whoami response did not contain a username: {info!r}")
    return name


def _tokens_path(username: str, token_id: Union[int, str, None] = None, suffix: str = "") -> str:
    base = f"/api/v1/user/{quote(username, safe='')}/access-tokens"
    if token_id is None:
        return f"{base}{suffix}"
    return f"{base}/{quote(str(token_id), safe='')}{suffix}"


def _normalize_expiry(expired_at: ExpiryInput) -> Optional[str]:
    if expired_at is None or isinstance(expired_at, str):
        return expired_at
    if isinstance(expired_at, datetime):
        if expired_at.tzinfo is None:
            expired_at = expired_at.replace(tzinfo=timezone.utc)
        return expired_at.isoformat().replace("+00:00", "Z")
    raise ValueError("expired_at must be an ISO 8601 string, a datetime, or None")


def _request(
    method: str,
    path: str,
    *,
    token: Optional[str] = None,
    endpoint: Optional[str] = None,
    json_body: Optional[Mapping[str, Any]] = None,
) -> Any:
    action_endpoint = get_endpoint(endpoint=endpoint)
    url = f"{action_endpoint}{path}"
    headers = build_csg_headers(
        token=token,
        headers={"Content-Type": "application/json"},
    )
    logger.debug("%s %s", method, url)
    response = requests.request(
        method,
        url,
        headers=headers,
        json=json_body,
        timeout=_TIMEOUT,
    )
    if response.status_code in (401, 403):
        raise AuthenticationError(
            f"Authentication failed (HTTP {response.status_code}) for {method} {url}: "
            "the CSGHUB token is missing, invalid, or expired. "
            f"Server response: {_error_detail(response)}"
        )
    if response.status_code >= 400:
        raise RequestError(
            f"{method} {url} failed with HTTP {response.status_code}: {_error_detail(response)}"
        )
    if response.status_code == 204 or not response.content:
        return None
    try:
        payload = response.json()
    except ValueError:
        raise RequestError(f"Invalid JSON response from {method} {url}: {response.text[:500]}")
    if isinstance(payload, dict) and "data" in payload:
        return payload.get("data")
    return payload


def _error_detail(response: requests.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict) and body.get("msg"):
            return str(body["msg"])
        return str(body)
    except ValueError:
        return (response.text or "").strip()[:500] or "<empty response>"
