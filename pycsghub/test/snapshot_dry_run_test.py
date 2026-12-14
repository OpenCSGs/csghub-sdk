import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from huggingface_hub.file_download import DryRunFileInfo
from typer.testing import CliRunner

from pycsghub.cache import ModelFileSystemCache
from pycsghub.cli import app
from pycsghub.snapshot_download import snapshot_download


class TestDownloadDryRun(unittest.TestCase):
    def run_dry_run(self, disable_xnet, filenames):
        with TemporaryDirectory() as root, patch.dict(
            os.environ, {"CSGHUB_DISABLE_XNET": str(disable_xnet).lower()}
        ):
            result = CliRunner().invoke(
                app,
                ["download", "test/repo", *filenames, "--dry-run", "--token", "test-token",
                 "--cache-dir", root, "--local-dir", os.path.join(root, "out")],
            )
            self.assertFalse(os.path.exists(os.path.join(root, "out")))
        return result

    @patch("pycsghub.snapshot_download.http_get", side_effect=AssertionError("unexpected transfer"))
    @patch("pycsghub.file_download.http_get", side_effect=AssertionError("unexpected transfer"))
    @patch("pycsghub.utils.get_repo_info")
    def test_csg_routes_report_metadata_without_transferring(self, repo_info, file_get, snapshot_get):
        repo_info.return_value = SimpleNamespace(
            sha="abc123",
            siblings=[SimpleNamespace(rfilename="config.json", size=120)],
        )
        for filenames in ([], ["config.json"]):
            with self.subTest(filenames=filenames):
                result = self.run_dry_run(True, filenames)
                self.assertEqual(result.exit_code, 0, result.output)
                self.assertIn("config.json", result.output)
                self.assertIn("120", result.output)
                self.assertTrue(repo_info.call_args.kwargs["files_metadata"])
        file_get.assert_not_called()
        snapshot_get.assert_not_called()

    @patch("huggingface_hub.snapshot_download")
    @patch("huggingface_hub.hf_hub_download")
    @patch("huggingface_hub.HfApi.hf_hub_download")
    def test_xnet_routes_report_metadata_without_transferring(self, hf_api_download, hf_download, snapshot_download):
        def dry_run_result(**kwargs):
            self.assertIs(kwargs.get("dry_run"), True)
            return DryRunFileInfo("abc123", 120, "config.json", "", False, True)

        hf_api_download.side_effect = dry_run_result
        hf_download.side_effect = dry_run_result
        snapshot_download.side_effect = lambda **kwargs: [dry_run_result(**kwargs)]
        for filenames in ([], ["config.json"]):
            with self.subTest(filenames=filenames):
                result = self.run_dry_run(False, filenames)
                self.assertEqual(result.exit_code, 0, result.output)
                self.assertIn("config.json", result.output)
                self.assertIn("120", result.output)


class TestLocalSnapshotDryRun(unittest.TestCase):
    @patch("pycsghub.snapshot_download.http_get")
    @patch("pycsghub.utils.get_repo_info")
    def test_reports_cached_files_without_network(self, repo_info, http_get):
        with TemporaryDirectory() as root:
            local_dir = Path(root) / "out"
            cache = ModelFileSystemCache(root, "test", "repo", local_dir=str(local_dir))
            for filename, revision in [
                ("config.json", "test-revision"),
                ("weights.bin", "test-revision"),
                ("old.json", "other-revision"),
                ("missing.json", "test-revision"),
            ]:
                source = Path(root) / filename
                source.write_bytes(b"{}")
                cache.put_file({"Path": filename, "Revision": revision}, str(source))
            (local_dir / "missing.json").unlink()
            index_path = Path(cache.cache_root_location) / cache.KEY_FILE_NAME
            original_index = index_path.read_bytes()

            options = {
                "repo_id": "test/repo",
                "revision": "test-revision",
                "cache_dir": root,
                "local_dir": local_dir,
                "local_files_only": True,
                "allow_patterns": "*.json",
                "force_download": True,
            }
            self.assertEqual(snapshot_download(**options), str(local_dir))
            files = snapshot_download(**options, dry_run=True)
            self.assertEqual(index_path.read_bytes(), original_index)
            self.assertEqual(
                files,
                [
                    DryRunFileInfo(
                        commit_hash="test-revision",
                        file_size=2,
                        filename="config.json",
                        local_path=str(local_dir / "config.json"),
                        is_cached=True,
                        will_download=False,
                    )
                ],
            )
            repo_info.assert_not_called()
            http_get.assert_not_called()

    @patch("pycsghub.utils.get_repo_info")
    def test_raises_when_local_dir_lacks_cached_files(self, repo_info):
        with TemporaryDirectory() as root:
            downloaded = Path(root) / "downloaded"
            cache = ModelFileSystemCache(root, "test", "repo", local_dir=str(downloaded))
            source = Path(root) / "config.json"
            source.write_bytes(b"{}")
            commit_sha = "a" * 40
            cache.put_file(
                {"Path": "config.json", "Revision": "test-revision", "CommitSHA": commit_sha},
                str(source),
            )
            empty = Path(root) / "empty"
            empty.mkdir()

            for local_dir, revision in [
                (Path(root) / "nonexistent", "test-revision"),
                (empty, "test-revision"),
                (downloaded, "other-revision"),
            ]:
                with self.subTest(local_dir=local_dir.name, revision=revision), self.assertRaises(ValueError):
                    snapshot_download(
                        "test/repo",
                        revision=revision,
                        cache_dir=root,
                        local_dir=local_dir,
                        local_files_only=True,
                    )

            result = snapshot_download(
                "test/repo",
                revision=commit_sha,
                cache_dir=root,
                local_dir=downloaded,
                local_files_only=True,
            )
            self.assertEqual(result, str(downloaded))
            repo_info.assert_not_called()

