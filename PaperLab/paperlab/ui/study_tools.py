"""Công cụ đồ án: phòng thử prompt Zero-shot/Few-shot và kết quả đánh giá."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from paperlab.config import ROOT
from paperlab.domain import Article, PaperLabError
from paperlab.prompt_study import PromptTrial, prepare_prompt_case, run_prompt_trial
from paperlab.prompts import PROFILES, prompt_instruction
from paperlab.provider_base import system_prompt
from paperlab.providers import Connection
from paperlab.rag import AnswerOutput
from paperlab.store import PaperStore
from paperlab.ui.chrome import group_label
from paperlab.ui.render import claim_html, select_paper, show_tool_evidence
from paperlab.ui.state import PROMPT_TITLES, STOPPING_ERRORS

REPORTS = ROOT / "reports"


def _load_report(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _download_report(label: str, path: Path):
    st.download_button(label, path.read_bytes(), file_name=path.name, mime="application/json",
                       icon=":material/download:", on_click="ignore", type="tertiary")


@st.dialog("Kết quả đánh giá", width="large")
def evaluation_tool():
    local_path = REPORTS / "ket_qua_trich_doan.json"
    if report := _load_report(local_path):
        metrics = report["metrics"]["extractive"]
        negatives = [case for case in report["cases"] if not case["requirements"]]
        abstained = sum(case["extractive"].get("abstained", False) for case in negatives)
        group_label("Hỏi đáp cục bộ", f'{report["case_count"]} câu hỏi trên hai bài báo mẫu')
        columns = st.columns(3)
        columns[0].metric("Bao phủ truy xuất", f'{metrics["evidence_recall"]:.1%}', border=True)
        columns[1].metric("Bao phủ trích đoạn", f'{metrics["citation_anchor_recall"]:.1%}', border=True)
        columns[2].metric("Từ chối khi thiếu đáp án", f"{abstained}/{len(negatives)}", border=True)
        _download_report("Tải kết quả cục bộ", local_path)
    result_path = REPORTS / "ket_qua_truy_xuat.json"
    if report := _load_report(result_path):
        group_label("Cấu hình đối chứng", "Độ bao phủ bằng chứng khi chỉ dùng MiniLM")
        configs = (("baseline", "4 đoạn"), ("wider", "7 đoạn"), ("targeted", "4 + 3 đoạn"))
        for col, (key, label) in zip(st.columns(3), configs, strict=True):
            col.metric(label, f'{report["metrics"][key]["evidence_recall"]:.1%}', border=True)
        st.caption("Truy vấn bổ sung của phép đo đối chứng được soạn trước.")
        _download_report("Tải kết quả đối chứng", result_path)


def render_prompt_trial(store: PaperStore, articles: dict[str, Article], trial: PromptTrial):
    group_label(PROMPT_TITLES[trial.profile])
    if trial.error:
        st.error(trial.error)
        return
    result = trial.result
    if result is None:
        return
    citations, rejected, latency = st.columns(3)
    citations.metric("Dẫn chứng khớp",
                     f"{trial.valid_citations}/{trial.total_citations}" if trial.total_citations else "—", border=True)
    rejected.metric("Nhận định bị loại", trial.rejected_claims, border=True)
    latency.metric("Thời gian", f"{trial.latency_ms / 1000:.2f} s", border=True)
    if not result.claims and not trial.rejected_claims:
        st.info("Mô hình chưa đưa ra nhận định có thể trả lời.")
    for claim in result.claims:
        st.html(claim_html(claim))
    for gap in result.missing:
        st.caption(gap)
    show_tool_evidence(store, articles, result.claims, result.sources, f"prompt_{trial.profile}")


@st.dialog("Phòng thử prompt", width="large")
def prompt_tool(store: PaperStore, articles: dict[str, Article], selected: str, backend: Connection | None):
    st.caption("Hai biến thể dùng chung câu hỏi, đoạn PDF và lược đồ JSON. Few-shot thêm hai ví dụ minh họa.")
    with st.form("prepare_prompt_study"):
        paper = select_paper(articles, "Bài báo thử nghiệm", "prompt_article", selected)
        question = st.text_area("Câu hỏi thử nghiệm", max_chars=1200,
                                placeholder="Ví dụ: Bài báo lấy dữ liệu gốc từ hai nguồn nào?")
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
    group_label("Đầu vào đã chốt", articles[case.article_id].title)
    st.text(case.question)
    with st.expander(f"Ngữ cảnh dùng chung · {len(case.sources)} đoạn PDF", icon=":material/data_object:"):
        st.code(json.dumps(case.payload(), ensure_ascii=False, indent=2), language="json", height=280)
    with st.expander("Chỉ dẫn và lược đồ phản hồi", icon=":material/description:"):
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
                        if trial.error_kind in STOPPING_ERRORS:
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
