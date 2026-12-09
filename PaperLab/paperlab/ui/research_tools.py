"""Công cụ nghiên cứu: lưu dẫn chứng, thông tin trích dẫn, sổ nghiên cứu và ma trận bằng chứng."""

from __future__ import annotations

from html import escape

import streamlit as st

from paperlab.domain import Article, PaperLabError
from paperlab.matrix import MAX_MATRIX_PAPERS, build_evidence_matrix, export_matrix_csv
from paperlab.research import CitationMetadata, ResearchStore
from paperlab.store import PaperStore
from paperlab.ui.render import choose_corpus, display_pdf, matrix_html, select_paper, show_quotes
from paperlab.ui.state import CitedPassage


def save_evidence_form(research: ResearchStore, passage: CitedPassage, key: str):
    with st.popover("Lưu dẫn chứng", icon=":material/bookmark_add:", width="stretch", key=f"save_popover_{key}"):
        with st.form(f"note_from_{key}", clear_on_submit=True):
            quote = passage.quotes[0]
            if len(passage.quotes) > 1:
                quote = st.selectbox("Đoạn trích", passage.quotes)
            annotation = st.text_area("Nhận xét cá nhân", placeholder="Ghi cách bạn sẽ dùng dẫn chứng này.",
                                      max_chars=4000)
            saved = st.form_submit_button("Lưu vào sổ nghiên cứu", icon=":material/bookmark:", type="primary")
        if saved:
            try:
                note = research.add_note(passage.chunk.article_id, chunk_id=passage.chunk.id,
                                         quote=quote, annotation=annotation)
                if annotation.strip() and annotation.strip() != note.annotation:
                    st.info("Dẫn chứng đã có trong sổ. Mở ghi chú đã lưu để cập nhật nhận xét.")
                else:
                    st.success("Đã lưu dẫn chứng kèm trang PDF.")
            except PaperLabError as error:
                st.error(str(error))


def _parse_year(value: str) -> int | None:
    value = value.strip()
    if not value:
        return None
    if not value.isascii() or not value.isdecimal():
        raise PaperLabError("Nhập năm bằng chữ số.")
    return int(value)


@st.dialog("Thông tin trích dẫn / BibTeX", width="large")
def bibliography_tool(research: ResearchStore, articles: dict[str, Article], selected: str):
    paper = select_paper(articles, "Bài báo", "metadata_paper", selected)
    metadata = research.get_metadata(paper)
    with st.form(f"metadata_{paper}"):
        title = st.text_input("Tiêu đề", value=metadata.title)
        authors = st.text_area("Tác giả", value="\n".join(metadata.authors), help="Một tác giả mỗi dòng.")
        year, venue = st.columns([1, 2])
        year_value = year.text_input("Năm", value=str(metadata.year or ""), placeholder="Ví dụ 2020", max_chars=4)
        venue_value = venue.text_input("Hội nghị hoặc tạp chí", value=metadata.venue)
        doi = st.text_input("DOI", value=metadata.doi)
        url = st.text_input("URL bài báo", value=metadata.url)
        saved = st.form_submit_button("Lưu thông tin", type="primary", icon=":material/save:")
    if saved:
        try:
            research.save_metadata(paper, CitationMetadata(
                title=title, authors=tuple(a.strip() for a in authors.splitlines() if a.strip()),
                year=_parse_year(year_value), venue=venue_value, doi=doi, url=url,
            ))
            st.success("Đã lưu thông tin trích dẫn.")
        except PaperLabError as error:
            st.error(str(error))
    one, all_papers = st.columns(2)
    one.download_button("Tải BibTeX bài này", lambda: research.export_bibtex((paper,)), "bai-bao.bib",
                        mime="application/x-bibtex", icon=":material/download:", on_click="ignore", width="stretch")
    all_papers.download_button("Tải BibTeX thư viện", research.export_bibtex, "thu-vien.bib",
                               mime="application/x-bibtex", icon=":material/download:", on_click="ignore",
                               width="stretch")


@st.dialog("Sổ nghiên cứu", width="large")
def notebook_tool(store: PaperStore, research: ResearchStore, articles: dict[str, Article], selected: str):
    with st.expander("Ghi chú mới", icon=":material/edit_note:"):
        target = select_paper(articles, "Bài báo của ghi chú", "new_note_article", selected)
        with st.form("new_note", clear_on_submit=True):
            text = st.text_area("Nhận xét cá nhân", max_chars=4000)
            if st.form_submit_button("Thêm ghi chú", icon=":material/add:", type="primary"):
                try:
                    research.add_note(target, annotation=text)
                    st.success("Đã thêm ghi chú.")
                except PaperLabError as error:
                    st.error(str(error))
    options = [None, *articles]
    if st.session_state.get("notes_filter") not in options:
        st.session_state.pop("notes_filter", None)
    article_filter = st.selectbox("Lọc theo bài", options, key="notes_filter",
                                  format_func=lambda article_id: articles[article_id].title if article_id else "Tất cả bài")
    notes = {note.id: note for note in research.list_notes(article_filter)}
    if not notes:
        st.info("Chưa có ghi chú. Thêm nhận xét hoặc lưu một dẫn chứng khi đọc.", icon=":material/bookmarks:")
        return
    st.download_button("Tải ghi chú Markdown", lambda: research.export_notes(article_filter),
                       "so-nghien-cuu.md", mime="text/markdown", icon=":material/download:", on_click="ignore")

    def note_label(note_id):
        note = notes[note_id]
        context = f"Trang PDF {note.page}" if note.page else "Ghi chú"
        return f"{context} · {note.article_title[:66]} · {note_id}"

    if st.session_state.get("note_id") not in notes:
        st.session_state.pop("note_id", None)
    note = notes[st.selectbox(f"Ghi chú đã lưu ({len(notes)})", list(notes), key="note_id", format_func=note_label)]
    with st.container(border=True):
        st.html(f'<p class="criterion-title">{escape(note.article_title)}</p>')
        if note.page and note.quote:
            st.caption(f"Trang PDF {note.page}")
            st.html(f'<blockquote class="source-quote">{escape(note.quote)}</blockquote>')
            if st.toggle("Xem trang PDF", key=f"note_page_{note.id}"):
                display_pdf(store.pdf(note.article_id), note.page)
        with st.form(f"edit_note_{note.id}", border=False):
            annotation = st.text_area("Nhận xét cá nhân", value=note.annotation, max_chars=4000)
            if st.form_submit_button("Lưu nhận xét", icon=":material/save:"):
                try:
                    research.update_note(note.id, annotation)
                    st.success("Đã cập nhật ghi chú.")
                except PaperLabError as error:
                    st.error(str(error))
    with st.popover("Xóa ghi chú", icon=":material/delete:"):
        confirm = st.checkbox("Xác nhận xóa ghi chú", key=f"confirm_note_{note.id}")
        if st.button("Xóa ghi chú này", key=f"delete_note_{note.id}", disabled=not confirm):
            try:
                research.delete_note(note.id)
                st.rerun(scope="fragment")
            except PaperLabError as error:
                st.error(str(error))


@st.dialog("Ma trận bằng chứng", width="large")
def matrix_tool(store: PaperStore, research: ResearchStore, articles: dict[str, Article], selected: str):
    st.caption("Đối chiếu trích đoạn theo tiêu chí. Kiểm tra dữ liệu và giao thức trước khi so sánh các chỉ số.")
    chosen = choose_corpus(articles, selected, MAX_MATRIX_PAPERS, "Bài báo đưa vào ma trận", "matrix_corpus")
    key = ("matrix", *chosen)
    if st.button("Lập ma trận", icon=":material/table_chart:", type="primary", disabled=len(chosen) < 2):
        try:
            with st.spinner("Đang tìm trích đoạn cho từng tiêu chí…"):
                st.session_state.studio_results[key] = build_evidence_matrix(store, chosen)
        except PaperLabError as error:
            st.error(str(error))
    if not (matrix := st.session_state.studio_results.get(key)):
        return
    st.caption("Cuộn ngang để xem các tiêu chí còn lại.")
    st.html(matrix_html(matrix))
    st.download_button("Tải ma trận CSV", export_matrix_csv(matrix), "ma-tran-bang-chung.csv",
                       mime="text/csv", icon=":material/download:", on_click="ignore")
    with st.expander("Đọc trang nguồn hoặc lưu dẫn chứng", icon=":material/find_in_page:"):
        available = [(row, criterion) for row in matrix.rows for criterion in matrix.criteria
                     if row.cells[criterion.key] is not None]
        if not available:
            st.caption("Chưa có ô nào có trích đoạn.")
            return
        position = st.selectbox("Ô trong ma trận", range(len(available)),
                                format_func=lambda i: f"{available[i][1].label} · {available[i][0].article.title}")
        row, criterion = available[position]
        cell = row.cells[criterion.key]
        passage = CitedPassage(criterion.label, cell.source, (cell.quote,))
        show_quotes(passage)
        if st.toggle(f"Xem trang PDF {cell.source.page}", key=f"matrix_page_{row.article.id}_{criterion.key}"):
            display_pdf(store.pdf(row.article.id), cell.source.page)
        save_evidence_form(research, passage, f"matrix_{row.article.id}_{criterion.key}")
