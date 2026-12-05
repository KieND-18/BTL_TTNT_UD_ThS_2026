import json
from urllib.parse import quote

from .provider_base import MAX_OUTPUT_TOKENS, JsonProvider, Output, ProviderError, structured_schema, system_prompt


class Claude(JsonProvider):
    label = "Claude"
    base_url = "https://api.anthropic.com"

    def _headers(self, api_key: str) -> dict[str, str]:
        return {"x-api-key": api_key, "anthropic-version": "2026-10-21"}

    def _api_error(self, status: int, body: dict) -> ProviderError:
        error = body.get("error")
        message = str(error.get("message", "")).lower() if isinstance(error, dict) else ""
        if status == 402 or (status == 400 and ("credit balance" in message or "spend limit" in message)):
            return ProviderError("Tài khoản Claude chưa thể thanh toán cho API. Kiểm tra số dư và giới hạn chi tiêu "
                                 "trong Claude Console.", "billing", status)
        return super()._api_error(status, body)

    def check_connection(self) -> None:
        metadata = self._request("GET", f"/v1/models/{quote(self.model, safe='')}")
        model_id = metadata.get("id")
        if not isinstance(model_id, str) or not model_id:
            raise ProviderError("Claude trả về thông tin mô hình không hợp lệ.", "response")
        capabilities = metadata.get("capabilities")
        structured = capabilities.get("structured_outputs") if isinstance(capabilities, dict) else None
        if isinstance(structured, dict) and structured.get("supported") is False:
            raise ProviderError("Mô hình Claude này chưa hỗ trợ trả lời theo lược đồ JSON của PaperLab.", "model")

    def generate(self, instruction: str, payload: dict, schema: type[Output]) -> Output:
        response = self._request("POST", "/v1/messages", json={
            "model": self.model,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "system": system_prompt(instruction),
            "messages": [{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            "output_config": {"format": {"type": "json_schema", "schema": structured_schema(schema)}},
        })
        if response.get("stop_reason") == "max_tokens":
            raise ProviderError("Claude đã chạm giới hạn độ dài trước khi hoàn tất câu trả lời.", "response")
        if response.get("stop_reason") == "refusal":
            raise ProviderError("Claude từ chối trả lời yêu cầu này.", "response")
        blocks = response.get("content")
        if not isinstance(blocks, list):
            raise ProviderError("Claude trả về phản hồi sai định dạng.", "response")
        text = "".join(
            block["text"] for block in blocks
            if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
        )
        return self._validate(schema, text)
