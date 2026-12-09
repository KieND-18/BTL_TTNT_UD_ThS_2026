"""Evaluate PaperLab on the SemCom demo set and export a few core charts + Word note."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation.run import answer_case, metrics, retrieval_case, validate_anchors  # noqa: E402
from paperlab.config import DATA_DIR, DEMO_PAPERS, EMBEDDING_MODEL, EMBEDDING_REVISION, ROOT as PAPER_ROOT  # noqa: E402
from paperlab.rag import BASE_K, FOLLOWUP_K, LOCAL_K, ResearchAssistant  # noqa: E402
from paperlab.store import PaperStore  # noqa: E402

OUT = PAPER_ROOT / "reports" / "semcom"
QUESTIONS = PAPER_ROOT / "evaluation" / "questions_semcom.json"


def pct(value: float | None) -> float:
    return 0.0 if value is None else round(100 * value, 1)


def load_articles(store: PaperStore) -> dict[str, object]:
    by_title = {article.title: article for article in store.list_articles()}
    articles = {}
    for key, (_fn, title, _url) in DEMO_PAPERS.items():
        if title not in by_title:
            raise SystemExit(f"Missing paper {key} in library. Run load_demo first.")
        articles[key] = by_title[title]
    return articles


def run_mode(store: PaperStore, articles: dict, cases: list[dict], mode: str) -> dict:
    modes = {
        "retrieval": ("baseline", "wider", "targeted"),
        "local": ("extractive",),
    }[mode]
    assistant = ResearchAssistant(store)
    store.search("semantic communication abstract", next(iter(articles.values())).id, BASE_K)
    output = []
    for case in cases:
        article = articles[case["paper"]]
        validate_anchors(store, case, article.id)
        gold = sorted({anchor["page"] for req in case["requirements"] for anchor in req["anchors"]})
        print(f'{case["id"]} · {case["question"]}', file=sys.stderr)
        results = (
            retrieval_case(store, article.id, case)
            if mode == "retrieval"
            else answer_case(assistant, article.id, case, modes)
        )
        output.append({**case, "gold_pages": gold, **results})
    return {
        "mode": mode,
        "embedding_model": EMBEDDING_MODEL,
        "embedding_revision": EMBEDDING_REVISION,
        "baseline_k": BASE_K,
        "followup_k": FOLLOWUP_K,
        "local_k": LOCAL_K if mode == "local" else None,
        "case_count": len(cases),
        "answerable_cases": sum(bool(case["requirements"]) for case in cases),
        "metrics": {key: metrics(output, key) for key in modes},
        "cases": output,
    }


def plot_charts(retrieval: dict, local: dict, out_dir: Path) -> list[Path]:
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.size": 11,
        "axes.titlesize": 13,
        "figure.facecolor": "white",
        "axes.facecolor": "#f8fafc",
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linestyle": "--",
    })
    paths: list[Path] = []
    configs = ["baseline", "wider", "targeted"]
    labels = {"baseline": "baseline (K=4)", "wider": "wider (K=7)", "targeted": "targeted (+follow-up)"}
    colors = {"baseline": "#64748b", "wider": "#2563eb", "targeted": "#059669"}

    # Chart 1 — retrieval metrics
    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    metric_names = ["Hit", "Recall", "Complete", "MRR×100"]
    x = range(len(metric_names))
    width = 0.25
    for i, config in enumerate(configs):
        m = retrieval["metrics"][config]
        vals = [
            pct(m["evidence_hit"]),
            pct(m["evidence_recall"]),
            pct(m["complete_evidence_rate"]),
            round(100 * m["mrr"], 1),
        ]
        bars = ax.bar([p + (i - 1) * width for p in x], vals, width, label=labels[config], color=colors[config])
        for bar, val in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, val + 1.2, f"{val}", ha="center", fontsize=8)
    ax.set_xticks(list(x))
    ax.set_xticklabels(metric_names)
    ax.set_ylabel("Score (%)")
    ax.set_ylim(0, 70)
    ax.set_title("Retrieval performance on SemCom set (22 questions)")
    ax.legend(title="Config")
    fig.tight_layout()
    path = out_dir / "fig1_retrieval_metrics.png"
    fig.savefig(path, dpi=170)
    plt.close(fig)
    paths.append(path)

    # Chart 2 — latency
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    names = ["baseline", "wider", "targeted", "local"]
    values = [
        retrieval["metrics"]["baseline"]["median_ms"],
        retrieval["metrics"]["wider"]["median_ms"],
        retrieval["metrics"]["targeted"]["median_ms"],
        local["metrics"]["extractive"]["median_ms"],
    ]
    bars = ax.bar(names, values, color=["#64748b", "#2563eb", "#059669", "#d97706"])
    ax.plot(names, values, color="#0f172a", marker="o", linewidth=1.6)
    for bar, val in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 1.5, f"{val:.1f} ms", ha="center", fontsize=9)
    ax.set_ylabel("Median latency (ms)")
    ax.set_title("Latency: retrieval configs vs local extractive mode")
    fig.tight_layout()
    path = out_dir / "fig2_latency.png"
    fig.savefig(path, dpi=170)
    plt.close(fig)
    paths.append(path)

    # Chart 3 — local mode summary
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    m = local["metrics"]["extractive"]
    names = ["Hit", "Recall", "Complete", "Answer when\ngrounded", "Abstain when\nno answer"]
    vals = [
        pct(m["evidence_hit"]),
        pct(m["evidence_recall"]),
        pct(m["complete_evidence_rate"]),
        pct(m.get("answerable_response_rate")),
        pct(m.get("no_answer_abstention")),
    ]
    bars = ax.bar(names, vals, color=["#2563eb", "#3b82f6", "#64748b", "#059669", "#d97706"])
    for bar, val in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 1.5, f"{val}", ha="center", fontsize=9)
    ax.set_ylabel("Score (%)")
    ax.set_ylim(0, 115)
    ax.set_title("Local mode (MiniLM + BM25) summary")
    fig.tight_layout()
    path = out_dir / "fig3_local_mode.png"
    fig.savefig(path, dpi=170)
    plt.close(fig)
    paths.append(path)

    return paths


def write_word(retrieval: dict, local: dict, charts: list[Path], out_dir: Path) -> Path:
    from docx import Document
    from docx.shared import Inches, Pt

    rm = retrieval["metrics"]
    lm = local["metrics"]["extractive"]
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    doc.add_heading("Ghi chú đánh giá PaperLab trên bộ SemCom", level=0)
    doc.add_paragraph(
        "Tài liệu này giải thích các biểu đồ kết quả sau khi chạy PaperLab trên 10 bài báo "
        "truyền thông ngữ nghĩa / y sinh–thiết bị đeo, với 22 câu hỏi gắn nhãn "
        f"({retrieval['answerable_cases']} câu có đáp án trong bài, "
        f"{retrieval['case_count'] - retrieval['answerable_cases']} câu không có đáp án)."
    )

    doc.add_heading("1. Các cấu hình và thông số đo", level=1)
    doc.add_heading("1.1. Cấu hình lấy đoạn", level=2)
    doc.add_paragraph(
        "baseline (K=4): lấy 4 đoạn gần nhất theo câu hỏi trong một lượt."
    )
    doc.add_paragraph(
        "wider (K=7): lấy 7 đoạn trong một lượt (nhiều ngữ cảnh hơn)."
    )
    doc.add_paragraph(
        "targeted (+follow-up): lấy 4 đoạn đầu; nếu có câu hỏi bổ sung thì lấy thêm tối đa 3 đoạn, rồi gộp lại."
    )
    doc.add_paragraph(
        "local (MiniLM + BM25): chế độ cục bộ, không gọi LLM; vừa truy xuất vừa trả trích đoạn nguyên văn."
    )

    doc.add_heading("1.2. Ý nghĩa từng thông số", level=2)
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.rows[0].cells[0].text = "Thông số"
    table.rows[0].cells[1].text = "Làm gì / đo cái gì"
    rows = [
        (
            "Hit (tỷ lệ trúng)",
            "Với các câu có đáp án: hệ thống có tìm được ít nhất 1 mốc bằng chứng đúng trong các đoạn đã lấy hay không. "
            "Giá trị cao = ít câu hỏi bị “trượt” hoàn toàn.",
        ),
        (
            "Recall (độ bao phủ)",
            "Trung bình tỷ lệ mốc bằng chứng tìm được / tổng số mốc của câu hỏi. "
            "Giá trị cao = lấy được nhiều phần bằng chứng hơn, không chỉ một mốc.",
        ),
        (
            "Complete (đủ toàn bộ mốc)",
            "Tỷ lệ câu hỏi mà mọi mốc bằng chứng đều xuất hiện trong tập đoạn đã lấy. "
            "Khó hơn Hit: phải đủ hết, không thiếu mốc nào.",
        ),
        (
            "MRR (Mean Reciprocal Rank)",
            "Đo đoạn đúng xuất hiện sớm đến mức nào. Công thức: trung bình của 1/hạng đoạn đúng sớm nhất. "
            "Trên biểu đồ dùng MRR×100 để cùng thang % với các chỉ số khác. "
            "Càng cao = đoạn đúng nằm càng gần đầu danh sách truy xuất.",
        ),
        (
            "Latency / độ trễ",
            "Thời gian xử lý trung vị cho mỗi câu hỏi, đơn vị mili-giây (ms). "
            "Dùng trung vị để giảm ảnh hưởng của vài câu hỏi bị chậm bất thường.",
        ),
        (
            "Answer when grounded",
            "Trong các câu có đáp án: chế độ cục bộ có trả trích đoạn/câu trả lời hay không.",
        ),
        (
            "Abstain when no answer",
            "Trong các câu không có đáp án trong bài: hệ thống có từ chối đúng (không bịa) hay không. "
            "100% nghĩa là không bịa trên nhóm câu này.",
        ),
    ]
    for left, right in rows:
        cells = table.add_row().cells
        cells[0].text = left
        cells[1].text = right

    doc.add_heading("2. Bảng số liệu tóm tắt", level=1)
    summary = doc.add_table(rows=1, cols=5)
    summary.style = "Table Grid"
    hdr = summary.rows[0].cells
    hdr[0].text = "Cấu hình"
    hdr[1].text = "Hit %"
    hdr[2].text = "Recall %"
    hdr[3].text = "Complete %"
    hdr[4].text = "Độ trễ trung vị (ms)"
    for key, name in (
        ("baseline", "baseline (K=4)"),
        ("wider", "wider (K=7)"),
        ("targeted", "targeted (+follow-up)"),
    ):
        m = rm[key]
        cells = summary.add_row().cells
        cells[0].text = name
        cells[1].text = str(pct(m["evidence_hit"]))
        cells[2].text = str(pct(m["evidence_recall"]))
        cells[3].text = str(pct(m["complete_evidence_rate"]))
        cells[4].text = f'{m["median_ms"]:.1f}'
    cells = summary.add_row().cells
    cells[0].text = "local (MiniLM+BM25)"
    cells[1].text = str(pct(lm["evidence_hit"]))
    cells[2].text = str(pct(lm["evidence_recall"]))
    cells[3].text = str(pct(lm["complete_evidence_rate"]))
    cells[4].text = f'{lm["median_ms"]:.1f}'

    doc.add_paragraph(
        f"Chế độ cục bộ trả lời được {pct(lm.get('answerable_response_rate'))}% câu có đáp án "
        f"và từ chối đúng {pct(lm.get('no_answer_abstention'))}% câu không có đáp án."
    )

    explanations = {
        "fig1_retrieval_metrics.png": (
            "Hình 1. Hiệu năng truy xuất (Hit / Recall / Complete / MRR)",
            [
                "Trục X: bốn thông số hiệu năng — Hit, Recall, Complete, MRR×100.",
                "Trục Y: điểm số theo phần trăm (%). Với Hit/Recall/Complete: tỷ lệ câu hỏi đạt tiêu chí × 100. "
                "Với MRR×100: giá trị MRR nhân 100 để cùng thang nhìn với các cột còn lại. Càng cao càng tốt.",
                "Ba màu cột là ba cấu hình lấy đoạn: baseline (K=4), wider (K=7), targeted (+follow-up).",
                "Cách đọc: so sánh chiều cao cột trong cùng một nhóm trên trục X. "
                "Trên bộ SemCom này, wider thường cao nhất; targeted không vượt wider vì chỉ một số ít câu có follow-up hữu ích.",
            ],
        ),
        "fig2_latency.png": (
            "Hình 2. Độ trễ xử lý",
            [
                "Trục X: các chế độ chạy — baseline, wider, targeted, local.",
                "Trục Y: độ trễ trung vị (ms). Đây là thời gian xử lý điển hình cho một câu hỏi; số nhỏ hơn = nhanh hơn.",
                "Cột thể hiện giá trị; đường nối giúp nhìn xu hướng giữa các chế độ.",
                "Cách đọc: ba cấu hình truy xuất thuần thường khoảng ~35 ms. "
                "Chế độ local chậm hơn (~70 ms) vì vừa tìm đoạn vừa chuẩn bị trích đoạn trả lời, nhưng vẫn đủ nhanh để demo.",
            ],
        ),
        "fig3_local_mode.png": (
            "Hình 3. Tóm tắt chế độ cục bộ (MiniLM + BM25)",
            [
                "Trục X: năm chỉ số của chế độ local — Hit, Recall, Complete, Answer when grounded, Abstain when no answer.",
                "Trục Y: phần trăm (%). Ba cột đầu đo chất lượng bằng chứng trong đoạn lấy được; "
                "hai cột cuối đo hành vi trả lời/từ chối.",
                "Cách đọc: Hit/Recall/Complete cao nghĩa là tìm đúng bằng chứng tốt hơn. "
                "Answer when grounded cao nghĩa là khi bài có đáp án thì hệ thống có trả trích đoạn. "
                "Abstain when no answer = 100% nghĩa là với câu hỏi ngoài bài, hệ thống không bịa nội dung.",
            ],
        ),
    }

    doc.add_heading("3. Giải thích từng biểu đồ", level=1)
    for chart in charts:
        heading, bullets = explanations.get(chart.name, (chart.stem, []))
        doc.add_heading(heading, level=2)
        if chart.exists():
            doc.add_picture(str(chart), width=Inches(6.2))
        for bullet in bullets:
            doc.add_paragraph(bullet, style="List Bullet")

    doc.add_heading("4. Cách chạy lại", level=1)
    doc.add_paragraph("Lệnh: python scripts/evaluate_semcom.py")
    doc.add_paragraph(
        "Kết quả nằm trong thư mục reports/semcom/: tệp JSON số liệu, ảnh PNG biểu đồ, và bản Word này."
    )

    path = out_dir / "PaperLab_SemCom_Evaluation_Note.docx"
    try:
        doc.save(path)
    except PermissionError:
        path = out_dir / "PaperLab_SemCom_Evaluation_Note_vi.docx"
        doc.save(path)
    return path


def main() -> int:
    if OUT.exists():
        for item in OUT.iterdir():
            if item.is_file():
                item.unlink()
    OUT.mkdir(parents=True, exist_ok=True)

    cases = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    store = PaperStore(DATA_DIR)
    articles = load_articles(store)
    print(f"Library: {len(articles)} papers · {len(cases)} questions", file=sys.stderr)

    retrieval = run_mode(store, articles, cases, "retrieval")
    local = run_mode(store, articles, cases, "local")

    (OUT / "ket_qua_truy_xuat_semcom.json").write_text(
        json.dumps(retrieval, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (OUT / "ket_qua_trich_doan_semcom.json").write_text(
        json.dumps(local, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    try:
        import matplotlib  # noqa: F401
    except ImportError:
        import subprocess

        subprocess.check_call([sys.executable, "-m", "pip", "install", "matplotlib", "-q"])
    try:
        import docx  # noqa: F401
    except ImportError:
        import subprocess

        subprocess.check_call([sys.executable, "-m", "pip", "install", "python-docx", "-q"])

    charts = plot_charts(retrieval, local, OUT)
    docx_path = write_word(retrieval, local, charts, OUT)
    print(json.dumps({"retrieval": retrieval["metrics"], "local": local["metrics"]}, ensure_ascii=False, indent=2))
    print(f"Word: {docx_path}")
    for chart in charts:
        print(f"Chart: {chart}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
