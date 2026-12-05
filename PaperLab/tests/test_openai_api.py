import json
import unittest

import httpx

from paperlab.openai_api import OpenAI
from paperlab.provider_base import ProviderError
from paperlab.rag import AnswerOutput, ComparisonOutput


class OpenAIProviderTest(unittest.TestCase):
    def test_connection_checks_only_model_metadata(self):
        def respond(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url), "https://api.openai.com/v1/models/gpt-5.4-mini")
            self.assertEqual(request.headers["Authorization"], "Bearer fixture-key")
            self.assertEqual(request.content, b"")
            return httpx.Response(200, json={"id": "gpt-5.4-mini", "object": "model"})

        with OpenAI("fixture-key", "gpt-5.4-mini", transport=httpx.MockTransport(respond)) as client:
            client.check_connection()

    def test_structured_answer_uses_responses_and_validates_nested_nullable_fields(self):
        payload = {"question": "So sánh các bài.", "sources": []}
        expected = {"items": [{"criterion": "method", "a": None, "b": None, "difference": None}]}

        def respond(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.method, "POST")
            self.assertEqual(str(request.url), "https://api.openai.com/v1/responses")
            self.assertEqual(request.headers["Authorization"], "Bearer fixture-key")
            body = json.loads(request.content)
            self.assertEqual(body["model"], "gpt-5.4-mini")
            self.assertEqual(json.loads(body["input"]), payload)
            self.assertTrue(body["instructions"].endswith("\n\nSo sánh."))
            self.assertIs(body["store"], False)
            self.assertNotIn("temperature", body)
            response_format = body["text"]["format"]
            self.assertEqual(response_format["type"], "json_schema")
            self.assertIs(response_format["strict"], True)
            schema = response_format["schema"]
            self.assertIs(schema["additionalProperties"], False)
            row = schema["$defs"]["ComparisonItem"]
            self.assertIs(row["additionalProperties"], False)
            self.assertEqual(set(row["required"]), {"criterion", "a", "b", "difference"})
            self.assertIn({"type": "null"}, row["properties"]["a"]["anyOf"])
            response_text = json.dumps(expected)
            return httpx.Response(200, json={"status": "completed", "output": [
                {"type": "reasoning", "summary": []},
                {"type": "message", "role": "assistant", "content": [
                    {"type": "output_text", "text": response_text[:15]},
                    {"type": "output_text", "text": response_text[15:]},
                ]},
            ]})

        with OpenAI("fixture-key", "gpt-5.4-mini", transport=httpx.MockTransport(respond)) as client:
            result = client.generate("So sánh.", payload, ComparisonOutput)
        self.assertEqual(result.model_dump(), expected)

    def test_refusal_and_incomplete_responses_have_safe_messages(self):
        responses = [
            {"status": "incomplete", "output": []},
            {"status": "completed", "output": [{"type": "message", "content": [
                {"type": "refusal", "refusal": "sensitive-provider-text"},
            ]}]},
            {"status": "completed", "output": [{"type": "message", "content": [
                {"type": "output_text", "text": "sensitive-provider-text"},
            ]}]},
        ]
        for response in responses:
            with self.subTest(status=response["status"]):
                transport = httpx.MockTransport(lambda _: httpx.Response(200, json=response))
                with OpenAI("fixture-key", "gpt-5.4-mini", transport=transport) as client:
                    with self.assertRaises(ProviderError) as caught:
                        client.generate("Hỏi đáp.", {}, AnswerOutput)
                self.assertEqual(caught.exception.kind, "response")
                self.assertNotIn("sensitive-provider-text", str(caught.exception))

    def test_auth_and_billing_failures_are_classified_without_exposing_key(self):
        for status, code, kind in ((401, "invalid_api_key", "auth"), (429, "insufficient_quota", "quota")):
            with self.subTest(status=status):
                transport = httpx.MockTransport(lambda _: httpx.Response(
                    status, json={"error": {"code": code, "message": "Invalid or limited fixture-key."}},
                ))
                with OpenAI("fixture-key", "gpt-5.4-mini", transport=transport) as client:
                    with self.assertRaises(ProviderError) as caught:
                        client.check_connection()
                self.assertEqual(caught.exception.kind, kind)
                self.assertEqual(caught.exception.status, status)
                self.assertNotIn("fixture-key", str(caught.exception))
