"""Header, cài đặt API và khung panel."""

from __future__ import annotations

from html import escape

import streamlit as st

from paperlab.provider_base import ProviderError
from paperlab.providers import PROVIDERS, Connection, make_connection
from paperlab.ui.state import activate_provider, error_message

__all__ = ["error_message", "group_label", "header", "section", "settings"]


def section(title: str, subtitle: str = ""):
    note = f'<p>{escape(subtitle)}</p>' if subtitle else ""
    st.html(f'<div class="panel-title"><h2>{escape(title)}</h2>{note}</div>')


def group_label(title: str, subtitle: str = ""):
    note = f'<span>{escape(subtitle)}</span>' if subtitle else ""
    st.html(f'<div class="tool-group"><strong>{escape(title)}</strong>{note}</div>')


@st.dialog("Cài đặt API", width="medium")
def settings(backend: Connection | None):
    active = backend.provider if backend else "local"
    if backend:
        st.success(f"Đang dùng {backend.label} · {backend.model}")
    else:
        st.caption("Đang chạy cục bộ. Bạn có thể bật một dịch vụ AI cho phiên này.")
    choices = {"local": "Chạy cục bộ", **{code: option.label for code, option in PROVIDERS.items()}}
    provider = st.selectbox("Nhà cung cấp", list(choices), index=list(choices).index(active),
                            format_func=choices.__getitem__, key="settings_provider")
    if provider == "local":
        st.caption("PaperLab tìm và trích dẫn trực tiếp từ PDF trên máy.")
        if backend and st.button("Chuyển sang cục bộ", icon=":material/computer:", type="primary"):
            activate_provider(None, "Đã chuyển sang chế độ cục bộ.")
        return

    option = PROVIDERS[provider]
    free = provider == "gemini-free"
    connections = st.session_state.get("api_connections", {})
    saved = connections.get(provider)
    default_model = saved.model if saved else option.default_model()
    configured_key = option.configured_key()
    links = st.columns(3 if free else 2)
    links[0].link_button("Lấy khóa API", option.key_url, icon=":material/key:")
    links[1].link_button("Bảng giá", option.pricing_url, icon=":material/open_in_new:")
    if free:
        links[2].link_button("Xem dự án Google", "https://aistudio.google.com/projects",
                             icon=":material/open_in_new:")
        st.info("Trong Google AI Studio, chọn dự án hiển thị Free Tier, chưa liên kết Cloud Billing, "
                "rồi tạo khóa cho chính dự án đó. Google áp dụng hạn mức theo dự án.")
    else:
        st.caption("Tạo câu trả lời dùng hạn mức và có thể phát sinh phí theo dự án API.")
    if saved or configured_key:
        source = "phiên hiện tại" if saved else "tệp .env"
        st.caption(f"Có khóa từ {source}. Để trống ô khóa để dùng lại.")
    if free:
        model = default_model
        st.text(f"Mô hình · {model}")
    else:
        presets = list(dict.fromkeys([default_model, *option.models, "Mô hình khác"]))
        model = st.selectbox("Mô hình", presets, key=f"settings_model_{provider}")
    with st.form(f"api_config_{provider}", clear_on_submit=True):
        if model == "Mô hình khác":
            model = st.text_input("Mã mô hình", max_chars=200, placeholder=option.models[0])
        key = st.text_input("Khóa API", type="password", max_chars=4096)
        confirmed = not free or st.checkbox("Tôi đã kiểm tra khóa thuộc dự án Free Tier chưa liên kết Cloud Billing.")
        checked = st.form_submit_button("Kiểm tra và bật", icon=":material/link:", type="primary")
    if checked:
        if not confirmed:
            st.warning("Hãy kiểm tra trạng thái dự án Google và đánh dấu xác nhận.")
        else:
            try:
                connection = make_connection(provider, model, key.strip() or (saved.key if saved else configured_key))
                with st.spinner("Đang kiểm tra quyền truy cập mô hình…"):
                    with connection.open() as client:
                        client.check_connection()
            except ProviderError as error:
                st.error(str(error))
            else:
                st.session_state.api_connections = {**connections, provider: connection}
                activate_provider(provider, f"Đã bật {option.label} · {connection.model}.")
    if free:
        st.caption("Kiểm tra mô hình không xác minh được hạng thanh toán của dự án. "
                   "Google có thể dùng dữ liệu gửi qua Free Tier để cải thiện dịch vụ.")
    st.caption("Kiểm tra kết nối chỉ đọc thông tin mô hình. Khóa nhập tại đây giữ trong phiên. "
               "Khi bạn yêu cầu AI trả lời, dịch vụ đã chọn nhận câu hỏi và các đoạn PDF liên quan.")
    if saved and st.button("Quên khóa trong phiên", icon=":material/key_off:"):
        st.session_state.api_connections = {code: item for code, item in connections.items() if code != provider}
        activate_provider(None if provider == active else active, f"Đã quên khóa trong phiên cho {option.label}.")


def header(backend: Connection | None):
    brand, status, config = st.columns([5.4, 2, 1.5], gap="small", vertical_alignment="center")
    with brand:
        st.html(
            '<div class="brand"><div class="brand-mark" aria-hidden="true">PL</div><div>'
            '<h1>PaperLab</h1>'
            '<p>Đọc bài báo khoa học có dẫn chứng · Agentic RAG · ET6472</p></div></div>'
        )
    with status:
        if backend:
            mode, detail, variant = backend.label, backend.model, "ai"
        else:
            mode, detail, variant = "Chạy cục bộ", "MiniLM + BM25", "local"
        st.html(f'<div class="mode-status" data-mode="{variant}" title="{escape(detail)}">'
                f'<span aria-hidden="true"></span><div><b>{escape(mode)}</b><small>{escape(detail)}</small></div></div>')
    with config:
        if st.button("Cài đặt", icon=":material/tune:", key="settings", width="stretch"):
            settings(backend)
