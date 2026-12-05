import json
import unittest

import httpx

from paperlab.claude_api import Claude
from paperlab.provider_base import MAX_OUTPUT_TOKENS, ProviderError, system_prompt
from paperlab.rag import AnswerOutput


MODEL = "claude-haiku-5-5"
FIXTURE_KEY = "fixture-claude-api-key"


class ClaudeContractTest(unittest.TestCase):
    def test_model_check_only_reads_metadata(self):
        requests = []

        def metadata(request):
            requests.append(request)
            return httpx.Response(200, json={
                "id": MODEL, "capabilities": {"structured_outputs": {"supported": True}},
            })

        with Claude(FIXTURE_KEY, MODEL, transport=httpx.MockTransport(metadata)) as model:
            model.check_connection()
        request, = requests
        self.assertEqual((request.method, str(request.url)), ("GET", f"https://api.anthropic.com/v1/models/{MODEL}"))
        self.assertEqual(request.headers["x-api-key"], FIXTURE_KEY)
        self.assertEqual(request.headers["anthropic-version"], "2026-10-21")
        self.assertEqual(request.content, b"")

    def test_generates_schema_output_for_haiku_and_sonnet(self):
        question = {"question": "Dữ liệu có bao nhiêu mẫu?"}
        answer = AnswerOutput(claims=[], missing=["Chưa tìm thấy số mẫu."])
        requests = []

        def generate(request):
            requests.append(request)
            return httpx.Response(200, json={
                "stop_reason": "end_turn", "content": [
                    {"type": "thinking", "thinking": "internal"},
                    {"type": "text", "text": answer.model_dump_json()},
                ],
            })

        for model_id in (MODEL, "claude-sonnet-5-5"):
            with self.subTest(model_id=model_id):
                with Claude(FIXTURE_KEY, model_id, transport=httpx.MockTransport(generate)) as model:
                    actual = model.generate("Hãy trả lời.", question, AnswerOutput)
                self.assertEqual(actual, answer)
                request = requests[-1]
                self.assertEqual((request.method, request.url.path), ("POST", "/v1/messages"))
                body = json.loads(request.content)
                self.assertEqual(body["model"], model_id)
                self.assertEqual(body["max_tokens"], MAX_OUTPUT_TOKENS)
                self.assertEqual(body["system"], system_prompt("Hãy trả lời."))
                self.assertEqual(json.loads(body["messages"][0]["content"]), question)
                self.assertNotIn("temperature", body)
                output_format = body["output_config"]["format"]
                self.assertEqual(output_format["type"], "json_schema")
                self.assertEqual(set(output_format["schema"]["required"]), {"claims", "missing"})
                self.assertFalse(output_format["schema"]["additionalProperties"])
                self.assertFalse(output_format["schema"]["$defs"]["Reference"]["additionalProperties"])
        self.assertEqual(len(requests), 2)

    def test_model_check_indicates_unsupported_structured_outputs(self):
        def unsupported(_):
            return httpx.Response(200, json={
                "id": MODEL, "capabilities": {"structured_outputs": {"supported": False}},
            })

        with Claude(FIXTURE_KEY, MODEL, transport=httpx.MockTransport(unsupported)) as model:
            with self.assertRaises(ProviderError) as raised:
                model.check_connection()
        self.assertEqual(raised.exception.kind, "model")

    def test_billing_and_refusals_do_not_expose_provider_reply(self):
        scenarios = (
            (400, {"error": {"message": f"Credit balance too low for {FIXTURE_KEY}"}}, "billing"),
            (402, {"error": {"message": FIXTURE_KEY}}, "billing"),
            (200, {"stop_reason": "refusal", "content": [{"type": "text", "text": FIXTURE_KEY}]}, "response"),
        )
        for status, reply, expected_kind in scenarios:
            with self.subTest(status=status):
                transport = httpx.MockTransport(lambda _: httpx.Response(status, json=reply))
                with Claude(FIXTURE_KEY, MODEL, transport=transport) as model:
                    with self.assertRaises(ProviderError) as raised:
                        model.generate("Hãy trả lời.", {}, AnswerOutput)
                self.assertEqual(raised.exception.kind, expected_kind)
                self.assertNotIn(FIXTURE_KEY, str(raised.exception))
