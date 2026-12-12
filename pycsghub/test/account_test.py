"""Unit tests for pycsghub.account and the account CLI (all HTTP is mocked)."""

import json
from datetime import datetime, timezone

import pytest

from pycsghub import account
from pycsghub.errors import AuthenticationError, RequestError

ENDPOINT = "https://hub.example"


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=None):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text is not None else (
            json.dumps(payload) if payload is not None else ""
        )

    @property
    def content(self):
        return self.text.encode()

    def json(self):
        if self._payload is None:
            raise ValueError("response has no JSON body")
        return self._payload


class FakeTransport:
    def __init__(self):
        self.calls = []
        self.responses = []

    def queue(self, *responses):
        self.responses.extend(responses)

    def request(self, method, url, headers=None, json=None, timeout=None):
        self.calls.append(
            {"method": method, "url": url, "headers": headers or {}, "json": json}
        )
        if not self.responses:
            raise AssertionError(f"unexpected request: {method} {url}")
        return self.responses.pop(0)


def ok(data):
    return FakeResponse(200, {"msg": "OK", "data": data})


@pytest.fixture
def transport(monkeypatch):
    fake = FakeTransport()
    monkeypatch.setattr(account.requests, "request", fake.request)
    return fake


def test_whoami_sends_bearer_token_and_returns_payload(transport):
    transport.queue(
        FakeResponse(
            200,
            {"name": "alice", "email": "alice@example.com", "auth": {"type": "Bearer"}},
        )
    )

    info = account.whoami(token="tok-123", endpoint=ENDPOINT + "/")

    assert info["name"] == "alice"
    call = transport.calls[0]
    assert call["method"] == "GET"
    assert call["url"] == f"{ENDPOINT}/hf/api/whoami-v2"
    assert call["headers"]["authorization"] == "Bearer tok-123"


def test_whoami_invalid_token_raises_clear_error_without_leaking_token(transport):
    transport.queue(FakeResponse(401, {"msg": "Unauthorized"}))

    with pytest.raises(AuthenticationError) as exc:
        account.whoami(token="super-secret-token", endpoint=ENDPOINT)

    message = str(exc.value)
    assert "401" in message
    assert "invalid" in message
    assert "expired" in message
    assert "Unauthorized" in message
    assert "super-secret-token" not in message


def test_whoami_forbidden_is_authentication_error(transport):
    transport.queue(FakeResponse(403, {"msg": "Forbidden"}))

    with pytest.raises(AuthenticationError):
        account.whoami(token="t", endpoint=ENDPOINT)


def test_server_error_raises_request_error_with_status_and_detail(transport):
    transport.queue(FakeResponse(500, {"msg": "boom"}))

    with pytest.raises(RequestError) as exc:
        account.whoami(token="t", endpoint=ENDPOINT)

    assert "500" in str(exc.value)
    assert "boom" in str(exc.value)


def test_list_access_tokens_resolves_username_via_whoami(transport):
    transport.queue(
        FakeResponse(200, {"name": "alice"}),
        ok([{"id": 1, "name": "ci", "token": "csg_****", "is_active": True}]),
    )

    tokens = account.list_access_tokens(token="t", endpoint=ENDPOINT)

    assert tokens[0]["id"] == 1
    assert [call["method"] for call in transport.calls] == ["GET", "GET"]
    assert transport.calls[1]["url"] == f"{ENDPOINT}/api/v1/user/alice/access-tokens"


def test_list_access_tokens_explicit_username_skips_whoami(transport):
    transport.queue(ok([]))

    assert account.list_access_tokens(username="bob", token="t", endpoint=ENDPOINT) == []
    assert len(transport.calls) == 1


def test_create_access_token_sends_name_and_iso_expiry(transport):
    transport.queue(ok({"token": "csg_new"}))

    secret = account.create_access_token(
        "ci-upload",
        username="alice",
        token="t",
        endpoint=ENDPOINT,
        expired_at=datetime(2027, 1, 1, tzinfo=timezone.utc),
    )

    assert secret == {"token": "csg_new"}
    call = transport.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == f"{ENDPOINT}/api/v1/user/alice/access-tokens"
    assert call["json"] == {"name": "ci-upload", "expired_at": "2027-01-01T00:00:00Z"}


def test_create_access_token_without_expiry_sends_null(transport):
    transport.queue(ok({"token": "csg_new"}))

    account.create_access_token("ci", username="alice", token="t", endpoint=ENDPOINT)

    assert transport.calls[0]["json"] == {"name": "ci", "expired_at": None}


def test_create_access_token_requires_secret_in_response(transport):
    transport.queue(ok({}))

    with pytest.raises(RequestError):
        account.create_access_token("ci", username="alice", token="t", endpoint=ENDPOINT)


def test_update_access_token_sends_only_provided_fields(transport):
    transport.queue(ok(None))

    account.update_access_token(
        7, name="renamed", username="alice", token="t", endpoint=ENDPOINT
    )

    call = transport.calls[0]
    assert call["method"] == "PUT"
    assert call["url"] == f"{ENDPOINT}/api/v1/user/alice/access-tokens/7"
    assert call["json"] == {"name": "renamed"}


def test_update_access_token_can_clear_expiration(transport):
    transport.queue(ok(None))

    account.update_access_token(
        "7", expired_at=None, username="alice", token="t", endpoint=ENDPOINT
    )

    assert transport.calls[0]["json"] == {"expired_at": None}


def test_update_access_token_requires_a_field(transport):
    with pytest.raises(ValueError):
        account.update_access_token(7, username="alice", token="t", endpoint=ENDPOINT)
    assert transport.calls == []


def test_set_access_token_status_sends_is_active(transport):
    transport.queue(ok(None))

    account.set_access_token_status(
        7, False, username="alice", token="t", endpoint=ENDPOINT
    )

    call = transport.calls[0]
    assert call["method"] == "PATCH"
    assert call["url"] == f"{ENDPOINT}/api/v1/user/alice/access-tokens/7/status"
    assert call["json"] == {"is_active": False}


def test_refresh_access_token_returns_new_secret(transport):
    transport.queue(ok({"token": "csg_rotated"}))

    secret = account.refresh_access_token(
        7, username="alice", token="t", endpoint=ENDPOINT
    )

    assert secret == {"token": "csg_rotated"}
    call = transport.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == f"{ENDPOINT}/api/v1/user/alice/access-tokens/7/refresh"


def test_delete_access_token_sends_delete(transport):
    transport.queue(ok(None))

    account.delete_access_token(7, username="alice", token="t", endpoint=ENDPOINT)

    call = transport.calls[0]
    assert call["method"] == "DELETE"
    assert call["url"] == f"{ENDPOINT}/api/v1/user/alice/access-tokens/7"


def test_username_is_url_quoted(transport):
    transport.queue(ok([]))

    account.list_access_tokens(username="a/b", token="t", endpoint=ENDPOINT)

    assert transport.calls[0]["url"] == f"{ENDPOINT}/api/v1/user/a%2Fb/access-tokens"


class TestAccountCli:
    def test_whoami_help(self):
        from typer.testing import CliRunner

        from pycsghub.cli import app

        result = CliRunner().invoke(app, ["whoami", "--help"])

        assert result.exit_code == 0
        assert "--token" in result.stdout

    def test_tokens_help_lists_subcommands(self):
        from typer.testing import CliRunner

        from pycsghub.cli import app

        result = CliRunner().invoke(app, ["tokens", "--help"])

        assert result.exit_code == 0
        for command in ("list", "create", "update", "enable", "disable", "refresh", "delete", "revoke"):
            assert command in result.stdout

    def test_tokens_create_help(self):
        from typer.testing import CliRunner

        from pycsghub.cli import app

        result = CliRunner().invoke(app, ["tokens", "create", "--help"])

        assert result.exit_code == 0
        assert "--expires-at" in result.stdout

    def test_tokens_create_wires_arguments(self, monkeypatch):
        from typer.testing import CliRunner

        from pycsghub.cli import app

        captured = {}
        monkeypatch.setattr(
            "pycsghub.cli.account_cmd.create",
            lambda *args, **kwargs: captured.update(args=args, kwargs=kwargs),
        )

        result = CliRunner().invoke(
            app,
            ["tokens", "create", "ci-upload", "--expires-at", "2027-01-01T00:00:00Z"],
        )

        assert result.exit_code == 0
        assert captured["args"] == ("ci-upload",)
        assert captured["kwargs"]["expires_at"] == "2027-01-01T00:00:00Z"
        assert captured["kwargs"]["endpoint"] == "https://hub.opencsg.com"

    def test_whoami_reports_auth_failure_with_exit_code(self, monkeypatch):
        from typer.testing import CliRunner

        from pycsghub.cli import app

        def boom(**kwargs):
            raise AuthenticationError("Authentication failed (HTTP 401)")

        monkeypatch.setattr("pycsghub.account.whoami", boom)

        result = CliRunner().invoke(app, ["whoami"])

        assert result.exit_code == 1
        assert "Authentication failed" in result.output
