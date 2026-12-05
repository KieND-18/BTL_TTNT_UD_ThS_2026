import json
from urllib.parse import quote

from .provider_base import MAX_OUTPUT_TOKENS, JsonProvider, Output, ProviderError, structured_schema, system_prompt


class OpenAI(JsonProvider):
    label = "OpenAI"
    base_url = "https://api.openai.com"

    def _headers(self, api_key: str) -> dict:
        return {"Authorization": f"Bearer {api_key}"}

    def _api_error(self, status: int, body: dict) -> ProviderError:
        error = body.get("error")
        code = error.get("code") if isinstance(error, dict) else None
        if status == 402 or code in ("insufficient_quota", "billing_hard_limit_reached"):
            return ProviderError("Dự án OpenAI đã hết hạn mức API. Kiểm tra mục Usage và Billing.",
                                 "quota", status)
        return super()._api_error(status, body)

    def check_connection(self) -> None:
        model = self._request("GET", f"/v1/models/{quote(self.model, safe='')}")
        if not isinstance(model.get("id"), str) or not model["id"]:
            raise ProviderError("OpenAI trả về thông tin mô hình không hợp lệ.", "response")

    def generate(self, instruction: str, payload: dict, schema: type[Output]) -> Output:
        response = self._request("POST", "/v1/responses", json={
            "model": self.model,
            "instructions": system_prompt(instruction),
            "input": json.dumps(payload, ensure_ascii=False),
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "store": False,
            "text": {"format": {
                "type": "json_schema",
                "name": schema.__name__,
                "strict": True,
                "schema": structured_schema(schema),
            }},
        })
        if response.get("status") != "completed":
            raise ProviderError("OpenAI trả về phản hồi chưa hoàn tất.", "response")

        messages = response.get("output")
        if not isinstance(messages, list):
            raise ProviderError("OpenAI trả về phản hồi sai định dạng.", "response")
        texts = []
        for message in messages:
            if not isinstance(message, dict) or message.get("type") != "message":
                continue
            content = message.get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "refusal":
                    raise ProviderError("OpenAI từ chối tạo câu trả lời.", "response")
                if part.get("type") == "output_text" and isinstance(part.get("text"), str):
                    texts.append(part["text"])
        return self._validate(schema, "".join(texts))
