import pytest

from pycsghub.api_client.api_client import CsghubApi
from pycsghub.cmd import repo as repo_cmd


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(repo_cmd, "get_token_to_send", lambda token: token)
    return CsghubApi(token="token", endpoint="http://localhost")


@pytest.mark.parametrize("kwargs, expected", [({}, "main"), ({"revision": "dev"}, "dev")])
def test_upload_folder_revision(api, monkeypatch, tmp_path, kwargs, expected):
    seen = {}

    class FakeRepository:
        def __init__(self, **init_kwargs):
            seen.update(init_kwargs)

        def upload(self):
            pass

    monkeypatch.setattr(repo_cmd, "Repository", FakeRepository)

    api.upload_folder(repo_id="owner/repo", folder_path=str(tmp_path), **kwargs)

    assert seen["branch_name"] == expected


@pytest.mark.parametrize("kwargs, expected", [({}, "main"), ({"revision": "dev"}, "dev")])
def test_upload_file_revision(api, monkeypatch, kwargs, expected):
    seen = {}
    monkeypatch.setattr(repo_cmd, "http_upload_file", lambda **call: seen.update(call))

    api.upload_file(path_or_fileobj="a.txt", path_in_repo="", repo_id="owner/repo", **kwargs)

    assert seen["revision"] == expected
