"""Session helpers và kiểu dữ liệu dùng chung cho giao diện."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import streamlit as st

from paperlab.domain import Chunk, PaperLabError
from paperlab.provider_base import ProviderError
from paperlab.providers import Connection
from paperlab.rag import ResearchAssistant
from paperlab.research import ResearchStore
from paperlab.store import PaperStore

LOGGER = logging.getLogger("paperlab")
MOBILE_PANES = {"sources": "Tài liệu", "chat": "Hỏi đáp", "tools": "Công cụ"}
QUESTION_SCOPES = {"single": "Hỏi một bài", "corpus": "Hỏi nhiều bài (2–6)"}
PROMPT_TITLES = {"zero-shot": "Zero-shot", "few-shot": "Few-shot"}
STOPPING_ERRORS = frozenset({"auth", "model", "quota", "billing"})


@dataclass(frozen=True)
class Operation:
    result: Any
    generated: bool
    notice: str = ""
    prompt_profile: str = ""
    engine: str = ""


@dataclass(frozen=True)
class CitedPassage:
    label: str
    chunk: Chunk
    quotes: tuple[str, ...]


def error_message(error: Exception) -> str:
    if isinstance(error, PaperLabError):
        return str(error)
    LOGGER.error("PaperLab operation failed: %s", type(error).__name__)
    return "Thao tác chưa hoàn tất. Hãy thử lại."


@st.cache_resource(show_spinner=False)
def open_store(path: Path) -> PaperStore:
    return PaperStore(path)


@st.cache_resource(show_spinner=False)
def open_research(path: Path) -> ResearchStore:
    return ResearchStore(open_store(path))


def current_backend() -> Connection | None:
    return st.session_state.get("api_connections", {}).get(st.session_state.get("active_provider"))


def select_article(article_id: str):
    st.session_state.active_source = article_id
    st.session_state.qa_scope = "single"
    st.session_state.pop("reading_citation", None)
    st.session_state.mobile_navigation = "chat"


def clear_citation():
    st.session_state.pop("reading_citation", None)


def open_citation(passage: CitedPassage):
    st.session_state.reading_citation = passage
    st.session_state.mobile_navigation = "tools"


def close_citation():
    clear_citation()
    st.session_state.mobile_navigation = "chat"


def activate_provider(provider: str | None, message: str):
    st.session_state.active_provider = provider
    st.session_state.pop("backend_problem", None)
    st.session_state.flash = message
    st.rerun()


def run_operation(
    store: PaperStore, backend: Connection | None, function, label: str, *, prompt_profile: str = "",
) -> Operation | None:
    with st.spinner(label, show_time=True):
        notice = ""
        try:
            if backend:
                try:
                    with backend.open() as model:
                        result = function(ResearchAssistant(store, model))
                    st.session_state.pop("backend_problem", None)
                    return Operation(result, generated=True, prompt_profile=prompt_profile,
                                     engine=f"{backend.label} · {backend.model}")
                except ProviderError as error:
                    notice = str(error) + " PaperLab đã dùng bộ truy xuất cục bộ cho yêu cầu này."
                    st.session_state.backend_problem = str(error)
                    if error.kind in STOPPING_ERRORS:
                        st.session_state.active_provider = None
            elif reason := st.session_state.get("backend_problem"):
                notice = reason + " PaperLab đang dùng bộ truy xuất cục bộ."
            return Operation(function(ResearchAssistant(store)), generated=False, notice=notice)
        except Exception as error:
            st.error(error_message(error))
            return None
