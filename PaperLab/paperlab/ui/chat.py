"""Panel hỏi đáp và hiển thị câu trả lời."""

from __future__ import annotations

from html import escape

import streamlit as st

from paperlab.domain import Article
from paperlab.prompts import PROFILES
from paperlab.providers import Connection
from paperlab.rag import MAX_CORPUS_PAPERS
from paperlab.store import PaperStore
from paperlab.ui.chrome import section
from paperlab.ui.render import claim_html, cited_passages
from paperlab.ui.sources import add_sources
from paperlab.reading import CORPUS_SUGGESTIONS_BY_MODE, SUGGESTIONS_BY_MODE
from paperlab.ui.state import (
    PROMPT_TITLES,
    QUESTION_SCOPES,
    READING_MODE_OPTIONS,
    Operation,
    clear_citation,
    open_citation,
    run_operation,
)


def render_answer(operation: Operation, index: int, article_ids: tuple[str, ...]):
    result = operation.result
    if operation.notice:
        st.warning(operation.notice)
    if result.claims or operation.engine:
        label = "Trả lời theo tài liệu" if operation.generated else "Trích đoạn liên quan"
        if operation.engine:
            label += f" · {operation.engine}"
        if operation.prompt_profile:
            label += f" · {PROMPT_TITLES[operation.prompt_profile]}"
        st.caption(label)
        for position, claim in enumerate(result.claims):
            passages = cited_passages([claim], result.sources)
            st.html(claim_html(claim, badges=False))
            with st.container(horizontal=True, gap="xsmall", key=f"citations_chat_{index}_{position}"):
                for passage in passages:
                    active = st.session_state.get("reading_citation") == passage
                    st.button(f"{passage.label} · trang {passage.chunk.page}", icon=":material/format_quote:",
                              key=f"cite_{index}_{position}_{passage.label}",
                              type="primary" if active else "secondary",
                              help=passage.chunk.title if len(article_ids) > 1 else "Đọc trích đoạn và mở trang PDF gốc",
                              on_click=open_citation, args=(passage,))
    for gap in result.missing:
        st.html(f'<p class="muted">{escape(gap)}</p>')
    if result.initial:
        trace = f"Truy xuất · {len(result.initial) + len(result.additional)} đoạn"
        with st.expander(trace):
            if result.followup_query:
                st.text(f"Tìm thêm · {result.followup_query}")
            if result.trace_note:
                st.caption(result.trace_note)
            for source in result.initial + result.additional:
                chunk = result.sources[source]
                article_label = f" · {chunk.title}" if len(article_ids) > 1 else ""
                st.text(f"{source} · Trang PDF {chunk.page}{article_label}")


def choose_corpus(articles: dict[str, Article], selected: str | None, limit: int, label: str, key: str):
    if key not in st.session_state:
        order = [selected] + [article_id for article_id in articles if article_id != selected]
        st.session_state[key] = [article_id for article_id in order if article_id in articles][:2]
    else:
        valid = [article_id for article_id in st.session_state[key] if article_id in articles][:limit]
        if valid != st.session_state[key]:
            st.session_state[key] = valid
    return tuple(st.multiselect(
        label, list(articles), key=key, max_selections=limit,
        format_func=lambda article_id: articles[article_id].title,
        on_change=clear_citation if key == "qa_corpus" else None,
    ))


def chat_panel(store: PaperStore, articles: dict[str, Article], selected: str | None, backend: Connection | None):
    section("Hỏi đáp", "Đọc theo 3 lượt: định hướng → kỹ thuật → điều kiện áp dụng")
    if not selected:
        st.html('<div class="chat-intro"><h3>Thêm bài báo để bắt đầu</h3>'
                '<p>Chọn một PDF trong bảng Tài liệu để hỏi theo khung đọc chuyên môn.</p></div>')
        if st.button("Thêm tài liệu", icon=":material/add:", key="empty_chat_add"):
            add_sources(store)
        return
    if len(articles) > 1:
        st.session_state.setdefault("qa_scope", "single")
        mode = st.segmented_control("Phạm vi tìm bằng chứng", QUESTION_SCOPES, format_func=QUESTION_SCOPES.get,
                                    required=True, key="qa_scope", label_visibility="collapsed",
                                    on_change=clear_citation)
    else:
        mode = "single"
    st.session_state.setdefault("reading_mode", "pass1")
    reading_mode = st.segmented_control(
        "Lượt đọc",
        READING_MODE_OPTIONS,
        format_func=READING_MODE_OPTIONS.get,
        required=True,
        key="reading_mode",
        label_visibility="collapsed",
    )
    if mode == "corpus":
        chosen = choose_corpus(articles, selected, MAX_CORPUS_PAPERS, "Bài báo dùng để trả lời", "qa_corpus")
        if len(chosen) < 2:
            st.info(f"Chọn từ 2 đến {MAX_CORPUS_PAPERS} bài để hỏi trên nhiều nguồn.")
            return
        article_ids = tuple(sorted(chosen))
        history_key = article_ids
        composer_key = "ask_corpus_" + "_".join(article_ids)
        suggestions = CORPUS_SUGGESTIONS_BY_MODE[reading_mode]
    else:
        article_ids = (selected,)
        history_key = selected
        composer_key = f"ask_{selected}"
        suggestions = SUGGESTIONS_BY_MODE[reading_mode]
        st.html(f'<div class="active-paper"><b>Bài đang đọc</b><span>{escape(articles[selected].title)}</span></div>')
    history = st.session_state.history.get(history_key, [])
    profile = "few-shot"
    if backend:
        st.toggle("Cho phép AI tìm thêm một lượt", key="agentic", value=True)
        if len(article_ids) == 1:
            profile = st.selectbox("Prompt hỏi đáp", PROFILES, index=1, format_func=PROMPT_TITLES.get,
                                   key="qa_prompt_profile")
    else:
        st.caption("Cục bộ · truy xuất và trích dẫn nguyên văn")
    scroll_latest = st.session_state.pop("scroll_chat_to_latest", False)
    with st.container(height=380, border=False, key="conversation", autoscroll=scroll_latest):
        if not history:
            st.html(
                '<div class="chat-intro"><h3>Đọc chuyên môn, có dẫn chứng</h3>'
                '<p>Chọn lượt đọc phía trên, rồi dùng câu gợi ý. Mỗi trả lời kèm trang PDF gốc.</p></div>'
            )
            with st.container(key="starter_questions"):
                for index, prompt in enumerate(suggestions):
                    st.button(prompt, key=f"suggest_{reading_mode}_{index}", icon=":material/edit_note:",
                              width="stretch", on_click=st.session_state.update, kwargs={composer_key: prompt},
                              help="Điền câu hỏi vào ô soạn thảo")
        for index, (question, result) in enumerate(history):
            with st.chat_message("user"):
                st.html(f'<div class="question-text">{escape(question)}</div>')
            with st.chat_message("assistant"):
                render_answer(result, index, article_ids)
    question = st.chat_input("Đặt câu hỏi về bài báo…", key=composer_key, max_chars=1200)
    if question:
        agentic = st.session_state.get("agentic", True)
        previous = history[-1][0] if history else ""

        def ask(assistant):
            if len(article_ids) > 1:
                return assistant.ask_corpus(article_ids, question, agentic=agentic, previous_question=previous)
            return assistant.ask(selected, question, agentic=agentic, previous_question=previous, prompt_profile=profile)

        outcome = run_operation(store, backend, ask, "Đang tìm bằng chứng…",
                                prompt_profile=profile if len(article_ids) == 1 else "")
        if outcome:
            st.session_state.history[history_key] = (history + [(question.strip(), outcome)])[-10:]
            st.session_state.scroll_chat_to_latest = True
            st.rerun()
