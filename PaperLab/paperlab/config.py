import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / os.getenv("PAPERLAB_DATA_DIR", "data")
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
LOCAL_EMBEDDING = Path(sys.prefix) / "minilm"
EMBEDDING_PATH = os.getenv("PAPERLAB_EMBEDDING_PATH") or (
    str(LOCAL_EMBEDDING) if (LOCAL_EMBEDDING / "modules.json").is_file() else EMBEDDING_MODEL
)
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"
MAX_PDF_SIZE = 35 * 1024**2
MAX_PDF_PAGES = 250

# Bộ demo chạy ứng dụng: truyền thông ngữ nghĩa + ứng dụng y sinh / thiết bị đeo.
# (filename, title, url)
DEMO_PAPERS = {
    "deepsc": (
        "2006.10685_DeepSC.pdf",
        "Deep Learning Enabled Semantic Communication Systems",
        "https://arxiv.org/abs/2006.10685",
    ),
    "ldeepsc": (
        "2007.11095_L-DeepSC.pdf",
        "A Lite Distributed Semantic Communication System for Internet of Things",
        "https://arxiv.org/abs/2007.11095",
    ),
    "survey_2022": (
        "2202.03705_SemCom_Survey.pdf",
        "A Survey on Semantic Communications for Intelligent Wireless Networks",
        "https://arxiv.org/abs/2202.03705",
    ),
    "survey_2025": (
        "2502.16468_SemCom_ToM_GenAI_DJSCC.pdf",
        (
            "A Contemporary Survey on Semantic Communications: "
            "Theory of Mind, Generative AI, and Deep Joint Source-Channel Coding"
        ),
        "https://arxiv.org/abs/2502.16468",
    ),
    "std_6g": (
        "2509.12758_SemCom_6G_Standardization.pdf",
        "Towards Native AI in 6G Standardization: The Roadmap of Semantic Communication",
        "https://arxiv.org/abs/2509.12758",
    ),
    "edge_sec": (
        "2411.18199_Semantic_Edge_SemCom.pdf",
        (
            "Semantic Edge Computing and Semantic Communications in 6G Networks: "
            "A Unifying Survey and Research Challenges"
        ),
        "https://arxiv.org/abs/2411.18199",
    ),
    "hywban": (
        "2404.16120_HyWBAN_Semantic_Security.pdf",
        (
            "Securing Hybrid Wireless Body Area Networks (HyWBAN): "
            "Advancements in Semantic Communications and Jamming Techniques"
        ),
        "https://arxiv.org/abs/2404.16120",
    ),
    "iscsc_ehealth": (
        "2510.11514_ISCSC_eHealth_Vital_Signs.pdf",
        (
            "Toward Efficient and Privacy-Aware eHealth Systems: "
            "An Integrated Sensing, Computing, and Semantic Communication Approach"
        ),
        "https://arxiv.org/abs/2510.11514",
    ),
    "iscsc_secure": (
        "2409.20453_EHealthcare_ISCSC_Security.pdf",
        (
            "E-Healthcare Systems: Integrated Sensing, Computing, and Semantic "
            "Communication with Physical Layer Security"
        ),
        "https://arxiv.org/abs/2409.20453",
    ),
    "esi_ecg": (
        "2405.19366_ECG_Semantic_Integrator.pdf",
        (
            "ECG Semantic Integrator (ESI): A Foundation ECG Model Pretrained "
            "with LLM-Enhanced Cardiological Text"
        ),
        "https://arxiv.org/abs/2405.19366",
    ),
}

# Bộ ACL cũ dùng cho evaluation/tests (không hiện trên nút demo ứng dụng).
EVAL_PAPERS = {
    "cohan": (
        "legacy/N18-2097.pdf",
        "A Discourse-Aware Attention Model for Abstractive Summarization of Long Documents",
        "https://aclanthology.org/N18-2097/",
    ),
    "lu": (
        "legacy/2020.emnlp-main.648.pdf",
        "Multi-XScience: A Large-scale Dataset for Extreme Multi-document Summarization of Scientific Articles",
        "https://aclanthology.org/2020.emnlp-main.648/",
    ),
}
