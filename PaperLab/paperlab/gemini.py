import json
from collections.abc import Callable

from pydantic import ValidationError

from .provider_base import MAX_OUTPUT_TOKENS, SYSTEM, TEMPERATURE, Output, ProviderError, StructuredModel, system_prompt

GEMINI_FREE_MODEL = "gemini-3.5-flash-lite"


class GeminiError(ProviderError):
    pass


def _api_error(error, free_tier: bool) -> GeminiError:
    details = error.details if isinstance(error.details, dict) else {}
    envelope = details.get("error", details)
    envelope = envelope if isinstance(envelope, dict) else {}
    reasons = {item.get("reason") for item in (envelope.get("details") or []) if isinstance(item, dict)}
    status = error.code
    if status == 401 or reasons & {"API_KEY_INVALID", "API_KEY_EXPIRED", "API_KEY_SERVICE_BLOCKED",
                                  "ACCESS_TOKEN_TYPE_UNSUPPORTED"}:
        return GeminiError("Google từ chối khóa Gemini. Kiểm tra khóa đã được kích hoạt trong Google AI Studio.",
                           "auth", status)
    if "FREE_TIER_VERIFICATION_REQUIRED" in reasons:
        return GeminiError("Google yêu cầu xác minh dự án Free Tier. "
                           "Mở Projects trong Google AI Studio và chọn Verify project.", "auth", status)
    if status == 402 or reasons & {"BILLING_DISABLED", "BILLING_NOT_ENABLED"}:
        if free_tier:
            return GeminiError("Google yêu cầu xử lý thanh toán cho dự án này. "
                               "Kiểm tra khóa có thuộc dự án Free Tier chưa liên kết Cloud Billing.",
                               "billing", status)
        return GeminiError("Kiểm tra trạng thái thanh toán của dự án Gemini trong Google AI Studio.",
                           "billing", status)
    if status == 403:
        return GeminiError("Khóa Gemini chưa có quyền truy cập. Kiểm tra hạn chế khóa và dự án Gemini API.",
                           "auth", status)
    if status == 404:
        return GeminiError("Mô hình chưa khả dụng với khóa này. Chọn mô hình khác trong Cài đặt.", "model", status)
    if status == 429:
        tier = "Gemini Free Tier" if free_tier else "Gemini"
        return GeminiError(f"{tier} đã chạm hạn mức. Xem mục Usage trong Google AI Studio.", "quota", status)
    if status == 400:
        return GeminiError("Gemini từ chối yêu cầu. Kiểm tra mô hình và cấu hình dự án.", "request", status)
    return GeminiError("Dịch vụ Gemini chưa phản hồi ổn định.", "network", status)


class Gemini:
    def __init__(self, api_key: str, model: str, *, free_tier: bool = False):
        from google import genai
        from google.genai import types

        if not api_key.strip():
            raise GeminiError("Hãy nhập khóa Gemini trong Cài đặt.", "auth")
        if free_tier and model != GEMINI_FREE_MODEL:
            raise GeminiError(f"Gemini Free Tier trong PaperLab dùng mô hình {GEMINI_FREE_MODEL}.", "model")
        self.client = genai.Client(
            api_key=api_key.strip(), enterprise=False,
            http_options=types.HttpOptions(
                base_url="https://generativelanguage.googleapis.com", api_version="v1beta", timeout=25_000,
                retry_options=types.HttpRetryOptions(
                    attempts=1 if free_tier else 2, initial_delay=0.45, max_delay=1.0,
                    http_status_codes=[500, 502, 503, 504],
                ),
            ),
        )
        self.model = model
        self.free_tier = free_tier

    def _request(self, operation: Callable):
        from google.genai import errors
        from httpx import HTTPError
        from httpx2 import HTTPError as HTTPError2

        try:
            return operation()
        except errors.APIError as error:
            raise _api_error(error, self.free_tier) from None
        except (HTTPError, HTTPError2, OSError):
            raise GeminiError("Không kết nối được đến Gemini. Kiểm tra đường truyền.", "network") from None
        except ValueError:
            raise GeminiError("Gemini trả về phản hồi không đọc được.", "response") from None

    def check_connection(self) -> None:
        """Kiểm tra quyền đọc metadata của mô hình. Xem hạng thanh toán trong Google AI Studio."""
        metadata = self._request(lambda: self.client.models.get(model=self.model))
        if metadata.supported_actions is not None and "generateContent" not in metadata.supported_actions:
            raise GeminiError("Mô hình Gemini này không hỗ trợ tạo câu trả lời dạng văn bản.", "model")

    def generate(self, instruction: str, payload: dict, schema: type[Output]) -> Output:
        from google.genai import types

        response = self._request(
            lambda: self.client.models.generate_content(
                model=self.model,
                contents=json.dumps(payload, ensure_ascii=False),
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt(instruction),
                    response_mime_type="application/json",
                    response_json_schema=schema.model_json_schema(),
                    max_output_tokens=MAX_OUTPUT_TOKENS,
                    temperature=TEMPERATURE,
                ),
            )
        )
        try:
            return schema.model_validate_json(response.text or "")
        except (ValidationError, ValueError):
            raise GeminiError("Phản hồi Gemini thiếu dữ liệu hoặc sai định dạng.", "response") from None

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.client.close()
