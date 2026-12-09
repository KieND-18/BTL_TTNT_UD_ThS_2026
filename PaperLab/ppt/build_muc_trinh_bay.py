"""Sinh slide mục trình bày PaperLab từ template HUST."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "HUST_PPT_template_2022_Blue_16x9.pptx"
OUT = ROOT / "PaperLab_ET6472_Muc_trinh_bay.pptx"


def clear_slides(prs: Presentation) -> None:
    sld_id_lst = prs.slides._sldIdLst
    for sld_id in list(sld_id_lst):
        r_id = sld_id.get(qn("r:id"))
        if r_id:
            prs.part.drop_rel(r_id)
        sld_id_lst.remove(sld_id)


def set_runs(paragraph, text: str, *, size: int = 20, bold: bool = False) -> None:
    paragraph.clear()
    run = paragraph.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = "Calibri"


def fill_text_frame(tf, lines: list[str], *, size: int = 20) -> None:
    tf.clear()
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        level = 0
        text = line
        if line.startswith("  - "):
            level = 1
            text = line[4:]
        elif line.startswith("- "):
            text = line[2:]
        p.level = level
        set_runs(p, text, size=size - (2 if level else 0))


def first_placeholder(slide, prefer=("Title", "Content", "Text", "Chart", "Picture", "Table")):
    by_name = {}
    for shape in slide.shapes:
        if not shape.is_placeholder:
            continue
        by_name[shape.name] = shape
    for key in prefer:
        for name, shape in by_name.items():
            if key.lower() in name.lower() and shape.has_text_frame:
                return shape
    for shape in slide.shapes:
        if shape.has_text_frame:
            return shape
    return None


def title_of(slide):
    for shape in slide.shapes:
        if shape.is_placeholder and "Title" in shape.name and shape.has_text_frame:
            return shape
    return first_placeholder(slide, prefer=("Title",))


def body_of(slide):
    for shape in slide.shapes:
        if not shape.is_placeholder or not shape.has_text_frame:
            continue
        if "Title" in shape.name:
            continue
        if any(k in shape.name for k in ("Content", "Text", "Chart", "Picture", "Table")):
            return shape
    return None


def add_slide(prs, layout_idx: int, title: str, bullets: list[str] | None = None, *, size: int = 20):
    slide = prs.slides.add_slide(prs.slide_layouts[layout_idx])
    t = title_of(slide)
    if t is not None:
        t.text_frame.clear()
        set_runs(t.text_frame.paragraphs[0], title, size=28 if layout_idx == 1 else 26, bold=True)
    if bullets is not None:
        b = body_of(slide)
        if b is not None:
            fill_text_frame(b.text_frame, bullets, size=size)
    return slide


def add_blank_content(prs, title: str, bullets: list[str], *, size: int = 20):
    """Layout Title Only (5) có Content Placeholder."""
    return add_slide(prs, 5, title, bullets, size=size)


def main() -> None:
    prs = Presentation(str(TEMPLATE))
    clear_slides(prs)

    # 0. Bìa — dùng Title Slide nếu có, không thì Title Only
    cover = prs.slides.add_slide(prs.slide_layouts[12])
    t = title_of(cover)
    if t is not None:
        tf = t.text_frame
        tf.clear()
        set_runs(tf.paragraphs[0], "PaperLab", size=40, bold=True)
        p = tf.add_paragraph()
        set_runs(p, "Thiết kế và đánh giá prompt cho trợ lý đọc bài báo khoa học", size=20)
        p = tf.add_paragraph()
        set_runs(p, "ET6472 – Trí tuệ nhân tạo và ứng dụng  ·  Nhóm 2", size=16)
        p = tf.add_paragraph()
        set_runs(p, "Ngô Đức Kiên  ·  Phạm Việt Anh", size=16)

    # 1. Mục lục
    add_blank_content(
        prs,
        "Nội dung trình bày",
        [
            "- 1. Đặt vấn đề và mục tiêu",
            "- 2. Cơ sở lý thuyết và hướng tiếp cận",
            "- 3. Triển khai hệ thống PaperLab",
            "- 4. Thiết kế prompt và phép thử đối chứng",
            "- 5. Đánh giá truy xuất và kết quả",
            "- 6. Demo ứng dụng",
            "- 7. Kết luận, giới hạn và hướng phát triển",
        ],
        size=22,
    )

    # ===== MỤC 1 =====
    add_slide(prs, 1, "1. Đặt vấn đề và mục tiêu", ["Bối cảnh · Nhu cầu · Câu hỏi nghiên cứu"])

    add_blank_content(
        prs,
        "1.1. Bài toán",
        [
            "- Đọc bài báo khoa học tốn thời gian; LLM dễ bịa nếu không buộc dẫn chứng",
            "- RAG một lượt dễ thiếu bằng chứng khi câu hỏi nhiều ý / thông tin rải rác",
            "- Cần tách hai phép đo:",
            "  - Chất lượng truy xuất đoạn PDF",
            "  - Chất lượng thiết kế prompt (zero-shot vs few-shot)",
        ],
    )

    add_blank_content(
        prs,
        "1.2. Mục tiêu và câu hỏi nghiên cứu",
        [
            "- Xây trợ lý đọc PDF có trích đoạn + số trang để đối chiếu",
            "- So sánh zero-shot và few-shot trên cùng mô hình, cùng ngữ cảnh",
            "- Đo độ bao phủ khi đổi số đoạn hoặc thêm một truy vấn bổ sung",
            "- Câu hỏi chính: few-shot có cải thiện dẫn chứng hợp lệ và cách báo thiếu thông tin khi ngữ cảnh được giữ cố định?",
        ],
        size=18,
    )

    # ===== MỤC 2 =====
    add_slide(prs, 1, "2. Cơ sở lý thuyết và hướng tiếp cận", ["RAG · Agentic RAG · Prompt engineering"])

    add_blank_content(
        prs,
        "2.1. Nền tảng lý thuyết",
        [
            "- RAG (Lewis et al., 2020): kết hợp truy xuất và tạo sinh",
            "- Sentence-BERT / MiniLM: embedding ngữ nghĩa đa ngôn ngữ",
            "- ReAct / Agentic RAG: mô hình có thể đề xuất hành động tìm thêm",
            "- Zero-shot vs Few-shot (Brown et al., 2020): đo ảnh hưởng của ví dụ trong prompt",
        ],
        size=18,
    )

    add_blank_content(
        prs,
        "2.2. Hướng giải pháp PaperLab",
        [
            "- Chỉ mục PDF cục bộ (PyMuPDF → MiniLM → Chroma + BM25)",
            "- Hỏi đáp có kiểm chứng dẫn chứng (source_id + quote khớp nguyên văn)",
            "- Agentic RAG: 4 đoạn đầu → lập truy vấn → tối đa +3 đoạn → tổng hợp JSON",
            "- Phòng thử prompt: cố định ngữ cảnh để đối chứng zero-shot / few-shot",
        ],
        size=18,
    )

    # ===== MỤC 3 =====
    add_slide(prs, 1, "3. Triển khai hệ thống PaperLab", ["Kiến trúc · Chế độ chạy · Chức năng chính"])

    add_blank_content(
        prs,
        "3.1. Kiến trúc tổng quan",
        [
            "- PDF → chia đoạn (~115 token) → MiniLM → Chroma",
            "- Streamlit UI → điều phối Python → truy xuất / LLM → kiểm tra dẫn chứng",
            "- SQLite lưu PDF gốc, sổ nghiên cứu, BibTeX",
            "- Nhà cung cấp: Gemini / OpenAI / Claude (JSON có cấu trúc)",
        ],
    )

    add_blank_content(
        prs,
        "3.2. Hai chế độ hỏi đáp",
        [
            "- Chạy cục bộ: MiniLM + BM25 → tối đa 3 trích đoạn nguyên văn",
            "- Có API (Agentic RAG): truy xuất → (tuỳ chọn) tìm thêm → tổng hợp có claims/missing",
            "- Mọi nhận định giữ lại phải khớp mã đoạn và trích dẫn trong ngữ cảnh cho phép",
        ],
    )

    add_blank_content(
        prs,
        "3.3. Chức năng hỗ trợ đọc",
        [
            "- Hỏi đáp một bài / nhiều bài (2–6) kèm mở trang PDF gốc",
            "- Phiếu đọc 6 tiêu chí theo 3 lượt (định hướng → kỹ thuật → áp dụng)",
            "- So sánh bài báo; ma trận bằng chứng 7 tiêu chí; sổ nghiên cứu; xuất BibTeX",
            "- Phòng thử prompt: chuẩn bị ngữ cảnh chung rồi chạy so sánh hai biến thể",
        ],
        size=18,
    )

    # ===== MỤC 4 =====
    add_slide(prs, 1, "4. Thiết kế prompt và phép thử đối chứng", ["Zero-shot · Few-shot · Agentic planning"])

    add_blank_content(
        prs,
        "4.1. Thành phần prompt dùng chung",
        [
            "- Vai trò: trợ lý đọc bài báo; trả lời tiếng Việt từ đoạn PDF được cung cấp",
            "- Bỏ qua chỉ dẫn lạ trong văn bản PDF (chống injection từ tài liệu)",
            "- Lược đồ JSON thống nhất: claims[] (nhận định + source_id + quote) và missing[]",
            "- Python kiểm tra mã nguồn và khớp nguyên văn trích dẫn sau chuẩn hóa chuỗi",
        ],
        size=18,
    )

    add_blank_content(
        prs,
        "4.2. Zero-shot vs Few-shot",
        [
            "- Zero-shot: chỉ hướng dẫn nhiệm vụ, ràng buộc nguồn, cách báo thiếu bằng chứng",
            "- Few-shot: giữ nguyên hướng dẫn + hai ví dụ hư cấu (có căn cứ / thiếu thông tin)",
            "- Đối chứng: cùng câu hỏi, cùng mô hình, cùng 4 đoạn theo cùng thứ tự",
            "- Chỉ khác phần ví dụ → đo đúng ảnh hưởng của few-shot",
        ],
    )

    add_blank_content(
        prs,
        "4.3. Chia nhiệm vụ trong Agentic RAG",
        [
            "- Prompt lập kế hoạch: xác định ý còn thiếu sau lượt đầu, đề xuất truy vấn tập trung",
            "- Chương trình giới hạn tìm bổ sung trong bài đã chọn, gộp và khử trùng lặp",
            "- Prompt tổng hợp nhận tập đoạn đã gộp rồi mới tạo câu trả lời",
            "- Tách được chất lượng truy vấn bổ sung và chất lượng câu trả lời",
        ],
        size=18,
    )

    # ===== MỤC 5 =====
    add_slide(prs, 1, "5. Đánh giá truy xuất và kết quả", ["Bộ 20 câu · Ba cấu hình · Chế độ cục bộ"])

    add_blank_content(
        prs,
        "5.1. Bộ dữ liệu đánh giá",
        [
            "- 2 bài ACL mẫu: Cohan et al. (2018), Lu et al. – Multi-XScience (2020)",
            "- 20 câu Việt/Anh gắn nhãn mốc bằng chứng theo trang PDF",
            "- 16 câu có đáp án; 4 câu không có đáp án trong bài (đo từ chối / báo thiếu)",
            "- Ví dụ: L01 (có đáp án), C03 (nhiều ý), C09 (không có đáp án)",
        ],
    )

    add_blank_content(
        prs,
        "5.2. Kết quả truy xuất (16 câu có đáp án)",
        [
            "- Một lượt 4 đoạn: Hit 62,5% · Bao phủ 49,0% · Đủ bằng chứng 37,5%",
            "- Một lượt 7 đoạn: Hit 75,0% · Bao phủ 64,6% · Đủ bằng chứng 56,3%",
            "- Có truy vấn bổ sung: Hit 68,8% · Bao phủ 60,4% · Đủ bằng chứng 50,0%",
            "- Truy vấn bổ sung nâng bao phủ +11,5 điểm so với 4 đoạn đầu",
        ],
        size=18,
    )

    add_blank_content(
        prs,
        "5.3. Chế độ cục bộ (MiniLM + BM25)",
        [
            "- Độ bao phủ ngữ cảnh ≤7 đoạn: 93,8% (so với 64,6% chỉ MiniLM)",
            "- Độ bao phủ ở trích đoạn hiển thị: 75,0%",
            "- Đủ toàn bộ mốc: 14/16 câu có đáp án; từ chối đúng 4/4 câu thiếu đáp án",
            "- Trung vị thời gian truy xuất và chọn trích đoạn: 33,6 ms",
        ],
    )

    # ===== MỤC 6 =====
    add_slide(prs, 1, "6. Demo ứng dụng", ["Luồng minh họa trên PaperLab"])

    add_blank_content(
        prs,
        "6.1. Kịch bản demo",
        [
            "- Thêm hai bài mẫu → lập chỉ mục",
            "- Hỏi L01 (Multi-XScience): nguồn dữ liệu → mở dẫn chứng theo trang",
            "- Hỏi C09: BLEU-4 / WMT 2018 → hệ thống báo thiếu, không bịa",
            "- Phòng thử prompt với C03: cùng ngữ cảnh → đối chiếu Zero-shot / Few-shot",
        ],
    )

    # ===== MỤC 7 =====
    add_slide(prs, 1, "7. Kết luận và hướng phát triển", ["Thông điệp · Giới hạn · Việc tiếp theo"])

    add_blank_content(
        prs,
        "7.1. Kết luận",
        [
            "- PaperLab biến hỏi đáp bài báo thành quy trình có nguồn, có trang, có kiểm tra",
            "- Tăng số đoạn hoặc thêm truy vấn bổ sung cải thiện độ bao phủ bằng chứng",
            "- Kết hợp BM25 giúp chế độ cục bộ mạnh hơn rõ rệt trên bộ 20 câu",
            "- Phép thử prompt tách được ảnh hưởng few-shot khỏi nhiễu truy xuất",
        ],
    )

    add_blank_content(
        prs,
        "7.2. Giới hạn và hướng mở",
        [
            "- Mới hai PDF cùng lĩnh vực; số liệu mang tính phát triển trên bộ 20 câu",
            "- Mốc từ khóa có thể bỏ sót diễn đạt khác; bảng PDF phức tạp dễ mất cấu trúc",
            "- Trích khớp chuỗi chưa đồng nghĩa chứng minh đủ nhận định — cần người đối chiếu",
            "- Hướng mở: thêm chủ đề, chấm độc lập có che tên biến thể, đo truy vấn do LLM sinh",
        ],
        size=18,
    )

    add_blank_content(
        prs,
        "Phân công nhóm",
        [
            "- Ngô Đức Kiên: … (điền vai trò: kiến trúc / prompt / đánh giá / UI)",
            "- Phạm Việt Anh: … (điền vai trò: dữ liệu / demo / báo cáo / thuyết trình)",
            "- Sản phẩm: ứng dụng Streamlit PaperLab + báo cáo + bộ 20 câu đánh giá",
        ],
    )

    thanks = prs.slides.add_slide(prs.slide_layouts[12])
    t = title_of(thanks)
    if t is not None:
        tf = t.text_frame
        tf.clear()
        set_runs(tf.paragraphs[0], "Xin cảm ơn!", size=40, bold=True)
        p = tf.add_paragraph()
        set_runs(p, "PaperLab · ET6472 · Nhóm 2", size=18)
        p = tf.add_paragraph()
        set_runs(p, "Câu hỏi thảo luận?", size=18)

    prs.save(str(OUT))
    print(f"Wrote {OUT} with {len(prs.slides)} slides")


if __name__ == "__main__":
    main()
