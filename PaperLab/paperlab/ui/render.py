"""Thành phần hiển thị dùng chung: dẫn chứng, trang PDF, bảng và widget chọn bài."""

from __future__ import annotations

from html import escape

import pymupdf
import streamlit as st

from paperlab.domain import Article, Chunk
from paperlab.matrix import MISSING_MATRIX_EVIDENCE, EvidenceMatrix
from paperlab.rag import NO_EVIDENCE, Claim
from paperlab.ui.state import CitedPassage, Operation, clear_citation


def display_pdf(payload: bytes, page: int):
    with pymupdf.open(stream=payload, filetype="pdf") as document:
        pdf_page = document[page - 1]
        scale = min(1.75, 1400 / max(pdf_page.rect.width, pdf_page.rect.height))
        pixmap = pdf_page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    st.image(pixmap.tobytes("png"), caption=f"Trang PDF {page}", width="stretch")


def request_preview(article_id: str, page: int = 1):
    st.session_state.pdf_preview = (article_id, page)


def select_paper(articles: dict[str, Article], label: str, key: str, preferred: str | None = None) -> str:
    options = list(articles)
    if st.session_state.get(key) not in options:
        st.session_state.pop(key, None)
    return st.selectbox(label, options, index=options.index(preferred) if preferred in options else 0,
                        key=key, format_func=lambda article_id: articles[article_id].title)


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


def outcome_header(operation: Operation):
    if operation.notice:
        st.warning(operation.notice, icon=":material/info:")
    if operation.engine:
        st.html(f'<span class="engine-badge">{escape(operation.engine)}</span>')


def claim_html(claim: Claim | None, *, badges: bool = True) -> str:
    if not claim:
        return f'<div class="claim-content claim-empty">{NO_EVIDENCE}</div>'
    references = " ".join(f'<span class="claim-ref">{escape(label)}</span>'
                          for label in dict.fromkeys(ref.source_id for ref in claim.references)) if badges else ""
    return f'<div class="claim-content">{escape(claim.text)} {references}</div>'


def cited_passages(claims: list[Claim | None], sources: dict[str, Chunk]) -> list[CitedPassage]:
    quotes: dict[str, set[str]] = {}
    for claim in claims:
        if claim:
            for ref in claim.references:
                quotes.setdefault(ref.source_id, set()).add(ref.quote)
    return [CitedPassage(label, sources[label], tuple(sorted(excerpts))) for label, excerpts in quotes.items()]


def show_quotes(passage: CitedPassage):
    for excerpt in passage.quotes:
        st.html(f'<blockquote class="source-quote">{escape(excerpt)}</blockquote>')


def show_tool_evidence(store, articles, claims, sources, key):
    passages = cited_passages(claims, sources)
    if not passages:
        return
    st.caption("Dẫn chứng")
    with st.container(horizontal=True, gap="small", key=f"citations_{key}"):
        for passage in passages:
            label, chunk = passage.label, passage.chunk
            paper = articles.get(chunk.article_id)
            with st.popover(f"{label} · trang {chunk.page}", icon=":material/format_quote:",
                            key=f"popover_{key}_{label}"):
                st.text(chunk.title)
                show_quotes(passage)
                if paper:
                    if st.toggle(f"Xem trang PDF {chunk.page}", key=f"inline_{key}_{label}"):
                        display_pdf(store.pdf(paper.id), chunk.page)


def matrix_html(matrix: EvidenceMatrix) -> str:
    headers = "".join(f'<th scope="col">{escape(criterion.label)}</th>' for criterion in matrix.criteria)
    rows = []
    for row in matrix.rows:
        cells = []
        for criterion in matrix.criteria:
            cell = row.cells[criterion.key]
            if not cell:
                cells.append(f'<td class="matrix-missing">{MISSING_MATRIX_EVIDENCE}</td>')
            else:
                cells.append(f'<td><div class="claim-content">{escape(cell.quote)}</div>'
                             f'<span class="claim-ref">PDF {cell.source.page}</span></td>')
        rows.append(f'<tr><th scope="row">{escape(row.article.title)}</th>{"".join(cells)}</tr>')
    return ('<div class="comparison matrix-table" tabindex="0" aria-label="Vùng cuộn ma trận">'
            '<table aria-label="Ma trận bằng chứng">'
            f'<thead><tr><th scope="col">Bài báo</th>{headers}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
