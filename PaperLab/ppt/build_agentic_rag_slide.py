"""Vẽ sơ đồ Agentic RAG chi tiết lên slide HUST 16:9."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches

ROOT = Path(__file__).resolve().parent
ASSETS = Path(
    r"C:\Users\KieN\.cursor\projects\d-005-Study-ThS-2026A-HUST-Tri-tue-nhan-tao-va-ung-dung-ET6472-BTL-BTL-TTNT-UD-ThS-2026-PaperLab\assets"
)
BLANK = ASSETS / "image-372f2f3e-ff6a-4074-b1f5-57d83a4e53aa.png"
OUT_PNG = ROOT / "PaperLab_Agentic_RAG_slide_preview.png"
OUT_PPTX = ROOT / "PaperLab_Agentic_RAG_slide.pptx"
OUT_PPTX_ALT = ROOT / "PaperLab_Agentic_RAG_slide_v2.pptx"

NAVY = (0, 51, 102)
BLUE = (31, 78, 121)
AMBER = (184, 110, 0)
GREEN = (46, 125, 50)
RED = (176, 60, 50)
GRAY = (90, 90, 90)
LIGHT_BLUE = (214, 230, 245)
LIGHT_AMBER = (255, 240, 208)
LIGHT_GREEN = (226, 240, 217)
LIGHT_ORANGE = (255, 226, 198)
LIGHT_RED = (255, 230, 225)


def font(size: int, bold: bool = False):
    candidates = [
        r"C:\Windows\Fonts\calibrib.ttf" if bold else r"C:\Windows\Fonts\calibri.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def text_size(draw, text, fnt):
    box = draw.textbbox((0, 0), text, font=fnt)
    return box[2] - box[0], box[3] - box[1]


def draw_centered_lines(draw, cx, cy, lines, colors, fonts, gap=3):
    heights, widths = [], []
    for line, fnt in zip(lines, fonts):
        w, h = text_size(draw, line, fnt)
        widths.append(w)
        heights.append(h)
    total_h = sum(heights) + gap * (len(lines) - 1)
    y = cy - total_h / 2
    for line, fnt, color, h, w in zip(lines, fonts, colors, heights, widths):
        draw.text((cx - w / 2, y), line, font=fnt, fill=color)
        y += h + gap


def box(draw, xy, lines, fill, outline, title=18, body=14):
    draw.rounded_rectangle(xy, radius=14, fill=fill, outline=outline, width=2)
    x0, y0, x1, y1 = xy
    fonts = [font(title, True)] + [font(body) for _ in lines[1:]]
    draw_centered_lines(draw, (x0 + x1) / 2, (y0 + y1) / 2, lines, [outline] * len(lines), fonts)


def diamond(draw, xy, text, fill, outline):
    x0, y0, x1, y1 = xy
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    pts = [(cx, y0), (x1, cy), (cx, y1), (x0, cy)]
    draw.polygon(pts, fill=fill, outline=outline)
    draw.line(pts + [pts[0]], fill=outline, width=2)
    fnt = font(16, True)
    w, h = text_size(draw, text, fnt)
    draw.text((cx - w / 2, cy - h / 2), text, font=fnt, fill=outline)


def h_arrow(draw, x0, x1, y, color=GRAY):
    draw.line((x0, y, x1, y), fill=color, width=3)
    draw.polygon([(x1, y), (x1 - 9, y - 5), (x1 - 9, y + 5)], fill=color)


def v_arrow(draw, x, y0, y1, color=GRAY):
    draw.line((x, y0, x, y1), fill=color, width=3)
    if y1 > y0:
        draw.polygon([(x, y1), (x - 5, y1 - 9), (x + 5, y1 - 9)], fill=color)
    else:
        draw.polygon([(x, y1), (x - 5, y1 + 9), (x + 5, y1 + 9)], fill=color)


def label(draw, xy, text, *, size=13, color=GRAY, bold=False):
    draw.text(xy, text, font=font(size, bold), fill=color)


def render(base: Image.Image) -> Image.Image:
    img = base.convert("RGBA")
    W, H = img.size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    title = "Agentic RAG trong PaperLab: chỉ tìm thêm một lượt · thiếu thì báo missing"
    tw, _ = text_size(draw, title, font(24, True))
    draw.text(((W - tw) / 2, 58), title, font=font(24, True), fill=NAVY)

    # ===== Hàng trên: truy xuất + lập kế hoạch + tìm thêm =====
    y1, h1 = 115, 118
    # start, retrieve, plan, decision, followup
    b_q = (40, y1, 210, y1 + h1)
    b_r1 = (235, y1, 455, y1 + h1)
    b_plan = (480, y1, 700, y1 + h1)
    b_dec = (725, y1, 875, y1 + h1)
    b_r2 = (900, y1 - 8, 1240, y1 + h1 + 8)  # nhánh Có (nổi lên nhẹ)
    b_one = (1270, y1, 1560, y1 + h1)  # chỉ 1 lượt

    box(draw, b_q, ["Câu hỏi", "Bài đã chọn", "Zero/Few-shot"], LIGHT_BLUE, BLUE, 17, 13)
    box(draw, b_r1, ["1 · Truy xuất lượt 1", "MiniLM / Chroma", "4 đoạn S1–S4"], LIGHT_BLUE, BLUE, 16, 13)
    box(draw, b_plan, ["2 · LLM lập kế hoạch", "search_again", "missing_facet · query"], LIGHT_AMBER, AMBER, 16, 13)
    diamond(draw, b_dec, "Cần tìm thêm?", LIGHT_ORANGE, AMBER)
    box(draw, b_r2, ["3 · Thêm ≤ 3 đoạn", "Truy vấn ≤ 250 ký tự", "Chỉ trong bài đang chọn", "Khử trùng với S1–S4"], LIGHT_BLUE, BLUE, 15, 12)
    box(draw, b_one, ["Không lặp lại", "Chỉ 1 lượt tìm thêm", "FOLLOWUP_K = 3"], LIGHT_RED, RED, 15, 12)

    mid1 = y1 + h1 / 2
    h_arrow(draw, b_q[2] + 2, b_r1[0] - 2, mid1)
    h_arrow(draw, b_r1[2] + 2, b_plan[0] - 2, mid1)
    h_arrow(draw, b_plan[2] + 2, b_dec[0] - 2, mid1)
    h_arrow(draw, b_dec[2] + 2, b_r2[0] - 2, mid1, AMBER)
    h_arrow(draw, b_r2[2] + 2, b_one[0] - 2, mid1)
    label(draw, (b_dec[2] + 6, y1 + 8), "Có", size=13, color=AMBER, bold=True)

    # ===== Hàng giữa: gộp + tổng hợp + đủ/thiếu =====
    y2, h2 = 300, 125
    b_merge = (40, y2, 300, y2 + h2)
    b_gen = (330, y2, 650, y2 + h2)
    b_enough = (680, y2, 860, y2 + h2)
    b_ok = (890, y2, 1200, y2 + h2)
    b_miss = (1230, y2, 1560, y2 + h2)

    box(draw, b_merge, ["4 · Gộp ngữ cảnh", "allowed = first ∪ extra", "Gắn nhãn S1..Sn"], LIGHT_BLUE, BLUE, 16, 13)
    box(draw, b_gen, ["5 · LLM tổng hợp", "claims: text + source_id + quote", "missing: phần chưa có căn cứ"], LIGHT_AMBER, AMBER, 16, 13)
    diamond(draw, b_enough, "Đủ bằng chứng?", LIGHT_ORANGE, AMBER)
    box(draw, b_ok, ["Đủ / đủ một phần", "Giữ nhận định có căn cứ", "Thiếu → ghi vào missing"], LIGHT_GREEN, GREEN, 15, 12)
    box(draw, b_miss, ["Vẫn thiếu sau +3 đoạn", "Không tìm lượt 3", "Trả lời phần có · báo missing", "Có thể thêm cảnh báo thiếu bằng chứng"], LIGHT_RED, RED, 14, 12)

    mid2 = y2 + h2 / 2
    h_arrow(draw, b_merge[2] + 2, b_gen[0] - 2, mid2)
    h_arrow(draw, b_gen[2] + 2, b_enough[0] - 2, mid2)
    h_arrow(draw, b_enough[2] + 2, b_ok[0] - 2, mid2, GREEN)
    h_arrow(draw, b_ok[2] + 2, b_miss[0] - 2, mid2, RED)
    label(draw, (b_enough[2] + 4, y2 + 6), "Có", size=12, color=GREEN, bold=True)
    label(draw, ((b_ok[0] + b_ok[2]) / 2 - 40, y2 - 22), "Thiếu một phần / vẫn thiếu", size=12, color=RED, bold=True)

    # Nối từ quyết định "Không" xuống gộp
    no_x = (b_dec[0] + b_dec[2]) / 2
    draw.line((no_x, b_dec[3] + 2, no_x, mid2), fill=AMBER, width=3)
    draw.line((no_x, mid2, b_merge[0] + 40, mid2), fill=AMBER, width=3)
    label(draw, (no_x + 8, b_dec[3] + 8), "Không", size=13, color=AMBER, bold=True)

    # Nối từ nhánh Có (+3) và "không lặp" xuống gộp
    yes_x = (b_r2[0] + b_r2[2]) / 2
    stop_x = (b_one[0] + b_one[2]) / 2
    join_y = y2 - 20
    draw.line((yes_x, b_r2[3] + 2, yes_x, join_y), fill=GRAY, width=3)
    draw.line((stop_x, b_one[3] + 2, stop_x, join_y), fill=GRAY, width=3)
    draw.line((yes_x, join_y, (b_merge[0] + b_merge[2]) / 2, join_y), fill=GRAY, width=3)
    v_arrow(draw, (b_merge[0] + b_merge[2]) / 2, join_y, y2 - 2)

    # ===== Hàng dưới: kiểm chứng + hiển thị =====
    y3, h3 = 500, 110
    b_check = (40, y3, 520, y3 + h3)
    b_out = (560, y3, 1100, y3 + h3)
    b_note = (1130, y3, 1560, y3 + h3)

    box(draw, b_check, ["6 · Python kiểm chứng", "source_id ∈ ngữ cảnh · quote khớp nguyên văn", "Loại nhận định không hợp lệ"], LIGHT_GREEN, GREEN, 16, 13)
    box(draw, b_out, ["7 · Hiển thị kết quả", "Trả lời tiếng Việt + trang PDF", "Kèm missing / cảnh báo nếu thiếu căn cứ"], LIGHT_GREEN, GREEN, 16, 13)
    box(draw, b_note, ["Điểm then chốt", "LLM đề xuất · Python quyết định", "Tìm thêm tối đa 1 lần"], LIGHT_AMBER, AMBER, 15, 12)

    mid3 = y3 + h3 / 2
    # từ đủ/thiếu xuống kiểm chứng
    for bx in (b_ok, b_miss):
        x = (bx[0] + bx[2]) / 2
        draw.line((x, bx[3] + 2, x, y3 - 18), fill=GRAY, width=3)
    draw.line(((b_ok[0] + b_ok[2]) / 2, y3 - 18, (b_check[0] + b_check[2]) / 2, y3 - 18), fill=GRAY, width=3)
    draw.line(((b_miss[0] + b_miss[2]) / 2, y3 - 18, (b_check[0] + b_check[2]) / 2, y3 - 18), fill=GRAY, width=3)
    v_arrow(draw, (b_check[0] + b_check[2]) / 2, y3 - 18, y3 - 2)
    h_arrow(draw, b_check[2] + 2, b_out[0] - 2, mid3)
    h_arrow(draw, b_out[2] + 2, b_note[0] - 2, mid3)

    # Legend + footnote
    ly = 640
    items = [
        (LIGHT_BLUE, "Truy xuất / ngữ cảnh"),
        (LIGHT_AMBER, "LLM đề xuất"),
        (LIGHT_GREEN, "Kiểm chứng & hiển thị"),
        (LIGHT_RED, "Giới hạn / thiếu bằng chứng"),
    ]
    lx = 45
    for color, text in items:
        draw.rounded_rectangle((lx, ly, lx + 22, ly + 16), radius=4, fill=color, outline=color)
        draw.text((lx + 28, ly - 2), text, font=font(14), fill=NAVY)
        lx += 300

    foot = "paperlab/rag.py · ask · BASE_K=4 · FOLLOWUP_K=3 · sau lượt 2: tổng hợp ngay, ghi missing nếu vẫn thiếu · không tìm lượt 3"
    draw.text((45, 675), foot, font=font(13), fill=GRAY)

    return Image.alpha_composite(img, overlay).convert("RGB")


def make_pptx(png_path: Path) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.shapes.add_picture(str(png_path), 0, 0, width=prs.slide_width, height=prs.slide_height)
    try:
        prs.save(str(OUT_PPTX))
        return OUT_PPTX
    except PermissionError:
        prs.save(str(OUT_PPTX_ALT))
        return OUT_PPTX_ALT


def main() -> None:
    rendered = render(Image.open(BLANK))
    rendered.save(OUT_PNG, "PNG")
    pptx_path = make_pptx(OUT_PNG)
    print(f"PNG  -> {OUT_PNG}")
    print(f"PPTX -> {pptx_path}")


if __name__ == "__main__":
    main()
