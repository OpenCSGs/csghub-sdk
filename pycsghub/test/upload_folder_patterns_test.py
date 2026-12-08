import pytest

from pycsghub.api_client.api_client import CsghubApi
from pycsghub.cmd import repo as repo_cmd
from pycsghub.repository import Repository


def write(root, *names, content="local"):
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


def read_tree(root):
    return {p.relative_to(root).as_posix(): p.read_text() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize(
    "patterns, uploaded",
    [
        ({"ignore_patterns": ["*.env"]}, {"config.json", "sub/data.json", "sub/notes.txt"}),
        ({"allow_patterns": "*.json"}, {"config.json", "sub/data.json"}),
        ({"allow_patterns": ["sub/"], "ignore_patterns": "*.txt"}, {"sub/data.json", "sub/local.env"}),
    ],
)
def test_upload_folder_applies_patterns(monkeypatch, tmp_path, patterns, uploaded):
    source = tmp_path / "source"
    write(source, "config.json", "secret.env", "sub/data.json", "sub/local.env", "sub/notes.txt")
    copied = {}

    def fake_upload(self):
        self.copy_repo_files()
        copied.update(read_tree(tmp_path / "work" / "repo"))

    monkeypatch.setattr(repo_cmd, "get_token_to_send", lambda token: token)
    monkeypatch.setattr(Repository, "upload", fake_upload)
    monkeypatch.setattr(
        repo_cmd,
        "Repository",
        lambda **kwargs: Repository(**{**kwargs, "work_dir": str(tmp_path / "work")}),
    )

    api = CsghubApi(token="token", endpoint="http://localhost")
    api.upload_folder(repo_id="owner/repo", folder_path=str(source), **patterns)

    assert set(copied) == uploaded


@pytest.mark.parametrize("path_in_repo", ["", "models"])
def test_filtered_upload_keeps_remote_files_outside_the_patterns(tmp_path, path_in_repo):
    source = tmp_path / "source"
    write(source, "config.json", "secret.env")
    remote = tmp_path / "work" / "repo"
    destination = remote / path_in_repo
    write(destination, "config.json", "stale.json", "secret.env", "sub/readme.md", content="remote")

    Repository(
        repo_id="owner/repo",
        upload_path=str(source),
        path_in_repo=path_in_repo,
        work_dir=str(tmp_path / "work"),
        allow_patterns=["*.json"],
    ).copy_repo_files()

    assert read_tree(destination) == {
        "config.json": "local",
        "secret.env": "remote",
        "sub/readme.md": "remote",
    }
