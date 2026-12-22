import io
import json
from unittest.mock import MagicMock, patch

import pytest

from pycsghub.lfs import LfsUploadCommand


def test_lfs_multipart_upload_sorts_part_keys_numerically(tmp_path):
    num_parts = 12
    chunk_size = 8
    chunks = [f"part-{n:02d}!".encode("ascii") for n in range(1, num_parts + 1)]
    assert all(len(c) == chunk_size for c in chunks)

    upload_file = tmp_path / "large.bin"
    upload_file.write_bytes(b"".join(chunks))

    # Simulate Go's json.Marshal on map[string]string: keys sorted lexicographically
    # ("1", "10", "11", "12", "2", "3", ..., "9", "chunk_size").
    header = {str(n): f"https://upload.example.com/part/{n}" for n in sorted(str(i) for i in range(1, num_parts + 1))}
    header["chunk_size"] = str(chunk_size)

    oid = "a" * 64
    completion_url = "https://upload.example.com/complete"
    stdin_lines = [
        json.dumps({"event": "init", "operation": "upload"}),
        json.dumps(
            {
                "event": "upload",
                "oid": oid,
                "path": str(upload_file),
                "action": {"href": completion_url, "header": header},
            }
        ),
        json.dumps({"event": "terminate"}),
    ]
    fake_stdin = io.StringIO("\n".join(stdin_lines) + "\n")
    fake_stdout = io.StringIO()

    uploaded = []

    def fake_put(url, data):
        payload = data.read()
        part_num = int(url.rsplit("/", 1)[-1])
        uploaded.append((url, payload))
        resp = MagicMock()
        resp.status_code = 200
        resp.headers = {"etag": f'"etag-{part_num}"'}
        resp.raise_for_status.return_value = None
        return resp

    complete_calls = []

    def fake_post(url, json):
        complete_calls.append((url, json))
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status.return_value = None
        return resp

    with (
        patch("sys.stdin", fake_stdin),
        patch("sys.stdout", fake_stdout),
        patch("pycsghub.lfs.requests.put", side_effect=fake_put),
        patch("pycsghub.lfs.requests.post", side_effect=fake_post),
        pytest.raises(SystemExit) as exc_info,
    ):
        LfsUploadCommand().run()

    assert exc_info.value.code == 0
    assert uploaded == [(f"https://upload.example.com/part/{n}", chunks[n - 1]) for n in range(1, num_parts + 1)]
    assert len(complete_calls) == 1
    assert complete_calls[0][0] == completion_url
    assert complete_calls[0][1] == {
        "oid": oid,
        "parts": [{"etag": f'"etag-{n}"', "partNumber": n} for n in range(1, num_parts + 1)],
    }
    stdout_msgs = [json.loads(line) for line in fake_stdout.getvalue().splitlines() if line.strip()]
    assert stdout_msgs[-1] == {"event": "complete", "oid": oid}
