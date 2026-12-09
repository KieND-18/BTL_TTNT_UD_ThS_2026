"""Panel tài liệu: thêm PDF, lập chỉ mục, chọn/tìm/gỡ bài, mở PDF, BibTeX."""

from __future__ import annotations

from html import escape

import streamlit as st

from paperlab.domain import Article
from paperlab.local import fold
from paperlab.research import ResearchStore
from paperlab.store import PaperStore
from paperlab.ui.chrome import empty_state, section
from paperlab.ui.render import display_pdf, request_preview
from paperlab.ui.research_tools import bibliography_tool
from paperlab.ui.state import error_message, select_article


@st.dialog("Trang PDF gốc", width="large")
def preview(store: PaperStore, article: Article, page_number: int = 1):
    st.text(article.title)
    try:
        payload = store.pdf(article.id)
        page = st.number_input(
            "Trang PDF",
            min_value=1,
            max_value=article.pages,
            value=page_number,
            step=1,
            key=f"preview_{article.id}_{page_number}",
        )
        display_pdf(payload, int(page))
        st.download_button(
            "Tải PDF gốc",
            payload,
            file_name=article.filename,
            mime="application/pdf",
            icon=":material/download:",
            on_click="ignore",
        )
    except Exception as error:
        st.error(error_message(error))


@st.dialog("Thêm PDF", width="large")
def add_sources(store: PaperStore):
    st.caption("PDF có lớp văn bản · tối đa 35 MB và 250 trang mỗi tệp.")
    version = st.session_state.get("upload_version", 0)
    uploads = st.file_uploader(
        "Chọn các tệp PDF",
        type=["pdf"],
        accept_multiple_files=True,
        key=f"uploads_{version}",
    )
    left, right = st.columns(2)
    if left.button(
        "Lập chỉ mục",
        key="index_pdfs",
        type="primary",
        icon=":material/upload_file:",
        width="stretch",
        disabled=not uploads,
    ):
        added = []
        errors = []
        skipped = 0
        with st.spinner("Đang đọc và lập chỉ mục PDF…"):
            for uploaded in uploads:
                try:
                    article, created = store.ingest(uploaded.name, uploaded.getvalue())
                    if created:
                        added.append(article)
                    else:
                        skipped += 1
                except Exception as error:
                    errors.append((uploaded.name, error_message(error)))
        st.session_state.upload_version = version + 1
        if added:
            st.session_state.pending_source = added[0].id
        st.session_state.flash = f"Đã thêm {len(added)} bài mới. {skipped} tệp đã có trong thư viện."
        st.session_state.upload_failures = errors
        st.rerun()
    if right.button(
        "Thêm 10 bài SemCom",
        key="load_demo",
        icon=":material/library_add:",
        width="stretch",
        help="Truyền thông ngữ nghĩa + ứng dụng y sinh / thiết bị đeo theo dõi sức khỏe",
    ):
        try:
            with st.spinner("Đang lập chỉ mục bộ SemCom (khoảng vài phút lần đầu)…"):
                papers = store.load_demo()
            preferred = papers.get("deepsc") or next(iter(papers.values()))
            st.session_state.pending_source = preferred.id
            st.session_state.flash = f"Đã thêm {len(papers)} bài SemCom vào thư viện."
            st.rerun()
        except Exception as error:
            st.error(error_message(error))


def source_panel(store: PaperStore, research: ResearchStore, articles: dict[str, Article], selected: str | None):
    section("Tài liệu", "Thêm · lập chỉ mục · chọn · mở PDF · BibTeX")
    if st.button("Thêm PDF", icon=":material/add:", key="add_pdf", width="stretch"):
        add_sources(store)
    if not articles:
        empty_state("Thư viện trống. Thêm PDF hoặc bộ 10 bài SemCom (y sinh / thiết bị đeo).", mark="doc")
        return
    search = st.text_input(
        "Tìm bài",
        placeholder="Tìm theo tiêu đề hoặc tên tệp…",
        label_visibility="collapsed",
        key="source_search",
    )
    term = " ".join(fold(search).split())
    visible = [paper for paper in articles.values() if term in fold(f"{paper.title} {paper.filename}")]
    if not visible:
        st.info("Không có bài báo khớp với tìm kiếm.")
        st.button(
            "Xóa tìm kiếm",
            type="tertiary",
            on_click=st.session_state.update,
            kwargs={"source_search": ""},
        )
    with st.container(key="source_list", height=330 if len(visible) > 3 else "content", border=False):
        for paper in visible:
            active = paper.id == selected
            with st.container(border=True, key=f"file_{paper.id}"):
                st.button(
                    paper.title,
                    icon=":material/description:",
                    key=f"pick_{paper.id}",
                    type="primary" if active else "secondary",
                    width="stretch",
                    on_click=select_article,
                    args=(paper.id,),
                )
                count = (
                    f"{paper.text_pages}/{paper.pages} trang có chữ"
                    if paper.text_pages < paper.pages
                    else f"{paper.pages} trang"
                )
                st.html(
                    f'<p class="file-meta"><span>{escape(count)}</span>'
                    f"<span>{paper.chunks} đoạn</span></p>"
                )
    if selected:
        st.button(
            "Mở trang PDF gốc",
            icon=":material/visibility:",
            key="view_active",
            width="stretch",
            on_click=request_preview,
            args=(selected,),
        )
        if st.button(
            "Thông tin trích dẫn / BibTeX",
            icon=":material/format_quote:",
            key="edit_citation",
            width="stretch",
        ):
            bibliography_tool(research, articles, selected)
        with st.popover("Gỡ bài khỏi thư viện", icon=":material/delete:", width="stretch"):
            st.caption("Gỡ PDF cũng xóa ghi chú và thông tin trích dẫn của bài này.")
            confirmed = st.checkbox("Xác nhận gỡ bài và dữ liệu liên quan", key=f"confirm_{selected}")
            if st.button("Gỡ bài", disabled=not confirmed, icon=":material/delete:", key=f"remove_{selected}"):
                try:
                    store.delete(selected)
                    st.session_state.history = {
                        key: turns
                        for key, turns in st.session_state.history.items()
                        if selected not in (key if isinstance(key, tuple) else (key,))
                    }
                    st.session_state.pop("reading_citation", None)
                    st.session_state.studio_results = {
                        key: value
                        for key, value in st.session_state.studio_results.items()
                        if selected not in key
                    }
                    st.session_state.flash = "Đã gỡ bài báo."
                    st.rerun()
                except Exception as error:
                    st.error(error_message(error))
