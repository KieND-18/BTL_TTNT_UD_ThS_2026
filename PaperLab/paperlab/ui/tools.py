"""Panel công cụ: đọc bài báo, nghiên cứu/đồ án, và xem dẫn chứng."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from html import escape

import streamlit as st

from paperlab.domain import Article
from paperlab.research import ResearchStore
from paperlab.ui.chrome import group_label, section
from paperlab.ui.reading_tools import compare_tool, summary_tool, translate_tool
from paperlab.ui.render import request_preview, show_quotes
from paperlab.ui.research_tools import matrix_tool, notebook_tool, save_evidence_form
from paperlab.ui.state import CitedPassage, close_citation
from paperlab.ui.study_tools import evaluation_tool, prompt_tool

__all__ = ["citation_panel", "prompt_tool", "tools_panel"]


@dataclass(frozen=True)
class ToolTile:
    key: str
    label: str
    icon: str
    caption: str
    disabled: bool
    action: Callable[[], None]
    featured: bool = False


def citation_panel(research: ResearchStore, passage: CitedPassage, article: Article):
    section("Dẫn chứng", "Đối chiếu trích đoạn với trang PDF gốc")
    st.button("Về hỏi đáp", icon=":material/arrow_back:", type="tertiary", on_click=close_citation)
    chunk = passage.chunk
    st.html(
        f'<div class="citation-source"><span>{escape(passage.label)} · '
        f"Trang PDF {chunk.page}/{article.pages}</span>"
        f"<h3>{escape(article.title)}</h3></div>"
    )
    show_quotes(passage)
    st.button(
        f"Mở trang PDF {chunk.page}",
        icon=":material/open_in_new:",
        type="primary",
        width="stretch",
        key="citation_open_page",
        on_click=request_preview,
        args=(article.id, chunk.page),
    )
    save_evidence_form(research, passage, f"chat_{chunk.id}_{passage.label}")
    with st.expander("Đọc thêm ngữ cảnh"):
        st.html(f'<div class="source-context">{escape(chunk.text)}</div>')


def _render_tiles(tiles: list[ToolTile]):
    for tile in tiles:
        variant = "featured" if tile.featured else "plain"
        with st.container(key=f"tile_{variant}_{tile.key}", border=True):
            if st.button(tile.label, icon=tile.icon, key=f"open_{tile.key}", disabled=tile.disabled, width="stretch"):
                tile.action()
            st.caption(tile.caption)


def tools_panel(store, research, articles, selected, backend):
    passage = st.session_state.get("reading_citation")
    if passage and passage.chunk.article_id in articles:
        citation_panel(research, passage, articles[passage.chunk.article_id])
        return

    section("Công cụ", "Đọc bài báo · nghiên cứu và đồ án")
    no_paper = not selected
    no_pair = len(articles) < 2
    with st.container(key="studio_cards"):
        group_label("Đọc bài báo", "Phiếu đọc · dịch · so sánh · sổ")
        _render_tiles(
            [
                ToolTile(
                    "summary",
                    "Phiếu đọc",
                    ":material/notes:",
                    "Định hướng → kỹ thuật → điều kiện áp dụng.",
                    no_paper,
                    lambda: summary_tool(store, articles, selected, backend),
                    featured=True,
                ),
                ToolTile(
                    "translate",
                    "Dịch bài báo",
                    ":material/translate:",
                    "Dịch Anh → Việt theo mục, kèm trang PDF.",
                    no_paper,
                    lambda: translate_tool(store, articles, selected, backend),
                    featured=True,
                ),
                ToolTile(
                    "compare",
                    "So sánh 2 bài",
                    ":material/compare_arrows:",
                    "Đối chiếu hai bài theo cùng tiêu chí.",
                    no_pair,
                    lambda: compare_tool(store, articles, selected, backend),
                ),
                ToolTile(
                    "notebook",
                    "Sổ nghiên cứu",
                    ":material/bookmarks:",
                    "Ghi chú cá nhân và trích đoạn đã lưu.",
                    no_paper,
                    lambda: notebook_tool(store, research, articles, selected),
                ),
            ]
        )
        group_label("Nghiên cứu và đồ án", "Prompt · ma trận · đánh giá")
        _render_tiles(
            [
                ToolTile(
                    "prompt_study",
                    "Phòng thử prompt",
                    ":material/science:",
                    "So sánh Zero-shot và Few-shot trên cùng dẫn chứng.",
                    no_paper,
                    lambda: prompt_tool(store, articles, selected, backend),
                    featured=True,
                ),
                ToolTile(
                    "matrix",
                    "Ma trận bằng chứng",
                    ":material/table_chart:",
                    "Đối chiếu nhiều bài, tải bảng CSV.",
                    no_pair,
                    lambda: matrix_tool(store, research, articles, selected),
                ),
                ToolTile(
                    "evaluation",
                    "Đánh giá",
                    ":material/analytics:",
                    "Kết quả truy xuất và trích đoạn.",
                    False,
                    evaluation_tool,
                ),
            ]
        )
    if selected:
        st.caption("Chọn mã trang dưới câu trả lời để xem dẫn chứng tại đây.")
