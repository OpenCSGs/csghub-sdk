"""CLI helpers for account self-service (``whoami`` and personal access tokens).

Usage:
    csghub-cli whoami
    csghub-cli tokens list
    csghub-cli tokens create my-ci-token --expires-at 2027-01-01T00:00:00Z
    csghub-cli tokens refresh 12
    csghub-cli tokens revoke 12
"""

from __future__ import annotations

import json
import sys
from typing import Optional

import typer

from pycsghub import account
from pycsghub.errors import AuthenticationError, RequestError

_ACCOUNT_ERRORS = (AuthenticationError, RequestError)


def _fail(exc: Exception) -> None:
    print(f"Error: {exc}", file=sys.stderr)
    raise typer.Exit(code=1)


def whoami(token: Optional[str], endpoint: Optional[str]) -> None:
    """Print the account that the current token belongs to."""
    try:
        info = account.whoami(token=token, endpoint=endpoint)
    except _ACCOUNT_ERRORS as exc:
        _fail(exc)
    print(json.dumps(info, indent=2, ensure_ascii=False))


def list_tokens(
    token: Optional[str],
    endpoint: Optional[str],
    username: Optional[str] = None,
) -> None:
    """Print the caller's personal access tokens as JSON."""
    try:
        tokens = account.list_access_tokens(
            username=username,
            token=token,
            endpoint=endpoint,
        )
    except _ACCOUNT_ERRORS as exc:
        _fail(exc)
    print(json.dumps(tokens, indent=2, ensure_ascii=False))


def create(
    name: str,
    token: Optional[str],
    endpoint: Optional[str],
    username: Optional[str] = None,
    expires_at: Optional[str] = None,
) -> None:
    """Create a token and print its one-time secret."""
    try:
        secret = account.create_access_token(
            name,
            username=username,
            token=token,
            endpoint=endpoint,
            expired_at=expires_at,
        )
    except (ValueError, *_ACCOUNT_ERRORS) as exc:
        _fail(exc)
    print(json.dumps(secret, indent=2, ensure_ascii=False))
    print(
        "Save this token now: the server only returns the full secret once.",
        file=sys.stderr,
    )


def update(
    token_id: str,
    token: Optional[str],
    endpoint: Optional[str],
    username: Optional[str] = None,
    name: Optional[str] = None,
    expires_at: Optional[str] = None,
    clear_expiration: bool = False,
) -> None:
    """Update a token's name or expiration."""
    if expires_at is not None and clear_expiration:
        print("Error: --expires-at and --clear-expiration cannot be used together.", file=sys.stderr)
        raise typer.Exit(code=1)
    update_kwargs = {"name": name}
    if clear_expiration:
        update_kwargs["expired_at"] = None
    elif expires_at is not None:
        update_kwargs["expired_at"] = expires_at
    try:
        account.update_access_token(
            token_id,
            username=username,
            token=token,
            endpoint=endpoint,
            **update_kwargs,
        )
    except (ValueError, *_ACCOUNT_ERRORS) as exc:
        _fail(exc)
    print(f"Token {token_id} updated.")


def set_status(
    token_id: str,
    active: bool,
    token: Optional[str],
    endpoint: Optional[str],
    username: Optional[str] = None,
) -> None:
    """Enable or disable a token."""
    try:
        account.set_access_token_status(
            token_id,
            active,
            username=username,
            token=token,
            endpoint=endpoint,
        )
    except _ACCOUNT_ERRORS as exc:
        _fail(exc)
    print(f"Token {token_id} {'enabled' if active else 'disabled'}.")


def refresh(
    token_id: str,
    token: Optional[str],
    endpoint: Optional[str],
    username: Optional[str] = None,
) -> None:
    """Rotate a token and print its new one-time secret."""
    try:
        secret = account.refresh_access_token(
            token_id,
            username=username,
            token=token,
            endpoint=endpoint,
        )
    except _ACCOUNT_ERRORS as exc:
        _fail(exc)
    print(json.dumps(secret, indent=2, ensure_ascii=False))
    print(
        "Save this token now: the old secret is no longer valid.",
        file=sys.stderr,
    )


def delete(
    token_id: str,
    token: Optional[str],
    endpoint: Optional[str],
    username: Optional[str] = None,
) -> None:
    """Delete a token permanently."""
    try:
        account.delete_access_token(
            token_id,
            username=username,
            token=token,
            endpoint=endpoint,
        )
    except _ACCOUNT_ERRORS as exc:
        _fail(exc)
    print(f"Token {token_id} deleted.")
