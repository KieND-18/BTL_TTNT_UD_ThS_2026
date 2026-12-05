"""Công cụ đọc bài báo và công cụ đồ án."""

from __future__ import annotations

import json
from html import escape

import streamlit as st

from paperlab.config import ROOT
from paperlab.domain import Article, CRITERIA, PaperLabError
from paperlab.matrix import MAX_MATRIX_PAPERS, build_evidence_matrix, export_matrix_csv
from paperlab.prompt_study import PromptTrial, prepare_prompt_case, run_prompt_trial
from paperlab.prompts import PROFILES, prompt_instruction
from paperlab.provider_base import system_prompt
from paperlab.providers import Connection
from paperlab.rag import (
    DEFAULT_TRANSLATE_SECTIONS,
    READING_SECTIONS,
    AnswerOutput,
    TranslationResult,
)
from paperlab.reading import APPLICATION_CHECKLIST, PASS_GROUPS, READING_MODES, SUGGESTIONS_BY_MODE
from paperlab.research import CitationMetadata, ResearchStore
from paperlab.store import PaperStore
from paperlab.ui.chat import choose_corpus
from paperlab.ui.chrome import group_label, section
from paperlab.ui.render import claim_html, matrix_html, show_quotes, show_tool_evidence
from paperlab.ui.sources import display_pdf, request_preview
from paperlab.ui.state import PROMPT_TITLES, CitedPassage, close_citation, run_operation


def select_paper(articles, label, key, preferred=None):
    options = list(articles)
    if st.session_state.get(key) not in options:
        st.session_state.pop(key, None)
    return st.selectbox(label, options, index=options.index(preferred) if preferred in options else 0,
                        key=key, format_func=lambda article_id: articles[article_id].title)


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


@st.dialog("Thông tin trích dẫn", width="large")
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
            normalized_year = year_value.strip()
            if normalized_year and (not normalized_year.isascii() or not normalized_year.isdecimal()):
                raise PaperLabError("Nhập năm bằng chữ số.")
            research.save_metadata(paper, CitationMetadata(
                title=title, authors=tuple(a.strip() for a in authors.splitlines() if a.strip()),
                year=int(normalized_year) if normalized_year else None, venue=venue_value, doi=doi, url=url,
            ))
            st.success("Đã lưu thông tin trích dẫn.")
        except PaperLabError as error:
            st.error(str(error))
    one, all_papers = st.columns(2)
    one.download_button("Tải BibTeX bài này", lambda: research.export_bibtex((paper,)), "bai-bao.bib",
                        mime="application/x-bibtex", icon=":material/download:", on_click="ignore")
    all_papers.download_button("Tải BibTeX thư viện", research.export_bibtex, "thu-vien.bib",
                               mime="application/x-bibtex", icon=":material/download:", on_click="ignore")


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
        st.info("Chưa có ghi chú. Thêm nhận xét hoặc lưu một dẫn chứng khi đọc.")
        return
    st.download_button("Tải ghi chú Markdown", lambda: research.export_notes(article_filter),
                       "so-nghien-cuu.md", mime="text/markdown", icon=":material/download:", on_click="ignore")

    def note_label(note_id):
        note = notes[note_id]
        title = note.article_title[:66]
        context = f"Trang PDF {note.page}" if note.page else "Ghi chú"
        return f"{context} · {title} · {note_id}"

    if st.session_state.get("note_id") not in notes:
        st.session_state.pop("note_id", None)
    note = notes[st.selectbox("Ghi chú đã lưu", list(notes), key="note_id", format_func=note_label)]
    st.text(note.article_title)
    if note.page and note.quote:
        st.caption(f"Trang PDF {note.page}")
        st.html(f'<blockquote class="source-quote">{escape(note.quote)}</blockquote>')
        if st.toggle("Xem trang PDF", key=f"note_page_{note.id}"):
            display_pdf(store.pdf(note.article_id), note.page)
    with st.form(f"edit_note_{note.id}"):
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
    st.text(paper.title)
    st.caption("Chọn mục cần đọc. Có API thì dịch sang tiếng Việt; cục bộ chỉ hiện nguyên văn tiếng Anh.")
    section_keys = [key for key, _ in READING_SECTIONS]
    available = {
        key for key, _ in READING_SECTIONS
        if store.sections(selected, (key,))
    }
    options = [key for key in section_keys if key in available] or section_keys
    defaults = [key for key in DEFAULT_TRANSLATE_SECTIONS if key in options] or options[:1]
    chosen = st.multiselect(
        "Mục cần dịch",
        options,
        default=defaults,
        format_func=dict(READING_SECTIONS).get,
        key=f"translate_sections_{selected}",
        max_selections=6,
    )
    key = ("translate", selected, tuple(chosen))
    label = "Dịch sang tiếng Việt" if backend else "Xem nguyên văn các mục"
    if st.button(label, key="make_translation", type="primary", icon=":material/translate:",
                 disabled=not chosen):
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
    if outcome.notice:
        st.warning(outcome.notice)
    if outcome.engine:
        st.caption(outcome.engine)
    result: TranslationResult = outcome.result
    if not result.translated:
        st.info("Chế độ cục bộ hiện nguyên văn tiếng Anh theo mục. Bật Gemini, OpenAI hoặc Claude trong Cài đặt để dịch sang tiếng Việt.")
    else:
        st.caption(f"Đã dịch {len(result.units)} đoạn · đối chiếu trang PDF gốc bên dưới mỗi đoạn.")
    st.download_button(
        "Tải bản Markdown",
        lambda: translation_markdown(paper.title, result),
        file_name="dich-bai-bao.md",
        mime="text/markdown",
        icon=":material/download:",
        on_click="ignore",
        key="download_translation",
    )
    current = ""
    for unit in result.units:
        if unit.section_label != current:
            current = unit.section_label
            st.html(f'<p class="criterion-title">{escape(current)}</p>')
        with st.container(border=True, key=f"translate_unit_{unit.label}"):
            if unit.translation:
                st.html(f'<div class="translation-vi">{escape(unit.translation)}</div>')
            st.html(
                f'<div class="translation-meta">{escape(unit.label)} · Trang PDF {unit.chunk.page}</div>'
                f'<blockquote class="source-quote translation-en">{escape(unit.original)}</blockquote>'
            )
            st.button(
                f"Mở trang {unit.chunk.page}",
                key=f"translate_page_{unit.label}",
                icon=":material/open_in_new:",
                width="stretch",
                on_click=request_preview,
                args=(selected, unit.chunk.page),
            )


def _render_summary_by_pass(result):
    by_key = {item.criterion: item for item in result.items}
    for _, pass_title, keys in PASS_GROUPS:
        st.html(f'<div class="tool-group"><strong>{escape(pass_title)}</strong></div>')
        for key in keys:
            item = by_key.get(key)
            criterion = next(row for row in CRITERIA if row.key == key)
            with st.container(border=True):
                st.html(f'<p class="criterion-title">{escape(criterion.label)}</p>'
                        f'{claim_html(item.claim if item else None)}')


@st.dialog("Phiếu đọc chuyên môn", width="large")
def summary_tool(store, articles, selected, backend):
    st.text(articles[selected].title)
    st.caption("Lập phiếu theo 3 lượt: định hướng → kỹ thuật và bằng chứng → điều kiện áp dụng.")
    with st.expander("Checklist trước khi mang sang hệ thống thật", expanded=False):
        for question in APPLICATION_CHECKLIST:
            st.markdown(f"- {question}")
    key = ("summary", selected)
    if st.button("Lập phiếu đọc", key="make_summary", type="primary", icon=":material/notes:"):
        outcome = run_operation(store, backend, lambda rag: rag.summarize(selected), "Đang lập phiếu đọc…")
        if outcome:
            st.session_state.studio_results[key] = outcome
    if outcome := st.session_state.studio_results.get(key):
        if outcome.notice:
            st.warning(outcome.notice)
        if outcome.engine:
            st.caption(outcome.engine)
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
    if outcome.notice:
        st.warning(outcome.notice)
    if outcome.engine:
        st.caption(outcome.engine)
    result = outcome.result
    columns = "<th>Tiêu chí</th>" + "".join(f"<th>{escape(articles[paper].title)}</th>" for paper in (a, b))
    if outcome.generated:
        columns += "<th>Đối chiếu</th>"
    rows = []
    claims = []
    for criterion, item in zip(CRITERIA, result.items, strict=True):
        cells = [item.a, item.b, item.difference] if outcome.generated else [item.a, item.b]
        claims.extend(cells)
        rows.append(f'<tr><th scope="row">{criterion.label}</th>'
                    + "".join(f"<td>{claim_html(cell)}</td>" for cell in cells) + "</tr>")
    st.html(f'<div class="comparison"><table aria-label="Bảng so sánh hai bài báo">'
            f'<thead><tr>{columns}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
    show_tool_evidence(store, articles, claims, result.sources, "compare")


@st.dialog("Kết quả đánh giá", width="large")
def evaluation_tool():
    local_path = ROOT / "reports" / "ket_qua_trich_doan.json"
    if local_path.is_file():
        report = json.loads(local_path.read_text(encoding="utf-8"))
        metrics = report["metrics"]["extractive"]
        negatives = [case for case in report["cases"] if not case["requirements"]]
        abstained = sum(case["extractive"].get("abstained", False) for case in negatives)
        section("Hỏi đáp cục bộ", f'{report["case_count"]} câu hỏi trên hai bài báo mẫu')
        columns = st.columns(3)
        columns[0].metric("Bao phủ truy xuất", f'{metrics["evidence_recall"]:.1%}')
        columns[1].metric("Bao phủ trích đoạn", f'{metrics["citation_anchor_recall"]:.1%}')
        columns[2].metric("Từ chối khi thiếu đáp án", f"{abstained}/{len(negatives)}")
        st.download_button("Tải kết quả cục bộ", local_path.read_bytes(), file_name=local_path.name,
                           mime="application/json", icon=":material/download:", on_click="ignore")
    result_path = ROOT / "reports" / "ket_qua_truy_xuat.json"
    if result_path.is_file():
        report = json.loads(result_path.read_text(encoding="utf-8"))
        section("Cấu hình đối chứng")
        configs = (("baseline", "4 đoạn"), ("wider", "7 đoạn"), ("targeted", "4 + 3 đoạn"))
        for col, (key, label) in zip(st.columns(3), configs, strict=True):
            col.metric(label, f'{report["metrics"][key]["evidence_recall"]:.1%}')
        st.caption("Truy vấn bổ sung của phép đo đối chứng được soạn trước.")
        st.download_button("Tải kết quả đối chứng", result_path.read_bytes(), file_name=result_path.name,
                           mime="application/json", icon=":material/download:", on_click="ignore")


def render_prompt_trial(store: PaperStore, articles: dict[str, Article], trial: PromptTrial):
    section(PROMPT_TITLES[trial.profile])
    if trial.error:
        st.error(trial.error)
        return
    result = trial.result
    if result is None:
        return
    citation_count = f"{trial.valid_citations}/{trial.total_citations}" if trial.total_citations else "—"
    st.caption(f"Dẫn chứng khớp nguồn {citation_count} · {trial.rejected_claims} nhận định bị loại · "
               f"{trial.latency_ms / 1000:.2f} giây")
    if not result.claims and not trial.rejected_claims:
        st.info("Mô hình chưa đưa ra nhận định có thể trả lời.")
    for claim in result.claims:
        st.html(claim_html(claim))
    for gap in result.missing:
        st.text(gap)
    show_tool_evidence(store, articles, result.claims, result.sources, f"prompt_{trial.profile}")


@st.dialog("Phòng thử prompt", width="large")
def prompt_tool(store: PaperStore, articles: dict[str, Article], selected: str, backend: Connection | None):
    st.caption("Hai biến thể dùng chung câu hỏi, đoạn PDF và lược đồ JSON. Few-shot thêm hai ví dụ minh họa.")
    with st.form("prepare_prompt_study"):
        paper = select_paper(articles, "Bài báo thử nghiệm", "prompt_article", selected)
        question = st.text_area("Câu hỏi thử nghiệm", max_chars=1200,
                                placeholder="Ví dụ Bài báo lấy dữ liệu gốc từ hai nguồn nào?")
        prepare = st.form_submit_button("Chuẩn bị ngữ cảnh", type="primary", icon=":material/science:")
    if prepare:
        st.session_state.pop("prompt_case", None)
        st.session_state.pop("prompt_trials", None)
        try:
            st.session_state.prompt_case = prepare_prompt_case(store, paper, question)
        except PaperLabError as error:
            st.error(str(error))
    case = st.session_state.get("prompt_case")
    if not case or case.article_id not in articles:
        return
    section("Đầu vào đã chốt", articles[case.article_id].title)
    st.text(case.question)
    with st.expander(f"Ngữ cảnh dùng chung · {len(case.sources)} đoạn PDF"):
        st.code(json.dumps(case.payload(), ensure_ascii=False, indent=2), language="json", height=280)
    with st.expander("Chỉ dẫn và lược đồ phản hồi"):
        zero, few, schema = st.tabs(["Zero-shot", "Few-shot", "JSON schema"])
        for tab, profile in zip((zero, few), PROFILES, strict=True):
            tab.code(system_prompt(prompt_instruction(profile)), language=None, height=330)
        schema.code(json.dumps(AnswerOutput.model_json_schema(), ensure_ascii=False, indent=2),
                    language="json", height=330)
    if backend:
        st.caption(f"Mỗi phép so sánh dùng tối đa hai lượt tạo câu trả lời trên {backend.label} · {backend.model}.")
    else:
        st.caption("Bật một nhà cung cấp trong Cài đặt để chạy hai prompt. Bạn có thể xem ngữ cảnh và chỉ dẫn ngay.")
    if st.button("Chạy so sánh", disabled=not backend, icon=":material/play_arrow:") and backend:
        st.session_state.pop("prompt_trials", None)
        try:
            with st.spinner("Đang chạy hai biến thể trên cùng ngữ cảnh…"):
                with backend.open() as client:
                    results = []
                    for profile in PROFILES:
                        trial = run_prompt_trial(client, case, profile)
                        results.append(trial)
                        if trial.error_kind in {"auth", "model", "quota", "billing"}:
                            break
                st.session_state.prompt_trials = (f"{backend.label} · {backend.model}", results)
        except PaperLabError as error:
            st.error(str(error))
    if trials := st.session_state.get("prompt_trials"):
        model, results = trials
        st.caption(f"Kết quả trên {model} · Dẫn chứng hợp lệ được đo bằng độ khớp mã và đoạn trích.")
        for column, trial in zip(st.columns(len(results)), results, strict=True):
            with column:
                render_prompt_trial(store, articles, trial)
        if len(results) < len(PROFILES):
            st.info("Phép so sánh dừng vì dịch vụ báo lỗi quyền truy cập, mô hình, thanh toán hoặc hạn mức.")


def citation_panel(research: ResearchStore, passage: CitedPassage, article: Article):
    section("Dẫn chứng", "Đối chiếu trích đoạn với trang PDF gốc")
    st.button("Về hỏi đáp", icon=":material/arrow_back:", type="tertiary", on_click=close_citation)
    chunk = passage.chunk
    st.html(f'<div class="citation-source"><span>{escape(passage.label)} · Trang PDF {chunk.page}/{article.pages}</span>'
            f'<h3>{escape(article.title)}</h3></div>')
    show_quotes(passage)
    st.button(f"Mở trang PDF {chunk.page}", icon=":material/open_in_new:", type="primary", width="stretch",
              key="citation_open_page", on_click=request_preview, args=(article.id, chunk.page))
    save_evidence_form(research, passage, f"chat_{chunk.id}_{passage.label}")
    with st.expander("Đọc thêm ngữ cảnh"):
        st.html(f'<div class="source-context">{escape(chunk.text)}</div>')


def _tool_tile(tile_key: str, button_key: str, label: str, icon: str, caption: str, *, disabled: bool, action):
    with st.container(key=tile_key, border=True):
        if st.button(label, icon=icon, key=button_key, disabled=disabled, width="stretch"):
            action()
        st.caption(caption)


def tools_panel(store, research, articles, selected, backend):
    passage = st.session_state.get("reading_citation")
    if passage and passage.chunk.article_id in articles:
        citation_panel(research, passage, articles[passage.chunk.article_id])
        return
    section("Công cụ", "Đọc nhanh và đối chiếu bằng chứng")
    with st.container(key="studio_cards"):
        group_label("Đọc bài báo", "Phiếu đọc 3 lượt, dịch, so sánh và ghi chú")
        _tool_tile("tile_translate", "open_translate", "Dịch bài báo", ":material/translate:",
                   "Dịch Anh → Việt theo mục, kèm trang PDF gốc.", disabled=not selected,
                   action=lambda: translate_tool(store, articles, selected, backend))
        _tool_tile("tile_summary", "open_summary", "Phiếu đọc", ":material/notes:",
                   "Định hướng → kỹ thuật → điều kiện áp dụng.", disabled=not selected,
                   action=lambda: summary_tool(store, articles, selected, backend))
        _tool_tile("tile_compare", "open_compare", "So sánh", ":material/compare_arrows:",
                   "Đối chiếu hai bài theo cùng tiêu chí.", disabled=len(articles) < 2,
                   action=lambda: compare_tool(store, articles, selected, backend))
        _tool_tile("tile_notebook", "open_notebook", "Sổ nghiên cứu", ":material/bookmarks:",
                   "Ghi chú cá nhân và trích đoạn đã lưu.", disabled=not selected,
                   action=lambda: notebook_tool(store, research, articles, selected))

        group_label("Đồ án", "Prompt, ma trận bằng chứng và đánh giá")
        _tool_tile("tile_prompt", "open_prompt_study", "Phòng thử prompt", ":material/science:",
                   "So sánh Zero-shot và Few-shot trên cùng dẫn chứng.", disabled=not selected,
                   action=lambda: prompt_tool(store, articles, selected, backend))
        _tool_tile("tile_matrix", "open_matrix", "Ma trận bằng chứng", ":material/table_chart:",
                   "Đối chiếu nhiều bài, tải bảng CSV.", disabled=len(articles) < 2,
                   action=lambda: matrix_tool(store, research, articles, selected))
        _tool_tile("tile_evaluation", "open_evaluation", "Đánh giá", ":material/analytics:",
                   "Kết quả truy xuất và trích đoạn.", disabled=False,
                   action=evaluation_tool)
    if selected:
        st.caption("Chọn mã trang dưới câu trả lời để đọc dẫn chứng tại đây.")
