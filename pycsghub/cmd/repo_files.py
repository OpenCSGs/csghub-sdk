"""CLI helpers for browsing repository files (``ls`` and ``cat``).

Usage:
    csghub-cli ls OpenCSG/csg-wukong-1B
    csghub-cli ls OpenCSG/csg-wukong-1B --path configs -t model
    csghub-cli cat OpenCSG/csg-wukong-1B config.json
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict

import typer

from pycsghub import repo_files
from pycsghub.errors import AuthenticationError, RequestError

_ERRORS = (AuthenticationError, RequestError, ValueError)


def _fail(exc: Exception) -> None:
    print(f"Error: {exc}", file=sys.stderr)
    raise typer.Exit(code=1)


def ls(
    repo_id: str,
    repo_type: str = "model",
    revision: str | None = None,
    path: str | None = None,
    endpoint: str | None = None,
    token: str | None = None,
    json_output: bool = False,
) -> None:
    """List files in a repository directory."""
    try:
        files = repo_files.list_repo_files(
            repo_id,
            repo_type=repo_type,
            revision=revision,
            path=path,
            endpoint=endpoint,
            token=token,
        )
    except _ERRORS as exc:
        _fail(exc)
    if json_output:
        print(json.dumps([asdict(item) for item in files], indent=2, ensure_ascii=False))
        return
    for item in files:
        if item.size:
            print(f"{item.path}\t{item.size}")
        else:
            print(item.path)


def cat(
    repo_id: str,
    path_in_repo: str,
    repo_type: str = "model",
    revision: str | None = None,
    endpoint: str | None = None,
    token: str | None = None,
) -> None:
    """Write a repository file's raw bytes to stdout."""
    try:
        data = repo_files.read_repo_file(
            repo_id,
            path_in_repo,
            repo_type=repo_type,
            revision=revision,
            endpoint=endpoint,
            token=token,
        )
    except _ERRORS as exc:
        _fail(exc)
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None:
        buffer.write(data)
        buffer.flush()
    else:
        sys.stdout.write(data.decode("utf-8", errors="replace"))
        sys.stdout.flush()
