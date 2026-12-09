"""Công cụ đọc bài báo: dịch theo mục, phiếu đọc 3 lượt và so sánh hai bài."""

from __future__ import annotations

from html import escape

import streamlit as st

from paperlab.domain import CRITERIA
from paperlab.rag import DEFAULT_TRANSLATE_SECTIONS, READING_SECTIONS, TranslationResult
from paperlab.reading import APPLICATION_CHECKLIST, PASS_GROUPS, READING_MODES, SUGGESTIONS_BY_MODE
from paperlab.ui.chrome import group_label
from paperlab.ui.render import claim_html, outcome_header, request_preview, select_paper, show_tool_evidence
from paperlab.ui.state import run_operation

CRITERIA_BY_KEY = {criterion.key: criterion for criterion in CRITERIA}


def translation_markdown(title: str, result: TranslationResult) -> str:
    lines = [f"# {title}", "", f"_Dịch Anh → Việt · {len(result.units)} đoạn_", ""]
    current = ""
    for unit in result.units:
        if unit.section_label != current:
            current = unit.section_label
            lines.extend([f"## {current}", ""])
        body = unit.translation or unit.original
        lines.extend([body, "", f"> EN · {unit.label} · trang {unit.chunk.page}", "", unit.original, ""])
    return "\n".join(lines).strip() + "\n"


@st.dialog("Dịch bài báo", width="large")
def translate_tool(store, articles, selected, backend):
    paper = articles[selected]
    st.html(f'<p class="criterion-title">{escape(paper.title)}</p>')
    st.caption("Chọn mục cần đọc. Có API thì dịch sang tiếng Việt; cục bộ chỉ hiện nguyên văn tiếng Anh.")
    section_keys = [key for key, _ in READING_SECTIONS]
    options = [key for key in section_keys if store.sections(selected, (key,))]
    if not options:
        st.warning(
            "Bài này chưa tách được mục đọc được để dịch. Hãy nạp lại PDF (Tài liệu → Nạp demo) sau khi cập nhật PaperLab.",
            icon=":material/warning:",
        )
        return
    defaults = [key for key in DEFAULT_TRANSLATE_SECTIONS if key in options] or options[:1]
    chosen = st.multiselect("Mục cần dịch", options, default=defaults, format_func=dict(READING_SECTIONS).get,
                            key=f"translate_sections_{selected}", max_selections=6)
    key = ("translate", selected, tuple(chosen))
    label = "Dịch sang tiếng Việt" if backend else "Xem nguyên văn các mục"
    if st.button(label, key="make_translation", type="primary", icon=":material/translate:", disabled=not chosen):
        outcome = run_operation(
            store, backend,
            lambda rag: rag.translate(selected, tuple(chosen)),
            "Đang dịch bài báo…" if backend else "Đang lấy đoạn nguyên văn…",
        )
        if outcome:
            st.session_state.studio_results[key] = outcome
            st.session_state.studio_results[("translate", selected)] = outcome
    outcome = st.session_state.studio_results.get(key) or st.session_state.studio_results.get(("translate", selected))
    if not outcome:
        return
    outcome_header(outcome)
    result: TranslationResult = outcome.result
    if not result.translated:
        st.info("Chế độ cục bộ hiện nguyên văn tiếng Anh theo mục. "
                "Bật Gemini, OpenAI hoặc Claude trong Cài đặt để dịch sang tiếng Việt.", icon=":material/translate:")
    else:
        st.caption(f"Đã dịch {len(result.units)} đoạn · đối chiếu trang PDF gốc bên dưới mỗi đoạn.")
    st.download_button("Tải bản Markdown", lambda: translation_markdown(paper.title, result),
                       file_name="dich-bai-bao.md", mime="text/markdown", icon=":material/download:",
                       on_click="ignore", key="download_translation")
    current = ""
    for unit in result.units:
        if unit.section_label != current:
            current = unit.section_label
            group_label(current)
        with st.container(border=True, key=f"translate_unit_{unit.label}"):
            if unit.translation:
                st.html(f'<div class="translation-vi">{escape(unit.translation)}</div>')
            st.html(
                f'<div class="translation-meta">{escape(unit.label)} · Trang PDF {unit.chunk.page}</div>'
                f'<blockquote class="source-quote translation-en">{escape(unit.original)}</blockquote>'
            )
            st.button(f"Mở trang {unit.chunk.page}", key=f"translate_page_{unit.label}",
                      icon=":material/open_in_new:", type="tertiary",
                      on_click=request_preview, args=(selected, unit.chunk.page))


def _render_summary_by_pass(result):
    by_key = {item.criterion: item for item in result.items}
    for _, pass_title, keys in PASS_GROUPS:
        group_label(pass_title)
        for key in keys:
            item = by_key.get(key)
            with st.container(border=True):
                st.html(f'<p class="criterion-title">{escape(CRITERIA_BY_KEY[key].label)}</p>'
                        f'{claim_html(item.claim if item else None)}')


@st.dialog("Phiếu đọc chuyên môn", width="large")
def summary_tool(store, articles, selected, backend):
    st.html(f'<p class="criterion-title">{escape(articles[selected].title)}</p>')
    st.caption("Lập phiếu theo 3 lượt: định hướng → kỹ thuật và bằng chứng → điều kiện áp dụng.")
    with st.expander("Checklist trước khi mang sang hệ thống thật", icon=":material/checklist:"):
        for question in APPLICATION_CHECKLIST:
            st.markdown(f"- {question}")
    key = ("summary", selected)
    if st.button("Lập phiếu đọc", key="make_summary", type="primary", icon=":material/notes:"):
        outcome = run_operation(store, backend, lambda rag: rag.summarize(selected), "Đang lập phiếu đọc…")
        if outcome:
            st.session_state.studio_results[key] = outcome
    if outcome := st.session_state.studio_results.get(key):
        outcome_header(outcome)
        result = outcome.result
        _render_summary_by_pass(result)
        show_tool_evidence(store, articles, [item.claim for item in result.items], result.sources, "summary")
    st.caption("Tiếp tục đào sâu bằng câu hỏi theo từng lượt ở vùng Hỏi đáp.")
    for mode, prompts in SUGGESTIONS_BY_MODE.items():
        with st.expander(f"Câu hỏi gợi ý · {READING_MODES[mode]}"):
            for prompt in prompts:
                st.text(prompt)


@st.dialog("So sánh hai bài báo", width="large")
def compare_tool(store, articles, selected, backend):
    a = select_paper(articles, "Bài báo A", "compare_a", selected)
    b = select_paper({key: paper for key, paper in articles.items() if key != a}, "Bài báo B", "compare_b")
    key = ("compare", a, b)
    if st.button("So sánh", key="make_comparison", type="primary", icon=":material/compare_arrows:"):
        outcome = run_operation(store, backend, lambda rag: rag.compare(a, b), "Đang đối chiếu nguồn…")
        if outcome:
            st.session_state.studio_results[key] = outcome
    if not (outcome := st.session_state.studio_results.get(key)):
        return
    outcome_header(outcome)
    result = outcome.result
    columns = "<th>Tiêu chí</th>" + "".join(f"<th>{escape(articles[paper].title)}</th>" for paper in (a, b))
    if outcome.generated:
        columns += "<th>Đối chiếu</th>"
    rows = []
    claims = []
    for criterion, item in zip(CRITERIA, result.items, strict=True):
        cells = [item.a, item.b, item.difference] if outcome.generated else [item.a, item.b]
        claims.extend(cells)
        rows.append(f'<tr><th scope="row">{escape(criterion.label)}</th>'
                    + "".join(f"<td>{claim_html(cell)}</td>" for cell in cells) + "</tr>")
    st.html(f'<div class="comparison"><table aria-label="Bảng so sánh hai bài báo">'
            f'<thead><tr>{columns}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
    show_tool_evidence(store, articles, claims, result.sources, "compare")
