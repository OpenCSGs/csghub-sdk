import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pycsghub.repository import Repository


def _run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        encoding="utf-8",
    )


def _init_repo(repo_dir: Path) -> None:
    _run_git(repo_dir, "init", "-b", "main")
    _run_git(repo_dir, "config", "user.name", "Test User")
    _run_git(repo_dir, "config", "user.email", "test@example.com")
    _run_git(repo_dir, "config", "commit.gpgsign", "false")


def _make_repository(upload_path: Path, work_dir: Path) -> Repository:
    return Repository(
        repo_id="owner/demo",
        upload_path=str(upload_path),
        branch_name="main",
        work_dir=str(work_dir),
        auto_create=False,
    )


class RepositoryCommitTest(unittest.TestCase):
    def test_git_commit_skips_when_nothing_to_commit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_dir = tmp_path / "repo"
            repo_dir.mkdir()
            _init_repo(repo_dir)
            (repo_dir / "README.md").write_text("hello\n", encoding="utf-8")
            _run_git(repo_dir, "add", ".")
            _run_git(repo_dir, "commit", "-m", "initial")

            repo = _make_repository(upload_path=tmp_path, work_dir=tmp_path / "work")
            result = repo.git_commit(work_dir=str(repo_dir), commit_message="no-op")

            self.assertIsNone(result)
            self.assertEqual(_run_git(repo_dir, "rev-list", "--count", "HEAD").stdout.strip(), "1")

    def test_git_commit_commits_staged_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo_dir = tmp_path / "repo"
            repo_dir.mkdir()
            _init_repo(repo_dir)
            (repo_dir / "README.md").write_text("hello\n", encoding="utf-8")
            _run_git(repo_dir, "add", ".")
            _run_git(repo_dir, "commit", "-m", "initial")

            (repo_dir / "new.txt").write_text("content\n", encoding="utf-8")
            _run_git(repo_dir, "add", "new.txt")

            repo = _make_repository(upload_path=tmp_path, work_dir=tmp_path / "work")
            result = repo.git_commit(work_dir=str(repo_dir), commit_message="add new file")

            self.assertIsNotNone(result)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(_run_git(repo_dir, "rev-list", "--count", "HEAD").stdout.strip(), "2")

    def test_git_commit_raises_on_non_git_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            not_a_repo = tmp_path / "plain"
            not_a_repo.mkdir()

            repo = _make_repository(upload_path=tmp_path, work_dir=tmp_path / "work")
            with self.assertRaises(OSError):
                repo.git_commit(work_dir=str(not_a_repo), commit_message="fail")

    def test_upload_repeated_same_content_skips_commit_and_push(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            remote_dir = tmp_path / "demo.git"
            _run_git(tmp_path, "init", "--bare", "-b", "main", str(remote_dir))

            seed_dir = tmp_path / "seed"
            seed_dir.mkdir()
            _init_repo(seed_dir)
            (seed_dir / ".gitkeep").write_text("", encoding="utf-8")
            _run_git(seed_dir, "add", ".")
            _run_git(seed_dir, "commit", "-m", "init")
            _run_git(seed_dir, "remote", "add", "origin", str(remote_dir))
            _run_git(seed_dir, "push", "-u", "origin", "main")

            upload_dir = tmp_path / "upload"
            upload_dir.mkdir()
            (upload_dir / "model.txt").write_text("weights-v1\n", encoding="utf-8")

            work_dir = tmp_path / "work"
            repo = _make_repository(upload_path=upload_dir, work_dir=work_dir)
            orig_clone = repo.git_clone

            def _clone_with_identity(branch_name: str, repo_url: str) -> None:
                orig_clone(branch_name=branch_name, repo_url=repo_url)
                _run_git(Path(repo.repo_dir), "config", "user.name", "Test User")
                _run_git(Path(repo.repo_dir), "config", "user.email", "test@example.com")
                _run_git(Path(repo.repo_dir), "config", "commit.gpgsign", "false")

            with (
                patch.object(repo, "generate_repo_clone_url", return_value=str(remote_dir)),
                patch.object(repo, "track_large_files", return_value=[]),
                patch.object(repo, "git_clone", side_effect=_clone_with_identity),
            ):
                repo.upload()
                count_after_first = _run_git(remote_dir, "rev-list", "--count", "main").stdout.strip()
                self.assertEqual(count_after_first, "2")

                # Repeating upload with identical content must succeed without creating a commit
                repo.upload()
                count_after_second = _run_git(remote_dir, "rev-list", "--count", "main").stdout.strip()
                self.assertEqual(count_after_second, "2")


if __name__ == "__main__":
    unittest.main()
