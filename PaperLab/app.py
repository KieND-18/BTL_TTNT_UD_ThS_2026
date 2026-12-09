"""PaperLab — trợ lý đọc bài báo khoa học (Streamlit)."""

import streamlit as st

from paperlab.config import DATA_DIR, ROOT
from paperlab.ui import (
    MOBILE_PANES,
    chat_panel,
    current_backend,
    error_message,
    header,
    open_research,
    open_store,
    preview,
    select_article,
    source_panel,
    tools_panel,
)
from paperlab.ui.chrome import settings
from paperlab.ui.tools import prompt_tool

# Tương thích AppTest / import cũ từ app.
__all__ = [
    "MOBILE_PANES",
    "chat_panel",
    "current_backend",
    "error_message",
    "header",
    "main",
    "open_research",
    "open_store",
    "preview",
    "prompt_tool",
    "select_article",
    "settings",
    "source_panel",
    "tools_panel",
]


def main():
    st.set_page_config(
        page_title="PaperLab · Đọc bài báo",
        page_icon="📘",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.html(ROOT / "paperlab" / "ui.css")
    st.session_state.setdefault("history", {})
    st.session_state.setdefault("studio_results", {})
    st.session_state.setdefault("agentic", True)
    backend = current_backend()
    with st.container(key="app_header"):
        header(backend)
    if message := st.session_state.pop("flash", None):
        st.success(message)
    for filename, message in st.session_state.pop("upload_failures", []):
        st.error(f"{filename} · {message}")
    try:
        store = open_store(DATA_DIR)
        research = open_research(DATA_DIR)
        articles = {article.id: article for article in store.list_articles()}
    except Exception as error:
        st.error(error_message(error))
        return
    pending = st.session_state.pop("pending_source", None)
    if pending in articles:
        select_article(pending)
    selected = st.session_state.get("active_source")
    if selected not in articles:
        selected = next(iter(articles), None)
        st.session_state.active_source = selected
    st.session_state.setdefault("mobile_navigation", "chat" if selected else "sources")
    focus = st.segmented_control("Khu vực làm việc", MOBILE_PANES, format_func=MOBILE_PANES.get,
                                 required=True, key="mobile_navigation", label_visibility="collapsed")
    with st.container(key="workspace"):
        st.html(f'<span class="mobile-focus" data-pane="{focus}" hidden></span>')
        sources, chat, tools = st.columns([1.05, 2.35, 1.05], gap="small")
        with sources, st.container(key="sources_panel", border=True):
            source_panel(store, research, articles, selected)
        with chat, st.container(key="chat_panel", border=True):
            chat_panel(store, articles, selected, backend)
        with tools, st.container(key="tools_panel", border=True):
            tools_panel(store, research, articles, selected, backend)
    if requested := st.session_state.pop("pdf_preview", None):
        article_id, page = requested
        if article_id in articles:
            preview(store, articles[article_id], page)


if __name__ == "__main__":
    main()
