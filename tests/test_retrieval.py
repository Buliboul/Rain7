import tempfile
import unittest
from unittest.mock import patch

import requests

from core.retrieval import fetch_json, validate_forecast


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


VALID = {
    "daily": {"time": ["2026-01-01"], "precipitation_sum": [0.0]},
    "hourly": {"time": ["2026-01-01T00:00"], "precipitation": [0.0]},
}


class RetrievalTests(unittest.TestCase):
    def test_temporary_connection_failure_then_success(self):
        responses = [requests.ConnectionError("offline"), FakeResponse(payload=VALID)]

        class Session:
            def get(self, *args, **kwargs):
                response = responses.pop(0)
                if isinstance(response, Exception):
                    raise response
                return response

        payload, error = fetch_json("https://example", {}, validate_forecast, Session(), attempts=2, backoff=0, sleeper=lambda _: None)
        self.assertEqual(payload, VALID)
        self.assertIsNone(error)

    def test_invalid_response_not_passed_through(self):
        payload, error = fetch_json(
            "https://example",
            {},
            validate_forecast,
            type("Session", (), {"get": lambda *args, **kwargs: FakeResponse(payload={"daily": {}, "hourly": {}})})(),
            attempts=1,
        )
        self.assertIsNone(payload)
        self.assertIn("invalid", error)

    def test_retry_after_is_respected(self):
        waited = []
        responses = [FakeResponse(503, headers={"Retry-After": "1.5"}), FakeResponse(payload=VALID)]

        class Session:
            def get(self, *args, **kwargs):
                return responses.pop(0)

        payload, error = fetch_json("https://example", {}, validate_forecast, Session(), attempts=2, sleeper=waited.append)
        self.assertEqual(payload, VALID)
        self.assertEqual(waited, [1.5])


if __name__ == "__main__":
    unittest.main()
