import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pycsghub.repository import Repository


class RepositoryLfsPathsWithSpacesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work_dir = tmp.name
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "test")
        self.repo = Repository(
            repo_id="ns/name",
            upload_path=self.work_dir,
            work_dir=self.work_dir,
        )
        # git-lfs may not be installed, so record those calls instead of running them
        self.lfs_commands = []
        run_subprocess = self.repo.run_subprocess

        def fake_run(command, folder=None, check=True):
            args = command.split() if isinstance(command, str) else command
            if args[:2] == ["git", "lfs"]:
                self.lfs_commands.append(args)
                return subprocess.CompletedProcess(args, 0, "", "")
            # keep the user's global git config untouched
            if args[:3] == ["git", "config", "--global"]:
                args = ["git", "config"] + args[3:]
            return run_subprocess(args, folder, check)

        patcher = mock.patch.object(self.repo, "run_subprocess", side_effect=fake_run)
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.work_dir, check=True)

    def write(self, name, size=1):
        Path(self.work_dir, name).write_bytes(b"x" * size)

    def commit(self, *names):
        for name in names:
            # distinct contents, so git cannot pair unrelated files as a rename
            Path(self.work_dir, name).write_text(name)
        self.git("add", "-A")
        self.git("commit", "-qm", "init")

    def test_list_deleted_files_keeps_spaces(self):
        self.commit("my model.bin", " lead.txt", "keep me.txt")
        Path(self.work_dir, "my model.bin").unlink()
        self.git("rm", "-q", " lead.txt")
        self.write("keep me.txt", size=2)

        deleted = self.repo.list_deleted_files(work_dir=self.work_dir)

        self.assertEqual(sorted(deleted), [" lead.txt", "my model.bin"])

    def test_list_deleted_files_after_rename(self):
        self.commit("old name.txt", "gone.txt")
        self.git("mv", "old name.txt", "new name.txt")
        self.git("rm", "-q", "gone.txt")

        deleted = self.repo.list_deleted_files(work_dir=self.work_dir)

        self.assertEqual(deleted, ["gone.txt"])

    def test_track_large_files_with_spaces(self):
        self.commit("old model.bin")
        Path(self.work_dir, "old model.bin").unlink()
        self.write("my model.bin", size=1024 * 1024)

        tracked = self.repo.track_large_files(work_dir=self.work_dir)

        self.assertEqual(tracked, ["my model.bin"])
        self.assertEqual(
            self.lfs_commands,
            [
                ["git", "lfs", "track", "--filename", "my model.bin"],
                ["git", "lfs", "untrack", "old model.bin"],
            ],
        )


@unittest.skipUnless(shutil.which("git-lfs"), "git-lfs is not installed")
class RepositoryLfsLiteralFilenameTest(unittest.TestCase):
    def test_track_large_files_with_glob_characters(self):
        with tempfile.TemporaryDirectory() as work_dir:
            subprocess.run(["git", "init", "-q"], cwd=work_dir, check=True)
            name = "data[1].bin"
            Path(work_dir, name).write_bytes(b"x" * 1024 * 1024)
            repo = Repository(repo_id="ns/name", upload_path=work_dir, work_dir=work_dir)

            # keep the user's global git config untouched
            with mock.patch.object(repo, "set_git_config_quotepath"):
                repo.track_large_files(work_dir=work_dir)

            self.assertTrue(repo.is_tracked_with_lfs(Path(work_dir, name)))


if __name__ == "__main__":
    unittest.main()
