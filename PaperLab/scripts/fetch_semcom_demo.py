"""Tải PDF arXiv về truyền thông ngữ nghĩa (+ y sinh / thiết bị đeo) vào demo/."""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"
MAX_PAGES = 250
MAX_BYTES = 35 * 1024**2

# 6 nền tảng SemCom + 4 ứng dụng y sinh / đeo theo dõi sức khỏe
PAPERS = [
    {
        "key": "deepsc",
        "arxiv": "2006.10685",
        "filename": "2006.10685_DeepSC.pdf",
        "title": "Deep Learning Enabled Semantic Communication Systems",
        "url": "https://arxiv.org/abs/2006.10685",
        "authors": ("Huiqiang Xie", "Zhijin Qin", "Geoffrey Ye Li", "Biing-Hwang Juang"),
        "year": 2021,
        "venue": "IEEE Transactions on Signal Processing",
        "group": "foundation",
    },
    {
        "key": "ldeepsc",
        "arxiv": "2007.11095",
        "filename": "2007.11095_L-DeepSC.pdf",
        "title": "A Lite Distributed Semantic Communication System for Internet of Things",
        "url": "https://arxiv.org/abs/2007.11095",
        "authors": ("Huiqiang Xie", "Zhijin Qin"),
        "year": 2020,
        "venue": "IEEE Journal on Selected Areas in Communications",
        "group": "foundation",
    },
    {
        "key": "survey_2022",
        "arxiv": "2202.03705",
        "filename": "2202.03705_SemCom_Survey.pdf",
        "title": "A Survey on Semantic Communications for Intelligent Wireless Networks",
        "url": "https://arxiv.org/abs/2202.03705",
        "authors": ("Sridhar Iyer", "Rajashri Khanai", "et al."),
        "year": 2022,
        "venue": "arXiv preprint",
        "group": "foundation",
    },
    {
        "key": "survey_2025",
        "arxiv": "2502.16468",
        "filename": "2502.16468_SemCom_ToM_GenAI_DJSCC.pdf",
        "title": (
            "A Contemporary Survey on Semantic Communications: "
            "Theory of Mind, Generative AI, and Deep Joint Source-Channel Coding"
        ),
        "url": "https://arxiv.org/abs/2502.16468",
        "authors": ("Loc X. Nguyen", "Avi Deb Raha", "Pyae Sone Aung", "Dusit Niyato", "Zhu Han", "Choong Seon Hong"),
        "year": 2025,
        "venue": "IEEE Communications Surveys & Tutorials",
        "group": "foundation",
    },
    {
        "key": "std_6g",
        "arxiv": "2509.12758",
        "filename": "2509.12758_SemCom_6G_Standardization.pdf",
        "title": "Towards Native AI in 6G Standardization: The Roadmap of Semantic Communication",
        "url": "https://arxiv.org/abs/2509.12758",
        "authors": (),
        "year": 2025,
        "venue": "arXiv preprint",
        "group": "foundation",
    },
    {
        "key": "edge_sec",
        "arxiv": "2411.18199",
        "filename": "2411.18199_Semantic_Edge_SemCom.pdf",
        "title": (
            "Semantic Edge Computing and Semantic Communications in 6G Networks: "
            "A Unifying Survey and Research Challenges"
        ),
        "url": "https://arxiv.org/abs/2411.18199",
        "authors": ("Milin Zhang", "Mohammad Abdi", "Venkat R. Dasari", "et al."),
        "year": 2024,
        "venue": "arXiv preprint",
        "group": "foundation",
    },
    {
        "key": "hywban",
        "arxiv": "2404.16120",
        "filename": "2404.16120_HyWBAN_Semantic_Security.pdf",
        "title": (
            "Securing Hybrid Wireless Body Area Networks (HyWBAN): "
            "Advancements in Semantic Communications and Jamming Techniques"
        ),
        "url": "https://arxiv.org/abs/2404.16120",
        "authors": (
            "Simone Soderi", "Mariella Sarestoniemi", "Syifaul Fuada",
            "Matti Hamalainen", "Marcos Katz", "Jari Iinatti",
        ),
        "year": 2024,
        "venue": "Digital Health and Wireless Solutions",
        "group": "biomed",
    },
    {
        "key": "iscsc_ehealth",
        "arxiv": "2510.11514",
        "filename": "2510.11514_ISCSC_eHealth_Vital_Signs.pdf",
        "title": (
            "Toward Efficient and Privacy-Aware eHealth Systems: "
            "An Integrated Sensing, Computing, and Semantic Communication Approach"
        ),
        "url": "https://arxiv.org/abs/2510.11514",
        "authors": (
            "Yinchao Yang", "Yahao Ding", "Zhaohui Yang", "Chongwen Huang",
            "Zhaoyang Zhang", "Dusit Niyato", "Mohammad Shikh-Bahaei",
        ),
        "year": 2025,
        "venue": "arXiv preprint",
        "group": "biomed",
    },
    {
        "key": "iscsc_secure",
        "arxiv": "2409.20453",
        "filename": "2409.20453_EHealthcare_ISCSC_Security.pdf",
        "title": (
            "E-Healthcare Systems: Integrated Sensing, Computing, and Semantic "
            "Communication with Physical Layer Security"
        ),
        "url": "https://arxiv.org/abs/2409.20453",
        "authors": (),
        "year": 2024,
        "venue": "arXiv preprint",
        "group": "biomed",
    },
    {
        "key": "esi_ecg",
        "arxiv": "2405.19366",
        "filename": "2405.19366_ECG_Semantic_Integrator.pdf",
        "title": (
            "ECG Semantic Integrator (ESI): A Foundation ECG Model Pretrained "
            "with LLM-Enhanced Cardiological Text"
        ),
        "url": "https://arxiv.org/abs/2405.19366",
        "authors": (),
        "year": 2024,
        "venue": "arXiv preprint",
        "group": "biomed",
    },
]


def download(arxiv_id: str, dest: Path) -> bytes:
    url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
    req = urllib.request.Request(url, headers={"User-Agent": "PaperLabDemoFetcher/1.0"})
    with urllib.request.urlopen(req, timeout=120) as response:
        payload = response.read()
    if not payload.startswith(b"%PDF"):
        raise RuntimeError(f"{arxiv_id}: không phải PDF hợp lệ")
    if len(payload) > MAX_BYTES:
        raise RuntimeError(f"{arxiv_id}: vượt giới hạn {MAX_BYTES // 1024**2} MB")
    dest.write_bytes(payload)
    return payload


def page_count(pdf: bytes) -> int:
    import pymupdf

    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        return document.page_count


def main() -> int:
    DEMO.mkdir(parents=True, exist_ok=True)
    catalog = []
    for paper in PAPERS:
        dest = DEMO / paper["filename"]
        print(f"Tải {paper['arxiv']} → {dest.name} …", flush=True)
        try:
            if dest.exists() and dest.stat().st_size > 10_000:
                pdf = dest.read_bytes()
                print("  đã có sẵn, bỏ qua tải lại", flush=True)
            else:
                pdf = download(paper["arxiv"], dest)
            pages = page_count(pdf)
            if pages > MAX_PAGES:
                dest.unlink(missing_ok=True)
                print(f"  bỏ: {pages} trang > {MAX_PAGES}", flush=True)
                continue
            digest = hashlib.sha256(pdf).hexdigest()
            entry = {**paper, "pages": pages, "sha256": digest, "bytes": len(pdf)}
            catalog.append(entry)
            print(f"  OK · {pages} trang · {len(pdf) / 1024:.0f} KB · {digest[:12]}…", flush=True)
        except Exception as error:
            print(f"  LỖI: {error}", flush=True)
    if len(catalog) < 8:
        print(f"Chỉ tải được {len(catalog)} bài — cần ≥ 8.", file=sys.stderr)
        return 1
    (DEMO / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nĐã lưu {len(catalog)} bài vào {DEMO / 'catalog.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
