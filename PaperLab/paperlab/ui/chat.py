"""Panel hỏi đáp: một/nhiều bài, cục bộ hoặc API, Zero/Few-shot, dẫn chứng."""

from __future__ import annotations

from html import escape

import streamlit as st

from paperlab.domain import Article
from paperlab.prompts import PROFILES
from paperlab.providers import Connection
from paperlab.rag import MAX_CORPUS_PAPERS
from paperlab.reading import CORPUS_SUGGESTIONS_BY_MODE, READING_MODES, SUGGESTIONS_BY_MODE
from paperlab.store import PaperStore
from paperlab.ui.chrome import empty_state, section
from paperlab.ui.render import choose_corpus, cited_passages, claim_html
from paperlab.ui.sources import add_sources
from paperlab.ui.state import PROMPT_TITLES, QUESTION_SCOPES, Operation, clear_citation, open_citation, run_operation

__all__ = ["chat_panel", "choose_corpus", "render_answer"]


def render_answer(operation: Operation, index: int, article_ids: tuple[str, ...]):
    result = operation.result
    if operation.notice:
        st.warning(operation.notice, icon=":material/info:")
    if result.claims or operation.engine:
        parts = ["Trả lời theo tài liệu" if operation.generated else "Trích đoạn liên quan"]
        if operation.engine:
            parts.append(operation.engine)
        if operation.prompt_profile:
            parts.append(PROMPT_TITLES[operation.prompt_profile])
        variant = "ai" if operation.generated else "local"
        st.html(f'<span class="answer-badge" data-mode="{variant}">{escape(" · ".join(parts))}</span>')
        for position, claim in enumerate(result.claims):
            passages = cited_passages([claim], result.sources)
            st.html(claim_html(claim, badges=False))
            with st.container(horizontal=True, gap="xsmall", key=f"citations_chat_{index}_{position}"):
                for passage in passages:
                    active = st.session_state.get("reading_citation") == passage
                    st.button(
                        f"{passage.label} · trang {passage.chunk.page}",
                        icon=":material/format_quote:",
                        key=f"cite_{index}_{position}_{passage.label}",
                        type="primary" if active else "secondary",
                        help=passage.chunk.title if len(article_ids) > 1 else "Xem dẫn chứng và trang PDF",
                        on_click=open_citation,
                        args=(passage,),
                    )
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


def chat_panel(store: PaperStore, articles: dict[str, Article], selected: str | None, backend: Connection | None):
    engine = f"{backend.label} · Agentic RAG" if backend else "Chạy cục bộ · MiniLM + BM25"
    section("Hỏi đáp", engine)
    if not selected:
        empty_state("Thêm bài báo ở bảng Tài liệu để bắt đầu hỏi đáp.", mark="book")
        if st.button("Thêm PDF", icon=":material/add:", key="empty_chat_add"):
            add_sources(store)
        return

    controls = st.container(key="chat_controls")
    with controls:
        if len(articles) > 1:
            st.session_state.setdefault("qa_scope", "single")
            mode = st.segmented_control(
                "Phạm vi",
                QUESTION_SCOPES,
                format_func=QUESTION_SCOPES.get,
                required=True,
                key="qa_scope",
                label_visibility="collapsed",
                on_change=clear_citation,
            )
        else:
            mode = "single"
        st.session_state.setdefault("reading_mode", "pass1")
        reading_mode = st.segmented_control(
            "Lượt đọc",
            READING_MODES,
            format_func=READING_MODES.get,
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
        st.html(
            f'<div class="active-paper"><b>Bài đang đọc</b>'
            f"<span>{escape(articles[selected].title)}</span></div>"
        )

    history = st.session_state.history.get(history_key, [])
    profile = "few-shot"
    if backend and len(article_ids) == 1:
        profile = st.selectbox(
            "Zero-shot / Few-shot",
            PROFILES,
            index=1,
            format_func=PROMPT_TITLES.get,
            key="qa_prompt_profile",
        )
    elif not backend:
        st.caption("Cục bộ · truy xuất và trích dẫn nguyên văn từ PDF")

    scroll_latest = st.session_state.pop("scroll_chat_to_latest", False)
    with st.container(height=380, border=False, key="conversation", autoscroll=scroll_latest):
        if not history:
            empty_state("Chọn lượt đọc, dùng câu gợi ý hoặc tự hỏi. Mỗi trả lời kèm trang PDF.", mark="chat")
            with st.container(key="starter_questions"):
                for index, prompt in enumerate(suggestions):
                    st.button(
                        prompt,
                        key=f"suggest_{reading_mode}_{index}",
                        icon=":material/edit_note:",
                        width="stretch",
                        on_click=st.session_state.update,
                        kwargs={composer_key: prompt},
                        help="Điền câu hỏi vào ô soạn thảo",
                    )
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
            return assistant.ask(
                selected,
                question,
                agentic=agentic,
                previous_question=previous,
                prompt_profile=profile,
            )

        outcome = run_operation(
            store,
            backend,
            ask,
            "Đang tìm bằng chứng…",
            prompt_profile=profile if len(article_ids) == 1 else "",
        )
        if outcome:
            st.session_state.history[history_key] = (history + [(question.strip(), outcome)])[-10:]
            st.session_state.scroll_chat_to_latest = True
            st.rerun()
