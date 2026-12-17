import json
import unittest

from snapmatte import (
    AuthenticationError,
    InsufficientCreditsError,
    SnapMatte,
    SnapMatteError,
)


def make_transport(responses, record=None):
    """responses: a list of (status, headers, content) returned in order."""
    calls = {"n": 0}

    def transport(method, url, headers, body, timeout):
        calls["n"] += 1
        if record is not None:
            record["url"] = url
            record["headers"] = headers
            record["body"] = body
        status, hdrs, content = responses[min(calls["n"] - 1, len(responses) - 1)]
        return status, hdrs, content

    transport.calls = calls
    return transport


class RemoveBackgroundTests(unittest.TestCase):
    def test_sends_key_and_model_and_returns_png(self):
        png = b"\x89PNG"
        record = {}
        transport = make_transport(
            [(200, {"Content-Type": "image/png", "X-Model-Tier": "premium", "X-Credits-Charged": "2"}, png)],
            record,
        )
        client = SnapMatte(api_key="sm_test_abc", _transport=transport)
        result = client.remove_background(b"\x01\x02\x03", model="premium")

        self.assertEqual(record["headers"]["X-Api-Key"], "sm_test_abc")
        self.assertTrue(record["url"].endswith("/v1/removebg?model=premium"))
        self.assertEqual(result.image, png)
        self.assertEqual(result.credits_charged, 2)
        self.assertEqual(result.model, "premium")

    def test_maps_402(self):
        body = json.dumps({"errors": [{"title": "Out of credits."}]}).encode()
        transport = make_transport([(402, {}, body)])
        client = SnapMatte(api_key="sm_test_abc", _transport=transport)
        with self.assertRaises(InsufficientCreditsError):
            client.remove_background(b"\x01")

    def test_403_does_not_retry(self):
        body = json.dumps({"errors": [{"title": "Invalid API key."}]}).encode()
        transport = make_transport([(403, {}, body)])
        client = SnapMatte(api_key="bad", _transport=transport)
        with self.assertRaises(AuthenticationError):
            client.remove_background(b"\x01")
        self.assertEqual(transport.calls["n"], 1)

    def test_retries_500_then_succeeds(self):
        png = b"\x89"
        transport = make_transport(
            [(500, {}, b"boom"), (200, {"Content-Type": "image/png"}, png)]
        )
        client = SnapMatte(api_key="sm_test_abc", _transport=transport)
        result = client.remove_background(b"\x01")
        self.assertEqual(transport.calls["n"], 2)
        self.assertEqual(result.image, png)

    def test_base64_sends_json(self):
        png = b"\x89"
        record = {}
        transport = make_transport([(200, {"Content-Type": "image/png"}, png)], record)
        client = SnapMatte(api_key="sm_test_abc", _transport=transport)
        client.remove_background({"base64": "aGk="})
        self.assertEqual(record["headers"]["Content-Type"], "application/json")
        self.assertIn(b"image_file_b64", record["body"])

    def test_requires_api_key(self):
        with self.assertRaises(SnapMatteError):
            SnapMatte(_transport=make_transport([(200, {}, b"")]))


if __name__ == "__main__":
    unittest.main()
