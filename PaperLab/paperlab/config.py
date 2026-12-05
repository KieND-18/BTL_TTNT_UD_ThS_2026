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

DEMO_PAPERS = {
    "cohan": (
        "N18-2097.pdf",
        "A Discourse-Aware Attention Model for Abstractive Summarization of Long Documents",
        "https://aclanthology.org/N18-2097/",
    ),
    "lu": (
        "2020.emnlp-main.648.pdf",
        "Multi-XScience: A Large-scale Dataset for Extreme Multi-document Summarization of Scientific Articles",
        "https://aclanthology.org/2020.emnlp-main.648/",
    ),
}
