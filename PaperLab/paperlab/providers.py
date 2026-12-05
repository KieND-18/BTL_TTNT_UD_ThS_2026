import os
import re
from dataclasses import dataclass, field

from .claude_api import Claude
from .gemini import GEMINI_FREE_MODEL, Gemini
from .openai_api import OpenAI
from .provider_base import ProviderError


@dataclass(frozen=True)
class Provider:
    label: str
    key_var: str
    model_var: str | None
    models: tuple[str, ...]
    key_url: str
    pricing_url: str
    client: type

    def default_model(self) -> str:
        return (os.getenv(self.model_var, "").strip() if self.model_var else "") or self.models[0]

    def configured_key(self) -> str:
        return os.getenv(self.key_var, "").strip()


PROVIDERS = {
    "gemini-free": Provider(
        "Gemini Free Tier", "GEMINI_FREE_API_KEY", None, (GEMINI_FREE_MODEL,),
        "https://aistudio.google.com/apikey", "https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite", Gemini,
    ),
    "gemini": Provider(
        "Gemini API", "GEMINI_API_KEY", "GEMINI_MODEL", (GEMINI_FREE_MODEL, "gemini-3.5-flash"),
        "https://aistudio.google.com/apikey", "https://aistudio.google.com/docs/pricing", Gemini,
    ),
    "openai": Provider(
        "OpenAI (ChatGPT)", "OPENAI_API_KEY", "OPENAI_MODEL",
        ("gpt-5.4-mini", "gpt-5.4-nano", "gpt-4.1-mini"),
        "https://platform.openai.com/api-keys", "https://developers.openai.com/api/docs/pricing", OpenAI,
    ),
    "claude": Provider(
        "Claude (Anthropic)", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL",
        ("claude-haiku-5-5", "claude-sonnet-5-5"),
        "https://platform.claude.com/settings/keys", "https://platform.claude.com/docs/en/about-claude/pricing", Claude,
    ),
}


@dataclass(frozen=True)
class Connection:
    provider: str
    model: str
    key: str = field(repr=False)

    @property
    def label(self) -> str:
        return PROVIDERS[self.provider].label

    def open(self):
        client = PROVIDERS[self.provider].client
        if self.provider == "gemini-free":
            return client(self.key, self.model, free_tier=True)
        return client(self.key, self.model)


def make_connection(provider: str, model: str, key: str) -> Connection:
    model = model.strip()
    if provider in {"gemini", "gemini-free"}:
        model = model.removeprefix("models/")
    if provider == "gemini-free" and model != GEMINI_FREE_MODEL:
        raise ProviderError(f"Gemini Free Tier dùng mô hình {GEMINI_FREE_MODEL}.", "model")
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,199}", model) is None:
        raise ProviderError("Nhập đúng mã mô hình được nhà cung cấp công bố.", "model")
    key = key.strip()
    if not key or not key.isascii() or not key.isprintable() or any(char.isspace() for char in key):
        raise ProviderError(f"Hãy nhập khóa API hợp lệ của {PROVIDERS[provider].label}.", "auth")
    return Connection(provider, model, key)
