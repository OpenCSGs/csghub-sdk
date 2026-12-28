import json
from unittest import mock

from typer.testing import CliRunner

from pycsghub import FileInfo
from pycsghub.cli import app
from pycsghub.errors import AuthenticationError, RequestError

runner = CliRunner()


def test_cli_ls_prints_paths_and_sizes():
    files = [
        FileInfo(path="config.json", size=128, type="file"),
        FileInfo(path="subdir", size=0, type="dir"),
    ]
    with mock.patch("pycsghub.repo_files.list_repo_files", return_value=files) as list_mock:
        result = runner.invoke(
            app,
            [
                "ls",
                "ns/name",
                "-t",
                "dataset",
                "-r",
                "v1",
                "--path",
                "dir",
                "-e",
                "https://hub.example.com",
                "-k",
                "tok",
            ],
        )

    assert result.exit_code == 0
    assert result.stdout == "config.json\t128\nsubdir\n"
    list_mock.assert_called_once_with(
        "ns/name",
        repo_type="dataset",
        revision="v1",
        path="dir",
        endpoint="https://hub.example.com",
        token="tok",
    )


def test_cli_ls_json_output():
    files = [FileInfo(path="config.json", size=128, type="file")]
    with mock.patch("pycsghub.repo_files.list_repo_files", return_value=files):
        result = runner.invoke(app, ["ls", "ns/name", "--json"])

    assert result.exit_code == 0
    assert json.loads(result.stdout) == [
        {"path": "config.json", "size": 128, "type": "file"}
    ]


def test_cli_ls_error_exits_one():
    with mock.patch(
        "pycsghub.repo_files.list_repo_files",
        side_effect=AuthenticationError("bad token"),
    ):
        result = runner.invoke(app, ["ls", "ns/name"])

    assert result.exit_code == 1
    assert "Error: bad token" in result.stderr
    assert result.stdout == ""


def test_cli_cat_writes_raw_bytes_and_passes_options():
    data = b"\x00\x01hello\xff"
    with mock.patch("pycsghub.repo_files.read_repo_file", return_value=data) as read_mock:
        result = runner.invoke(
            app,
            [
                "cat",
                "ns/name",
                "dir/file.bin",
                "-t",
                "model",
                "-r",
                "v1",
                "-e",
                "https://hub.example.com",
                "-k",
                "tok",
            ],
        )

    assert result.exit_code == 0
    assert result.stdout_bytes == data
    read_mock.assert_called_once_with(
        "ns/name",
        "dir/file.bin",
        repo_type="model",
        revision="v1",
        endpoint="https://hub.example.com",
        token="tok",
    )


def test_cli_cat_error_exits_one():
    with mock.patch(
        "pycsghub.repo_files.read_repo_file",
        side_effect=RequestError("not found"),
    ):
        result = runner.invoke(app, ["cat", "ns/name", "missing.txt"])

    assert result.exit_code == 1
    assert "Error: not found" in result.stderr
    assert result.stdout_bytes == b""
