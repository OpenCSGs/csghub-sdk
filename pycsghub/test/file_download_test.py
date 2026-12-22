import os
from types import SimpleNamespace

import pytest

from pycsghub.cache import ModelFileSystemCache
from pycsghub.file_download import file_download
from pycsghub.snapshot_download import snapshot_download
from pycsghub.utils import pack_repo_file_info

REPO_ID = "owner/repo"
FILE_NAME = "README.md"


def _seed_cache(cache_dir, tmp_path):
    """Create a cache containing README.md for owner/repo."""
    cache = ModelFileSystemCache(str(cache_dir), "owner", "repo")
    source = tmp_path / "src" / FILE_NAME
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("hello")
    cache.put_file(pack_repo_file_info(FILE_NAME, "main"), str(source))
    return cache


def test_local_files_only_returns_file_path(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    _seed_cache(cache_dir, tmp_path)

    result = file_download(
        repo_id=REPO_ID,
        file_name=FILE_NAME,
        repo_type="model",
        cache_dir=str(cache_dir),
        local_files_only=True,
    )

    expected = os.path.join(str(cache_dir), "owner", "repo", FILE_NAME)
    assert result == expected
    assert os.path.isfile(result)


def test_download_apis_share_cache_for_repo_name_containing_dot(tmp_path):
    cache_dir = tmp_path / "cache"
    local_dir = tmp_path / "local"
    repo_id = "owner/model.v2"

    cache = ModelFileSystemCache(
        str(cache_dir), "owner", "model.v2", local_dir=str(local_dir)
    )
    source = tmp_path / "src" / FILE_NAME
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("hello")
    cache.put_file(pack_repo_file_info(FILE_NAME, "main"), str(source))

    file_path = file_download(
        repo_id=repo_id,
        file_name=FILE_NAME,
        cache_dir=str(cache_dir),
        local_dir=str(local_dir),
        local_files_only=True,
    )
    snapshot_path = snapshot_download(
        repo_id=repo_id,
        cache_dir=str(cache_dir),
        local_dir=str(local_dir),
        local_files_only=True,
    )

    assert file_path == os.path.join(str(local_dir), FILE_NAME)
    assert snapshot_path == str(local_dir)
    assert os.path.isfile(file_path)


def test_local_files_only_raises_when_file_not_cached(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    _seed_cache(cache_dir, tmp_path)

    with pytest.raises(ValueError, match="Cannot find file 'other.md'"):
        file_download(
            repo_id=REPO_ID,
            file_name="other.md",
            repo_type="model",
            cache_dir=str(cache_dir),
            local_files_only=True,
        )


def test_local_files_only_raises_when_cached_file_deleted(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    _seed_cache(cache_dir, tmp_path)

    # Remove the cached file from disk; the index still references it.
    cached_file = cache_dir / "owner" / "repo" / FILE_NAME
    os.remove(cached_file)

    with pytest.raises(ValueError, match="Cannot find file 'README.md'"):
        file_download(
            repo_id=REPO_ID,
            file_name=FILE_NAME,
            repo_type="model",
            cache_dir=str(cache_dir),
            local_files_only=True,
        )


def test_local_files_only_raises_on_empty_cache(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()

    with pytest.raises(ValueError, match="local cache"):
        file_download(
            repo_id=REPO_ID,
            file_name=FILE_NAME,
            repo_type="model",
            cache_dir=str(cache_dir),
            local_files_only=True,
        )


def test_repo_type_defaults_to_model_when_omitted(tmp_path, monkeypatch):
    """file_download() without repo_type must not fail with 'invalid repo type'."""
    from pycsghub import file_download as fd_module

    seen = {}

    class _Stop(Exception):
        pass

    def fake_get_repo_info(**kwargs):
        seen.update(kwargs)
        raise _Stop()

    monkeypatch.setattr(fd_module.utils, "get_repo_info", fake_get_repo_info)

    with pytest.raises(_Stop):
        file_download(
            repo_id=REPO_ID,
            file_name=FILE_NAME,
            cache_dir=str(tmp_path / "cache"),
            endpoint="http://localhost",
        )
    assert seen["repo_type"] == "model"


def test_file_download_revision_none_local_files_only(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    _seed_cache(cache_dir, tmp_path)

    result = file_download(
        repo_id=REPO_ID,
        file_name=FILE_NAME,
        revision=None,
        repo_type="model",
        cache_dir=str(cache_dir),
        local_files_only=True,
    )

    expected = os.path.join(str(cache_dir), "owner", "repo", FILE_NAME)
    assert result == expected
    assert os.path.isfile(result)


def test_file_download_revision_none_defaults_to_main(tmp_path, monkeypatch):
    from pycsghub import file_download as fd_module

    seen_urls = []

    def fake_get_repo_info(**kwargs):
        assert kwargs["revision"] == "main"
        return SimpleNamespace(
            sha="a" * 40,
            siblings=[SimpleNamespace(rfilename=FILE_NAME, size=5)],
        )

    def fake_http_get(*, url, local_dir, file_name, **kwargs):
        seen_urls.append(url)
        dest = os.path.join(local_dir, file_name)
        with open(dest, "w") as f:
            f.write("hello")

    monkeypatch.setattr(fd_module.utils, "get_repo_info", fake_get_repo_info)
    monkeypatch.setattr(fd_module, "http_get", fake_http_get)

    cache_dir = tmp_path / "cache"
    result = file_download(
        repo_id=REPO_ID,
        file_name=FILE_NAME,
        revision=None,
        cache_dir=str(cache_dir),
        endpoint="http://localhost",
    )

    assert os.path.isfile(result)
    assert len(seen_urls) == 1
    assert f"/resolve/{'a' * 40}/" in seen_urls[0]


def test_snapshot_download_revision_none_defaults_to_main(tmp_path, monkeypatch):
    from pycsghub import snapshot_download as sd_module

    seen_urls = []

    def fake_get_repo_info(repo_id, **kwargs):
        assert kwargs["revision"] == "main"
        return SimpleNamespace(
            sha="a" * 40,
            siblings=[SimpleNamespace(rfilename=FILE_NAME, size=5)],
        )

    def fake_http_get(*, url, local_dir, file_name, **kwargs):
        seen_urls.append(url)
        dest = os.path.join(local_dir, file_name)
        with open(dest, "w") as f:
            f.write("hello")

    monkeypatch.setattr(sd_module.utils, "get_repo_info", fake_get_repo_info)
    monkeypatch.setattr(sd_module, "http_get", fake_http_get)

    cache_dir = tmp_path / "cache"
    local_dir = tmp_path / "local"
    result = snapshot_download(
        repo_id=REPO_ID,
        revision=None,
        cache_dir=str(cache_dir),
        local_dir=str(local_dir),
        endpoint="http://localhost",
        max_workers=1,
    )

    assert result == str(local_dir)
    assert os.path.isfile(os.path.join(result, FILE_NAME))
    assert len(seen_urls) == 1
    assert f"/resolve/{'a' * 40}/" in seen_urls[0]


def test_snapshot_download_revision_none_dry_run(tmp_path, monkeypatch):
    from pycsghub import snapshot_download as sd_module

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    cache = ModelFileSystemCache(str(cache_dir), "owner", "repo")
    source = tmp_path / "source"
    source.write_text("hello")
    cache.put_file(pack_repo_file_info(FILE_NAME, "main", commit_sha="a" * 40), str(source))

    def fake_get_repo_info(repo_id, **kwargs):
        assert kwargs["revision"] == "main"
        return SimpleNamespace(
            sha="a" * 40,
            siblings=[SimpleNamespace(rfilename=FILE_NAME, size=5)],
        )

    monkeypatch.setattr(sd_module.utils, "get_repo_info", fake_get_repo_info)

    infos = snapshot_download(
        repo_id=REPO_ID,
        revision=None,
        cache_dir=str(cache_dir),
        local_dir=str(cache_dir / "owner" / "repo"),
        endpoint="http://localhost",
        dry_run=True,
    )

    assert len(infos) == 1
    assert infos[0].filename == FILE_NAME
    assert infos[0].is_cached is True
    assert infos[0].will_download is False


@pytest.mark.parametrize("use_local_dir", [False, True])
def test_reports_path_where_downloaded_file_was_saved(tmp_path, monkeypatch, capsys, use_local_dir):
    def fake_http_get(*, url, local_dir, file_name, **kwargs):
        with open(os.path.join(local_dir, file_name), "w") as f:
            f.write("hello")

    repo_info = SimpleNamespace(sha="abc123", siblings=[SimpleNamespace(rfilename=FILE_NAME)])
    monkeypatch.setattr("pycsghub.utils.get_repo_info", lambda **kwargs: repo_info)
    monkeypatch.setattr("pycsghub.file_download.get_file_download_url", lambda **kwargs: "url")
    monkeypatch.setattr("pycsghub.file_download.http_get", fake_http_get)

    result = file_download(
        repo_id=REPO_ID,
        file_name=FILE_NAME,
        cache_dir=str(tmp_path / "cache"),
        local_dir=str(tmp_path / "local") if use_local_dir else None,
    )

    assert f"Saved file to '{result}'" in capsys.readouterr().out
    assert os.path.isfile(result)
