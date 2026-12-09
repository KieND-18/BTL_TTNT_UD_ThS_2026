"""Sinh bộ slide demo chức năng chính PaperLab (phong cách mẫu HUST)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches

ROOT = Path(__file__).resolve().parent
ASSETS = Path(
    r"C:\Users\KieN\.cursor\projects\d-005-Study-ThS-2026A-HUST-Tri-tue-nhan-tao-va-ung-dung-ET6472-BTL-BTL-TTNT-UD-ThS-2026-PaperLab\assets"
)
SHOTS = ROOT / "demo_shots"
BLANK = ASSETS / "image-372f2f3e-ff6a-4074-b1f5-57d83a4e53aa.png"
SAMPLE = ASSETS / "image-d523c8c3-6c45-42de-a137-92d9225bf2e0.png"
OUT_DIR = ROOT / "demo_slides"
OUT_PPTX = ROOT / "PaperLab_Demo_chuc_nang.pptx"
OUT_PPTX_ALT = ROOT / "PaperLab_Demo_chuc_nang_v2.pptx"

# Khung slide 16:9 phổ biến cho template HUST
W, H = 1600, 900
NAVY = (0, 51, 102)
BLUE = (31, 78, 121)
RED = (196, 48, 43)
GRAY = (95, 100, 110)
MUTED = (120, 125, 135)
WHITE = (255, 255, 255)
SOFT = (245, 248, 252)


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


def text_w(draw, text, fnt):
    box = draw.textbbox((0, 0), text, font=fnt)
    return box[2] - box[0]


def fit_image(img: Image.Image, max_w: int, max_h: int) -> Image.Image:
    src = img.convert("RGB")
    scale = min(max_w / src.width, max_h / src.height)
    size = (max(1, int(src.width * scale)), max(1, int(src.height * scale)))
    return src.resize(size, Image.Resampling.LANCZOS)


def rounded_shadow(draw, xy, radius=18, fill=WHITE, outline=(210, 218, 230), width=2):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def marker(draw, xy, number: str):
    x, y = xy
    r = 16
    draw.ellipse((x - r, y - r, x + r, y + r), fill=RED, outline=WHITE, width=3)
    fnt = font(18, True)
    tw = text_w(draw, number, fnt)
    draw.text((x - tw / 2, y - 11), number, font=fnt, fill=WHITE)


def base_canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    if BLANK.exists():
        canvas = Image.open(BLANK).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    else:
        canvas = Image.new("RGB", (W, H), SOFT)
    return canvas, ImageDraw.Draw(canvas)


def footer(draw, page: str):
    draw.text((48, H - 42), "Đại học Bách khoa Hà Nội · ET6472 · Nhóm 2 · PaperLab", font=font(14), fill=MUTED)
    tw = text_w(draw, page, font(16, True))
    draw.text((W - 48 - tw, H - 44), page, font=font(16, True), fill=NAVY)


def title_block(draw, title: str, y: int = 48):
    fnt = font(30, True)
    tw = text_w(draw, title, fnt)
    draw.text(((W - tw) / 2, y), title, font=fnt, fill=NAVY)


def points_row(draw, points: list[str], y: int):
    n = max(len(points), 1)
    margin = 70
    usable = W - 2 * margin
    col = usable // n
    for i, text in enumerate(points):
        x = margin + i * col
        marker(draw, (x + 14, y + 11), str(i + 1))
        # wrap nhẹ nếu quá dài
        fnt = font(16)
        draw.text((x + 36, y), text, font=fnt, fill=NAVY)


def caption(draw, text: str, y: int):
    fnt = font(14)
    tw = text_w(draw, text, fnt)
    draw.text(((W - tw) / 2, y), text, font=fnt, fill=MUTED)


def place_shot(canvas, shot: Path, box, markers: list[tuple[int, int, str]] | None = None):
    x0, y0, x1, y1 = box
    draw = ImageDraw.Draw(canvas)
    rounded_shadow(draw, (x0 - 4, y0 - 4, x1 + 4, y1 + 4), radius=16)
    if not shot.exists():
        draw.rectangle((x0, y0, x1, y1), fill=(230, 235, 242))
        msg = "Thiếu ảnh demo"
        draw.text((x0 + 24, y0 + 24), msg, font=font(20, True), fill=GRAY)
        return
    fitted = fit_image(Image.open(shot), x1 - x0, y1 - y0)
    px = x0 + (x1 - x0 - fitted.width) // 2
    py = y0 + (y1 - y0 - fitted.height) // 2
    canvas.paste(fitted, (px, py))
    if markers:
        overlay = ImageDraw.Draw(canvas)
        for mx, my, num in markers:
            marker(overlay, (px + mx, py + my), num)


def slide_section() -> Image.Image:
    canvas, draw = base_canvas()
    title_block(draw, "6. DEMO ỨNG DỤNG", 220)
    lines = [
        "Thêm PDF / lập chỉ mục → Hỏi đáp có dẫn chứng",
        "Mở trang PDF gốc → Công cụ đọc & nghiên cứu → Cài đặt",
    ]
    y = 320
    for line in lines:
        tw = text_w(draw, line, font(24))
        draw.text(((W - tw) / 2, y), line, font=font(24), fill=BLUE)
        y += 48
    footer(draw, "1")
    return canvas


def slide_annotated(
    title: str,
    shot: Path,
    points: list[str],
    note: str,
    page: str,
    markers: list[tuple[int, int, str]] | None = None,
    shot_box=(90, 110, 1510, 690),
) -> Image.Image:
    canvas, draw = base_canvas()
    title_block(draw, title, 42)
    place_shot(canvas, shot, shot_box, markers)
    draw = ImageDraw.Draw(canvas)
    points_row(draw, points, 715)
    caption(draw, note, 760)
    footer(draw, page)
    return canvas


def slide_tools() -> Image.Image:
    canvas, draw = base_canvas()
    title_block(draw, "Demo: Công cụ đọc bài báo và nghiên cứu / đồ án", 42)

    groups = [
        (
            "Đọc bài báo",
            [
                ("Phiếu đọc", "6 tiêu chí · 3 lượt đọc"),
                ("Dịch bài báo", "Anh → Việt theo mục"),
                ("So sánh 2 bài", "Chỉ nhận xét khi có nguồn"),
                ("Sổ nghiên cứu", "Lưu trích đoạn + ghi chú"),
            ],
        ),
        (
            "Nghiên cứu và đồ án",
            [
                ("Phòng thử prompt", "Zero-shot vs Few-shot"),
                ("Ma trận bằng chứng", "Nhiều bài · xuất CSV"),
                ("Đánh giá", "Kết quả truy xuất / trích đoạn"),
            ],
        ),
    ]

    left = 90
    for gi, (group, tiles) in enumerate(groups):
        x0 = left + gi * 720
        draw.rounded_rectangle((x0, 120, x0 + 680, 680), radius=18, fill=WHITE, outline=(210, 218, 230), width=2)
        draw.text((x0 + 28, 140), group.upper(), font=font(18, True), fill=BLUE)
        ty = 190
        for idx, (name, desc) in enumerate(tiles):
            draw.rounded_rectangle((x0 + 28, ty, x0 + 652, ty + 100), radius=12, fill=SOFT, outline=(200, 212, 228))
            marker(draw, (x0 + 58, ty + 50), str(idx + 1))
            draw.text((x0 + 88, ty + 28), name, font=font(22, True), fill=NAVY)
            draw.text((x0 + 88, ty + 58), desc, font=font(16), fill=GRAY)
            ty += 118

    caption(draw, "Panel Công cụ trong PaperLab · chọn ô để mở dialog tương ứng", 720)
    footer(draw, "5")
    return canvas


def slide_script() -> Image.Image:
    canvas, draw = base_canvas()
    title_block(draw, "Kịch bản demo nhanh (~5 phút)", 42)
    steps = [
        ("1", "Thư viện", "Thêm 2 bài mẫu → lập chỉ mục → chọn Multi-XScience"),
        ("2", "Hỏi có đáp án (L01)", "«Bài báo lấy dữ liệu gốc… từ hai nguồn nào?» → arXiv & MAG"),
        ("3", "Dẫn chứng → PDF", "Bấm S1 · trang 2 → Mở trang PDF 2 để đối chiếu"),
        ("4", "Câu thiếu đáp án (C09)", "Hỏi BLEU-4 / WMT 2018 → hệ thống báo thiếu, không bịa"),
        ("5", "Phòng thử prompt", "Cùng 4 đoạn → đối chiếu Zero-shot / Few-shot"),
        ("6", "Cài đặt", "Chế độ cục bộ hoặc Gemini / OpenAI / Claude + Agentic"),
    ]
    y = 120
    for num, label, detail in steps:
        draw.rounded_rectangle((90, y, 1510, y + 95), radius=14, fill=WHITE, outline=(210, 218, 230), width=2)
        marker(draw, (140, y + 48), num)
        draw.text((180, y + 22), label, font=font(22, True), fill=NAVY)
        draw.text((180, y + 54), detail, font=font(18), fill=GRAY)
        y += 110
    footer(draw, "7")
    return canvas


def build_images() -> list[Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    shots = {
        "overview": SHOTS / "01_overview.png",
        "qa": SHOTS / "02_qa_citations.png",
        "workspace": SHOTS / "05_qa_workspace.png",
        "settings": SHOTS / "04_settings.png",
        "sample": SAMPLE,
    }
    # fallbacks
    for key, path in list(shots.items()):
        if not path.exists():
            for alt in SHOTS.glob("*.png"):
                shots[key] = alt
                break

    slides = [
        ("01_section.png", slide_section()),
        (
            "02_tai_lieu.png",
            slide_annotated(
                "Demo: Thêm PDF · lập chỉ mục · chọn bài",
                shots["overview"],
                [
                    "Thêm PDF / 2 bài mẫu",
                    "Chọn bài trong thư viện",
                    "Mở trang PDF gốc / BibTeX",
                ],
                "Screenshot PaperLab · chế độ cục bộ · hai bài ACL mẫu đã lập chỉ mục",
                "2",
                markers=[(120, 180, "1"), (120, 320, "2"), (120, 520, "3")],
            ),
        ),
        (
            "03_hoi_dap.png",
            slide_annotated(
                "Demo: Hỏi đáp có dẫn chứng theo trang",
                shots["qa"] if shots["qa"].exists() else shots["workspace"],
                [
                    "Hỏi một bài (L01)",
                    "Mã đoạn S# · số trang",
                    "Truy xuất nhiều đoạn",
                ],
                "Câu hỏi: «Bài báo lấy dữ liệu gốc cho Multi-XScience từ hai nguồn nào?»",
                "3",
                markers=[(520, 120, "1"), (700, 420, "2"), (620, 520, "3")],
            ),
        ),
        (
            "04_pdf_page.png",
            Image.open(shots["sample"]).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
            if shots["sample"].exists()
            else slide_annotated(
                "Demo: từ trích đoạn mở lại trang PDF",
                shots["workspace"],
                [
                    "Câu nguyên văn kèm mã S1 · trang 2",
                    "Mở trang PDF 2 để đối chiếu",
                    "Xem lại các đoạn đã truy xuất",
                ],
                "Screenshot PaperLab interface, local mode",
                "4",
            ),
        ),
        ("05_cong_cu.png", slide_tools()),
        (
            "06_cai_dat.png",
            slide_annotated(
                "Demo: Cài đặt — cục bộ / API · Agentic RAG",
                shots["settings"],
                [
                    "Chế độ cục bộ",
                    "Gemini / OpenAI / Claude",
                    "Cho phép AI tìm thêm 1 lượt",
                ],
                "Hộp Cài đặt PaperLab · Agentic chỉ bật khi có API",
                "6",
                markers=[(780, 260, "1"), (780, 320, "2"), (780, 480, "3")],
                shot_box=(160, 110, 1440, 690),
            ),
        ),
        ("07_kich_ban.png", slide_script()),
    ]

    paths = []
    for name, image in slides:
        path = OUT_DIR / name
        image.save(path, "PNG")
        paths.append(path)
        print(f"PNG  -> {path}")
    return paths


def build_pptx(paths: list[Path]) -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    for path in paths:
        slide = prs.slides.add_slide(blank)
        slide.shapes.add_picture(str(path), 0, 0, width=prs.slide_width, height=prs.slide_height)
    try:
        prs.save(str(OUT_PPTX))
        return OUT_PPTX
    except PermissionError:
        prs.save(str(OUT_PPTX_ALT))
        return OUT_PPTX_ALT


def main() -> None:
    paths = build_images()
    pptx = build_pptx(paths)
    print(f"PPTX -> {pptx}")


if __name__ == "__main__":
    main()
