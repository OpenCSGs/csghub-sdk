from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pycsghub.cache import ModelFileSystemCache
from pycsghub.snapshot_download import snapshot_download
from pycsghub.utils import pack_repo_file_info

FILE_NAME = "config.json"
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def cache_file(root: str, revision: str) -> ModelFileSystemCache:
    cache = ModelFileSystemCache(root, "owner", "repo", local_dir=str(Path(root) / "out"))
    source = Path(root) / "source"
    source.write_text("{}")
    cache.put_file(pack_repo_file_info(FILE_NAME, revision), str(source))
    return cache


class TestCacheRevisionMatch(TestCase):
    def test_ref_name_does_not_match_by_prefix(self):
        for cached, requested in [("v1", "v10"), ("v1", "v1.1"), ("v1.1", "v1"), ("main", "main-dev")]:
            with self.subTest(cached=cached, requested=requested), TemporaryDirectory() as root:
                cache = cache_file(root, cached)

                self.assertFalse(cache.exists(pack_repo_file_info(FILE_NAME, requested)))
                self.assertIsNone(cache.get_file_by_path_and_commit_id(FILE_NAME, requested))
                self.assertTrue(cache.exists(pack_repo_file_info(FILE_NAME, cached)))

    def test_abbreviated_commit_hash_matches(self):
        for cached, requested in [(COMMIT, COMMIT[:7]), (COMMIT[:7], COMMIT)]:
            with self.subTest(cached=cached, requested=requested), TemporaryDirectory() as root:
                cache = cache_file(root, cached)

                self.assertTrue(cache.exists(pack_repo_file_info(FILE_NAME, requested)))

    def test_local_dry_run_skips_other_ref_names(self):
        with TemporaryDirectory() as root:
            cache_file(root, "v1")

            infos = snapshot_download(
                "owner/repo", revision="v10", cache_dir=root, local_dir=str(Path(root) / "out"),
                local_files_only=True, dry_run=True,
            )

            self.assertEqual(infos, [])
