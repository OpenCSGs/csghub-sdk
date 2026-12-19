"""Offline regression tests for per-local_dir cache isolation."""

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
SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_V1 = "1" * 40
SHA_V2 = "2" * 40
SITE = "https://fixture.invalid"


@pytest.fixture
def fake_hub(monkeypatch):
    file_module = importlib.import_module("pycsghub.file_download")
    snapshot_module = importlib.import_module("pycsghub.snapshot_download")
    state = SimpleNamespace(
        revs={"main": SHA_A, "v1": SHA_V1, "v2": SHA_V2},
        requests=[],
    )
    commits = {
        SHA_A: b'{"version": "A"}',
        SHA_B: b'{"version": "B"}',
        SHA_V1: b'{"version": "v1"}',
        SHA_V2: b'{"version": "v2"}',
    }

    def no_http(*args, **kwargs):
        pytest.fail("Offline fixture unexpectedly called the transport")

    def get_repo_info(*args, **kwargs):
        rev = kwargs["revision"]
        sha = state.revs[rev]
        return SimpleNamespace(
            sha=sha,
            siblings=[SimpleNamespace(rfilename=FILENAME, size=len(commits[sha]))],
        )

    def http_get(*, url, local_dir, file_name, **kwargs):
        ref = url.split("/resolve/")[1].split("/", 1)[0]
        state.requests.append((ref, str(local_dir)))
        sha = state.revs.get(ref, ref)
        (Path(local_dir) / file_name).write_bytes(commits[sha])

    monkeypatch.setattr(requests.Session, "request", no_http)
    monkeypatch.setattr(file_module.utils, "get_repo_info", get_repo_info)
    monkeypatch.setattr(file_module, "http_get", http_get)
    monkeypatch.setattr(snapshot_module, "http_get", http_get)

    def download(kind, cache_dir, local_dir, **kwargs):
        params = {
            "cache_dir": cache_dir,
            "local_dir": local_dir,
            "endpoint": SITE,
            "quiet": True,
            **kwargs,
        }
        if kind == "single":
            result = file_module.file_download(REPO, file_name=FILENAME, **params)
            return result if params.get("dry_run") else Path(result)
        result = snapshot_module.snapshot_download(REPO, max_workers=1, **params)
        if params.get("dry_run"):
            return result
        return Path(result) / FILENAME

    return state, download


@pytest.mark.parametrize("kind", ["single", "snapshot"])
def test_updating_second_local_dir_does_not_mask_stale_first_local_dir(tmp_path, fake_hub, kind):
    state, download = fake_hub
    cache_dir = tmp_path / "cache"
    dir_a = tmp_path / "dir_a"
    dir_b = tmp_path / "dir_b"

    path_a = download(kind, cache_dir, dir_a)
    assert json.loads(path_a.read_bytes())["version"] == "A"
    assert len(state.requests) == 1

    state.revs["main"] = SHA_B
    path_b = download(kind, cache_dir, dir_b)
    assert json.loads(path_b.read_bytes())["version"] == "B"
    assert len(state.requests) == 2

    dry = download(kind, cache_dir, dir_a, dry_run=True)
    dry_info = dry[0] if kind == "snapshot" else dry
    assert not dry_info.is_cached
    assert dry_info.will_download

    path_a_updated = download(kind, cache_dir, dir_a)
    assert path_a_updated == path_a
    assert json.loads(path_a_updated.read_bytes())["version"] == "B"
    assert len(state.requests) == 3


def test_different_revisions_in_separate_local_dirs_are_isolated(tmp_path, fake_hub):
    state, download = fake_hub
    cache_dir = tmp_path / "cache"
    dir_a = tmp_path / "dir_a"
    dir_b = tmp_path / "dir_b"

    path_a = download("snapshot", cache_dir, dir_a, revision="v1")
    path_b = download("snapshot", cache_dir, dir_b, revision="v2")
    assert json.loads(path_a.read_bytes())["version"] == "v1"
    assert json.loads(path_b.read_bytes())["version"] == "v2"
    assert len(state.requests) == 2

    # Offline on dir_a: v1 is cached, v2 is not
    assert download("snapshot", cache_dir, dir_a, revision="v1", local_files_only=True) == path_a
    with pytest.raises(ValueError):
        download("snapshot", cache_dir, dir_a, revision="v2", local_files_only=True)

    dry_v1 = download("snapshot", cache_dir, dir_a, revision="v1", local_files_only=True, dry_run=True)
    assert len(dry_v1) == 1 and dry_v1[0].filename == FILENAME
    dry_v2 = download("snapshot", cache_dir, dir_a, revision="v2", local_files_only=True, dry_run=True)
    assert dry_v2 == []

    # Downloading v2 to dir_a actually updates dir_a
    path_a_v2 = download("snapshot", cache_dir, dir_a, revision="v2")
    assert json.loads(path_a_v2.read_bytes())["version"] == "v2"
    assert len(state.requests) == 3


def test_legacy_msc_without_local_dir_remains_compatible_and_revalidates(tmp_path, fake_hub):
    state, download = fake_hub
    cache_dir = tmp_path / "cache"
    dir_a = tmp_path / "dir_a"
    dir_empty = tmp_path / "dir_empty"
    dir_a.mkdir()
    (dir_a / FILENAME).write_text('{"version": "legacy"}', encoding="utf-8")

    # Write a legacy .msc entry without LocalDir
    cache_a = ModelFileSystemCache(str(cache_dir), "sandbox", "model", local_dir=str(dir_a))
    cache_a.cached_files = [{"Path": FILENAME, "Revision": "main"}]
    cache_a.save_cached_files()

    # Querying another empty local_dir must not delete the legacy entry
    cache_empty = ModelFileSystemCache(str(cache_dir), "sandbox", "model", local_dir=str(dir_empty))
    assert not cache_empty.exists(pack_repo_file_info(FILENAME, "main"))

    # Legacy entry is still available offline in dir_a for both snapshot_download and file_download
    assert json.loads(download("snapshot", cache_dir, dir_a, local_files_only=True).read_bytes())["version"] == "legacy"
    assert json.loads(download("single", cache_dir, dir_a, local_files_only=True).read_bytes())["version"] == "legacy"
    assert state.requests == []

    # Online download revalidates and writes LocalDir
    path_a = download("single", cache_dir, dir_a)
    assert json.loads(path_a.read_bytes())["version"] == "A"
    assert len(state.requests) == 1
    reloaded = ModelFileSystemCache(str(cache_dir), "sandbox", "model", local_dir=str(dir_a))
    assert any("LocalDir" in entry for entry in reloaded.cached_files)


def test_local_dir_none_matches_explicit_cache_root(tmp_path, fake_hub):
    state, download = fake_hub
    cache_dir = tmp_path / "cache"
    default_root = cache_dir / "sandbox" / "model"

    path = download("single", cache_dir, None)
    assert path == default_root / FILENAME
    assert len(state.requests) == 1

    # Passing explicit local_dir equal to cache_dir/owner/repo reuses the same cache entry
    path2 = download("single", cache_dir, default_root)
    assert path2 == default_root / FILENAME
    assert len(state.requests) == 1
