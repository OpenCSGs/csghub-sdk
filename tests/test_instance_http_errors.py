import io
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

import requests

from pycsghub.cmd import finetune, inference


def error_response(status_code: int, body: str) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response._content = body.encode()
    response.url = "https://hub.example.com/api/v1/models/ns/model"
    return response


class InstanceStartStopHTTPErrorTest(unittest.TestCase):
    def test_start_and_stop_raise_on_http_error(self):
        cases = [
            (401, '{"msg": "unauthorized"}'),
            (502, "<html>Bad Gateway</html>"),
        ]
        for module in (finetune, inference):
            for action in (module.start, module.stop):
                for status_code, body in cases:
                    name = f"{module.__name__}.{action.__name__} {status_code}"
                    with self.subTest(name), \
                            patch("requests.get", return_value=error_response(200, "{}")), \
                            patch("requests.put", return_value=error_response(status_code, body)):
                        output = io.StringIO()
                        with redirect_stderr(output), self.assertRaises(requests.HTTPError):
                            action(id=1, model="ns/model", token="t",
                                   endpoint="https://hub.example.com")
                        self.assertIn(body, output.getvalue())


if __name__ == "__main__":
    unittest.main()
