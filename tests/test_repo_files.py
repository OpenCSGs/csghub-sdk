import json
from unittest import mock

import pytest

from pycsghub import (
    CommitInfo,
    FileInfo,
    get_last_commit,
    list_repo_files,
    read_repo_file,
)
from pycsghub.errors import AuthenticationError, RequestError
from pycsghub.repository import Repository


class FakeResponse:
    def __init__(self, status=200, payload=None, content=None):
        self.status_code = status
        if payload is not None:
            self._payload = payload
            self.content = json.dumps(payload).encode("utf-8")
            self.text = self.content.decode("utf-8")
            self._has_payload = True
        else:
            self._payload = None
            self.content = b"" if content is None else content
            self.text = self.content.decode("utf-8", errors="replace")
            self._has_payload = False

    def json(self):
        if self._has_payload:
            return self._payload
        return json.loads(self.content)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CSGHUB_TOKEN", raising=False)
    monkeypatch.delenv("CSGHUB_DOMAIN", raising=False)
    monkeypatch.setattr("pycsghub.utils._get_token_from_file", lambda: None)


@pytest.mark.parametrize(
    "repo_type",
    ["model", "dataset", "space", "code", "mcp", "skill"],
)
def test_list_repo_files_url_for_all_repo_types(repo_type):
    response = FakeResponse(
        200,
        {"msg": "OK", "data": [{"path": "config.json", "size": 12, "type": "file"}]},
    )
    with mock.patch("pycsghub.repo_files.requests.get", return_value=response) as get:
        files = list_repo_files(
            "ns/name",
            repo_type=repo_type,
            endpoint="https://hub.example.com",
        )

    prefix = {
        "model": "models",
        "dataset": "datasets",
        "space": "spaces",
        "code": "codes",
        "mcp": "mcps",
        "skill": "skills",
    }[repo_type]
    get.assert_called_once()
    args, kwargs = get.call_args
    assert args[0] == f"https://hub.example.com/api/v1/{prefix}/ns/name/tree"
    assert kwargs["params"] == {}
    assert kwargs["timeout"] == 30
    assert files == [FileInfo(path="config.json", size=12, type="file")]


def test_list_repo_files_query_params_and_url_escaping():
    response = FakeResponse(200, {"msg": "OK", "data": []})
    with mock.patch("pycsghub.repo_files.requests.get", return_value=response) as get:
        files = list_repo_files(
            "my org/model#1",
            revision="release/1.0",
            path="configs/my dir",
            endpoint="https://hub.example.com/",
        )

    assert files == []
    args, kwargs = get.call_args
    assert args[0] == "https://hub.example.com/api/v1/models/my%20org/model%231/tree"
    assert kwargs["params"] == {"path": "configs/my dir", "ref": "release/1.0"}
    assert kwargs["timeout"] == 30


def test_list_repo_files_payload_parsing_and_envelope_unwrap():
    payload = {
        "msg": "OK",
        "data": [
            {"path": "config.json", "size": 123, "type": "file"},
            {"name": "subdir", "size": None, "type": "dir"},
            {"path": "data.bin", "size": "456"},
        ],
    }
    with mock.patch(
        "pycsghub.repo_files.requests.get",
        return_value=FakeResponse(200, payload),
    ):
        files = list_repo_files("ns/name", endpoint="https://hub.example.com")

    assert files == [
        FileInfo(path="config.json", size=123, type="file"),
        FileInfo(path="subdir", size=0, type="dir"),
        FileInfo(path="data.bin", size=456, type=""),
    ]


def test_list_repo_files_filters_non_mapping_entries():
    payload = {
        "msg": "OK",
        "data": [
            {"path": "a.txt", "size": 1, "type": "file"},
            "unexpected",
            None,
        ],
    }
    with mock.patch(
        "pycsghub.repo_files.requests.get",
        return_value=FakeResponse(200, payload),
    ):
        files = list_repo_files("ns/name", endpoint="https://hub.example.com")
    assert files == [FileInfo(path="a.txt", size=1, type="file")]


def test_list_repo_files_accepts_direct_list_payload():
    payload = [{"path": "a.txt", "size": 1, "type": "file"}]
    with mock.patch(
        "pycsghub.repo_files.requests.get",
        return_value=FakeResponse(200, payload),
    ):
        files = list_repo_files("ns/name", endpoint="https://hub.example.com")
    assert files == [FileInfo(path="a.txt", size=1, type="file")]


def test_list_repo_files_raises_when_response_missing_data_field():
    response = FakeResponse(200, {"msg": "OK"})
    with mock.patch("pycsghub.repo_files.requests.get", return_value=response), pytest.raises(
        RequestError
    ) as error:
        list_repo_files("ns/name", endpoint="https://hub.example.com")
    assert "missing 'data' field" in str(error.value)


def test_dataset_token_header_is_sent():
    response = FakeResponse(200, {"msg": "OK", "data": []})
    with mock.patch("pycsghub.repo_files.requests.get", return_value=response) as get:
        list_repo_files(
            "ns/ds",
            repo_type="dataset",
            token="dataset-token",
            endpoint="https://hub.example.com",
        )

    args, kwargs = get.call_args
    assert args[0] == "https://hub.example.com/api/v1/datasets/ns/ds/tree"
    assert kwargs["headers"]["authorization"] == "Bearer dataset-token"


def test_read_repo_file_returns_bytes_and_escapes_path():
    response = FakeResponse(200, content="hello\n世界".encode())
    with mock.patch("pycsghub.repo_files.requests.get", return_value=response) as get:
        content = read_repo_file(
            "ns/name",
            "dir/my file#1?.json",
            revision="v1",
            token="tok",
            endpoint="https://hub.example.com",
        )

    assert content == "hello\n世界".encode()
    assert content.decode("utf-8") == "hello\n世界"
    args, kwargs = get.call_args
    assert args[0] == (
        "https://hub.example.com/api/v1/models/ns/name/resolve/"
        "dir/my%20file%231%3F.json"
    )
    assert kwargs["params"] == {"ref": "v1"}
    assert kwargs["headers"]["authorization"] == "Bearer tok"
    assert kwargs["timeout"] == 30


def test_read_repo_file_returns_binary_content_unchanged():
    raw_bytes = b"\x00\x01hello\xff"
    with mock.patch(
        "pycsghub.repo_files.requests.get",
        return_value=FakeResponse(200, content=raw_bytes),
    ) as get:
        content = read_repo_file("ns/name", "file.bin", endpoint="https://hub.example.com")
    assert content == raw_bytes
    args, _ = get.call_args
    assert args[0] == "https://hub.example.com/api/v1/models/ns/name/resolve/file.bin"


def test_read_repo_file_does_not_unwrap_json_file_content():
    raw_bytes = b'{"data": {"a": 1}}'
    with mock.patch(
        "pycsghub.repo_files.requests.get",
        return_value=FakeResponse(200, content=raw_bytes),
    ):
        content = read_repo_file("ns/name", "data.json", endpoint="https://hub.example.com")
    assert content == raw_bytes


def test_read_repo_file_empty_file_returns_empty_bytes():
    with mock.patch(
        "pycsghub.repo_files.requests.get",
        return_value=FakeResponse(200, content=b""),
    ):
        content = read_repo_file("ns/name", "empty.txt", endpoint="https://hub.example.com")
    assert content == b""


def test_read_repo_file_dataset_sends_token_header():
    response = FakeResponse(200, content=b"dataset text")
    with mock.patch("pycsghub.repo_files.requests.get", return_value=response) as get:
        content = read_repo_file(
            "ns/ds",
            "README.md",
            repo_type="dataset",
            token="dataset-token",
            endpoint="https://hub.example.com",
        )

    assert content == b"dataset text"
    args, kwargs = get.call_args
    assert args[0] == "https://hub.example.com/api/v1/datasets/ns/ds/resolve/README.md"
    assert kwargs["headers"]["authorization"] == "Bearer dataset-token"


def test_get_last_commit_parsing_and_params():
    payload = {
        "msg": "OK",
        "data": {
            "id": "abc123",
            "message": "initial commit",
            "author_name": "Alice",
            "author_email": "alice@example.com",
            "authored_date": "2026-01-02T03:04:05Z",
            "committer_name": "Bob",
            "committer_date": "2026-01-03T03:04:05Z",
            "created_at": "2026-01-03T03:04:05Z",
        },
    }
    with mock.patch(
        "pycsghub.repo_files.requests.get",
        return_value=FakeResponse(200, payload),
    ) as get:
        commit = get_last_commit(
            "ns/name",
            revision="main",
            token="tok",
            endpoint="https://hub.example.com",
        )

    assert commit == CommitInfo(
        id="abc123",
        message="initial commit",
        author="Alice",
        time="2026-01-02T03:04:05Z",
    )
    args, kwargs = get.call_args
    assert args[0] == "https://hub.example.com/api/v1/models/ns/name/last_commit"
    assert kwargs["params"] == {"ref": "main"}
    assert kwargs["headers"]["authorization"] == "Bearer tok"


def test_get_last_commit_falls_back_to_committer_fields():
    payload = {
        "msg": "OK",
        "data": {
            "sha": "sha1",
            "message": "msg",
            "committer_name": "Bob",
            "committer_date": "2026-02-03T04:05:06Z",
        },
    }
    with mock.patch(
        "pycsghub.repo_files.requests.get",
        return_value=FakeResponse(200, payload),
    ):
        commit = get_last_commit("ns/name", endpoint="https://hub.example.com")
    assert commit == CommitInfo(
        id="sha1",
        message="msg",
        author="Bob",
        time="2026-02-03T04:05:06Z",
    )


def test_get_last_commit_raises_when_commit_is_empty():
    payload = {
        "msg": "OK",
        "data": {
            "id": "",
            "message": "",
            "author_name": "",
            "authored_date": "",
        },
    }
    with mock.patch(
        "pycsghub.repo_files.requests.get",
        return_value=FakeResponse(200, payload),
    ), pytest.raises(RequestError) as error:
        get_last_commit("ns/name", revision="nope", endpoint="https://hub.example.com")
    assert "No commit found for revision 'nope'" in str(error.value)


@pytest.mark.parametrize("status_code", [401, 403, 404, 500])
def test_error_mapping_for_all_apis(status_code):
    expected = AuthenticationError if status_code in (401, 403) else RequestError
    response = FakeResponse(status_code, {"msg": "server says no"})

    calls = [
        lambda: list_repo_files("ns/name", endpoint="https://hub.example.com"),
        lambda: read_repo_file("ns/name", "f.txt", endpoint="https://hub.example.com"),
        lambda: get_last_commit("ns/name", endpoint="https://hub.example.com"),
    ]
    with mock.patch("pycsghub.repo_files.requests.get", return_value=response):
        for call in calls:
            with pytest.raises(expected) as error:
                call()
            message = str(error.value)
            assert f"HTTP {status_code}" in message
            assert "server says no" in message


def test_dataset_authentication_error_mentions_login_hint():
    response = FakeResponse(401, {"msg": "unauthorized"})
    with mock.patch("pycsghub.repo_files.requests.get", return_value=response), pytest.raises(
        AuthenticationError
    ) as error:
        list_repo_files(
            "ns/ds",
            repo_type="dataset",
            endpoint="https://hub.example.com",
        )
    assert "Dataset tree and file endpoints require login" in str(error.value)


def test_invalid_repo_type_and_missing_path_raise_value_error():
    with pytest.raises(ValueError):
        list_repo_files("ns/name", repo_type="prompt")
    with pytest.raises(ValueError):
        read_repo_file("ns/name", "")


def test_repository_methods_delegate_to_repo_files():
    repo = Repository(
        repo_id="ns/name",
        repo_type="dataset",
        branch_name="v2",
        token="tok",
        endpoint="https://hub.example.com",
    )
    assert repo.upload_path == ""

    expected_files = [FileInfo(path="config.json", size=3, type="file")]
    expected_commit = CommitInfo(id="c1", message="m", author="a", time="t")
    with mock.patch(
        "pycsghub.repository.list_repo_files", return_value=expected_files
    ) as list_mock, mock.patch(
        "pycsghub.repository.read_repo_file", return_value=b"abc"
    ) as read_mock, mock.patch(
        "pycsghub.repository.get_last_commit", return_value=expected_commit
    ) as commit_mock:
        assert repo.list_repo_files(path="dir") == expected_files
        assert repo.list_repo_files(revision="v3", path="dir") == expected_files
        assert repo.read_repo_file("dir/config.json") == b"abc"
        assert repo.read_repo_file("dir/config.json", revision="v4") == b"abc"
        assert repo.get_last_commit() == expected_commit
        assert repo.get_last_commit(revision="v5") == expected_commit

    list_mock.assert_has_calls(
        [
            mock.call(
                "ns/name",
                repo_type="dataset",
                revision="v2",
                path="dir",
                endpoint="https://hub.example.com",
                token="tok",
            ),
            mock.call(
                "ns/name",
                repo_type="dataset",
                revision="v3",
                path="dir",
                endpoint="https://hub.example.com",
                token="tok",
            ),
        ]
    )
    read_mock.assert_has_calls(
        [
            mock.call(
                "ns/name",
                "dir/config.json",
                repo_type="dataset",
                revision="v2",
                endpoint="https://hub.example.com",
                token="tok",
            ),
            mock.call(
                "ns/name",
                "dir/config.json",
                repo_type="dataset",
                revision="v4",
                endpoint="https://hub.example.com",
                token="tok",
            ),
        ]
    )
    commit_mock.assert_has_calls(
        [
            mock.call(
                "ns/name",
                repo_type="dataset",
                revision="v2",
                endpoint="https://hub.example.com",
                token="tok",
            ),
            mock.call(
                "ns/name",
                repo_type="dataset",
                revision="v5",
                endpoint="https://hub.example.com",
                token="tok",
            ),
        ]
    )


def test_repository_accepts_default_upload_path():
    repo = Repository(repo_id="ns/name")
    assert repo.upload_path == ""
    assert repo.branch_name == "main"
