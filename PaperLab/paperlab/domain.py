import unicodedata
from dataclasses import dataclass


class PaperLabError(Exception):
    """Lỗi có thông báo phù hợp với giao diện."""


@dataclass(frozen=True)
class Article:
    id: str
    title: str
    filename: str
    pages: int
    text_pages: int
    chunks: int
    added_at: str


@dataclass(frozen=True)
class Chunk:
    id: str
    article_id: str
    title: str
    page: int
    ordinal: int
    section: str
    text: str


@dataclass(frozen=True)
class Criterion:
    key: str
    label: str
    query: str
    sections: tuple[str, ...]
    signals: str


# Sáu tiêu chí đọc theo hướng ứng dụng: định hướng → kỹ thuật → điều kiện áp dụng.
CRITERIA = (
    Criterion(
        "problem", "Bài toán và mục tiêu",
        "What concrete research problem, task, objective or practitioner need is addressed?",
        ("abstract", "introduction"),
        r"propos|address|lack|challeng|objective|aim |task |motivation|mục tiêu|vấn đề|đề xuất|bài toán",
    ),
    Criterion(
        "method", "Phương pháp dùng được",
        "What approach, architecture, algorithm or workflow do the authors propose, and which steps can be reused?",
        ("method",),
        r"model|encoder|decoder|attention|method|architect|approach|algorithm|pipeline|workflow|"
        r"phương pháp|mô hình|quy trình",
    ),
    Criterion(
        "evaluation", "Dữ liệu, chỉ số và đối chứng",
        "Which datasets, splits, benchmarks, baselines, metrics and experimental settings are used?",
        ("data", "evaluation"),
        r"dataset|corpus|benchmark|baseline|train|evaluation|metric|rouge|bleu|f1|"
        r"dữ liệu|đánh giá|thí nghiệm|đối chứng",
    ),
    Criterion(
        "results", "Kết quả và điều kiện",
        "What main findings and numerical results are reported, under which experimental conditions?",
        ("results", "evaluation", "conclusion"),
        r"outperform|result|better|improv|achiev|score|compared with|under the|"
        r"kết quả|cải thiện|trong điều kiện",
    ),
    Criterion(
        "limitations", "Hạn chế và rủi ro chuyển giao",
        "What explicit limitations, failure cases, threats to validity or caveats do the authors discuss?",
        ("limitations", "conclusion"),
        r"limitation|future work|in the future|weakness|drawback|cannot generalize|threats? to validity|"
        r"hạn chế|nghiên cứu tiếp|không khái quát",
    ),
    Criterion(
        "applicability", "Điều kiện áp dụng",
        "What assumptions, deployment conditions, resource needs or transfer requirements are stated for applying the method?",
        ("conclusion", "limitations", "method", "evaluation", "abstract"),
        r"in practice|real[- ]world|deploy|assumption|require|setting|practical|applicable|transfer|"
        r"computational cost|available upon request|github|"
        r"thực tế|giả định|triển khai|điều kiện|áp dụng|chi phí",
    ),
)


def canonical(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(text.split())
