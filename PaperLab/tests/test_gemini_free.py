import json
import unittest
from contextlib import contextmanager
from unittest.mock import patch

import httpx
from google import genai

from paperlab.gemini import GEMINI_FREE_MODEL, Gemini, GeminiError
from paperlab.rag import AnswerOutput


@contextmanager
def free_client(respond):
    constructor = genai.Client
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        def mocked_client(**kwargs):
            kwargs["http_options"].httpx_client = transport
            return constructor(**kwargs)

        with patch("google.genai.Client", side_effect=mocked_client):
            with Gemini("fixture-free-key", GEMINI_FREE_MODEL, free_tier=True) as model:
                yield model


class GeminiFreeTierTest(unittest.TestCase):
    def test_free_mode_rejects_other_models_before_opening_a_client(self):
        with patch("google.genai.Client") as constructor:
            with self.assertRaises(GeminiError) as error:
                Gemini("fixture-free-key", "gemini-4-argon", free_tier=True)
        self.assertEqual(error.exception.kind, "model")
        constructor.assert_not_called()

    def test_connection_reads_metadata_only_and_generation_uses_the_same_model(self):
        requests = []

        def respond(request):
            requests.append((request.method, request.url.path))
            self.assertEqual(request.url.host, "generativelanguage.googleapis.com")
            self.assertEqual(request.headers["x-goog-api-key"], "fixture-free-key")
            if request.method == "GET":
                return httpx.Response(200, json={
                    "name": f"models/{GEMINI_FREE_MODEL}", "supportedGenerationMethods": ["generateContent"],
                })
            body = json.loads(request.content)
            self.assertNotIn("tools", body)
            self.assertNotIn("cachedContent", body)
            self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
            return httpx.Response(200, json={"candidates": [{
                "content": {"parts": [{"text": '{"claims":[],"missing":["Thiếu dẫn chứng."]}'}], "role": "model"},
                "finishReason": "STOP",
            }]})

        path = f"/v1beta/models/{GEMINI_FREE_MODEL}"
        with free_client(respond) as model:
            model.check_connection()
            self.assertEqual(requests, [("GET", path)])
            result = model.generate("Đọc nguồn.", {"sources": []}, AnswerOutput)
        self.assertEqual(requests, [("GET", path), ("POST", f"{path}:generateContent")])
        self.assertEqual(result.missing, ["Thiếu dẫn chứng."])

    def test_free_mode_reports_billing_quota_and_service_errors_without_retry(self):
        cases = (
            (402, [], "billing", "Free Tier chưa liên kết Cloud Billing"),
            (403, [{"reason": "FREE_TIER_VERIFICATION_REQUIRED"}], "auth", "Verify project"),
            (429, [], "quota", "Free Tier đã chạm hạn mức"),
            (503, [], "network", "chưa phản hồi ổn định"),
        )
        for status, details, kind, message in cases:
            with self.subTest(status=status):
                requests = []

                def respond(request):
                    requests.append(request)
                    return httpx.Response(status, json={"error": {
                        "code": status, "message": "Raw response fixture-free-key.", "details": details,
                    }})

                with free_client(respond) as model, self.assertRaises(GeminiError) as error:
                    model.generate("Đọc nguồn.", {"sources": []}, AnswerOutput)
                self.assertEqual(len(requests), 1)
                self.assertEqual(error.exception.kind, kind)
                self.assertEqual(error.exception.status, status)
                self.assertIn(message, str(error.exception))
                self.assertNotIn("fixture-free-key", str(error.exception))


if __name__ == "__main__":
    unittest.main()
