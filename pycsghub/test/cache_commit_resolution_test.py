"""Offline regression tests for download cache identity on moving refs."""

import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from pycsghub.cache import ModelFileSystemCache
from pycsghub.utils import pack_repo_file_info

REPO = "sandbox/model"
FILENAME = "config.json"
MAIN_A = "1" * 40
MAIN_B = "2" * 40
SITE = "https://fixture.invalid"


@pytest.fixture
def fake_hub(monkeypatch):
    file_module = importlib.import_module("pycsghub.file_download")
    snapshot_module = importlib.import_module("pycsghub.snapshot_download")
    state = SimpleNamespace(sha=MAIN_A, advance_on_download=False, requests=[])
    commits = {MAIN_A: b'{"version": "A"}', MAIN_B: b'{"version": "B"}'}

    def no_http(*args, **kwargs):
        pytest.fail("Offline fixture unexpectedly called the transport")

    def get_repo_info(*args, **kwargs):
        assert kwargs["revision"] == "main"
        return SimpleNamespace(
            sha=state.sha,
            siblings=[SimpleNamespace(rfilename=FILENAME, size=len(commits[state.sha]))],
        )

    def http_get(*, url, local_dir, file_name, **kwargs):
        if state.advance_on_download:
            state.sha = MAIN_B
        ref = url.split("/resolve/")[1].split("/", 1)[0]
        state.requests.append(ref)
        (Path(local_dir) / file_name).write_bytes(commits[state.sha if ref == "main" else ref])

    monkeypatch.setattr(requests.Session, "request", no_http)
    monkeypatch.setattr(file_module.utils, "get_repo_info", get_repo_info)
    monkeypatch.setattr(file_module, "http_get", http_get)
    monkeypatch.setattr(snapshot_module, "http_get", http_get)

    def download(kind, root, **kwargs):
        params = {
            "cache_dir": root / "cache",
            "local_dir": root / "target",
            "endpoint": SITE,
            "quiet": True,
            **kwargs,
        }
        if kind == "single":
            result = file_module.file_download(REPO, file_name=FILENAME, **params)
            return result if params.get("dry_run") else Path(result)
        result = snapshot_module.snapshot_download(REPO, max_workers=1, **params)
        return result[0] if params.get("dry_run") else Path(result) / FILENAME

    return state, download


@pytest.mark.parametrize("kind", ["single", "snapshot"])
def test_download_refreshes_after_branch_advances(tmp_path, fake_hub, kind):
    state, download = fake_hub
    path = download(kind, tmp_path)
    assert json.loads(path.read_bytes())["version"] == "A"
    assert len(state.requests) == 1

    assert download(kind, tmp_path) == path
    assert len(state.requests) == 1, "Unchanged commit should use the cache"

    state.sha = MAIN_B
    assert download(kind, tmp_path) == path
    assert json.loads(path.read_bytes())["version"] == "B"
    assert len(state.requests) == 2
    assert download(kind, tmp_path, local_files_only=True) == path
    assert len(state.requests) == 2


@pytest.mark.parametrize("kind", ["single", "snapshot"])
def test_dry_run_marks_file_stale_after_branch_advances(tmp_path, fake_hub, kind):
    state, download = fake_hub
    download(kind, tmp_path)
    state.sha = MAIN_B

    result = download(kind, tmp_path, dry_run=True)

    assert result.commit_hash == MAIN_B
    assert result.will_download
    assert not result.is_cached
    assert len(state.requests) == 1, "Dry run must not fetch file contents"


@pytest.mark.parametrize("kind", ["single", "snapshot"])
def test_download_uses_commit_from_latest_metadata_even_when_branch_moves_mid_call(tmp_path, fake_hub, kind):
    state, download = fake_hub
    state.advance_on_download = True
    path = download(kind, tmp_path)
    assert state.requests == [MAIN_A]
    assert json.loads(path.read_bytes())["version"] == "A"


def test_legacy_ref_only_cache_remains_available_offline_and_revalidates_online(tmp_path, fake_hub):
    state, download = fake_hub
    cache = ModelFileSystemCache(str(tmp_path / "cache"), "sandbox", "model", local_dir=str(tmp_path / "target"))
    old_file = tmp_path / "legacy"
    old_file.write_text('{"version": "legacy"}', encoding="utf-8")
    path = Path(cache.put_file(pack_repo_file_info(FILENAME, "main"), old_file))
    assert json.loads(download("single", tmp_path, local_files_only=True).read_bytes())["version"] == "legacy"
    assert state.requests == []
    assert download("single", tmp_path) == path
    assert json.loads(path.read_bytes())["version"] == "A"
    assert len(state.requests) == 1
