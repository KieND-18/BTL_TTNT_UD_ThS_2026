import csv
import io
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

from .domain import Article, Chunk, Criterion, PaperLabError
from .local import MEASUREMENT, TABLE_ROW, excerpts
from .rag import Evidence
from .store import PaperStore

MAX_MATRIX_PAPERS = 6
MISSING_MATRIX_EVIDENCE = "Chưa tìm thấy trích đoạn"

MATRIX_CRITERIA = (
    Criterion(
        "objective", "Bài toán nghiên cứu",
        "What problem, research question, objective or task do the authors address?",
        ("abstract", "introduction"),
        r"\b(?:propos\w+|objective|research question|research gap|task|challenge|aims?)\b|vấn đề|mục tiêu",
    ),
    Criterion(
        "method", "Phương pháp và thiết kế",
        "What study design, proposed model, experimental method or analysis technique did the authors use?",
        ("method", "abstract"),
        r"\b(?:method\w*|model\w*|framework|design|approach|architectur\w+|algorithm\w*|procedure|protocol)\b"
        r"|phương pháp|thiết kế",
    ),
    Criterion(
        "data", "Dữ liệu và quy trình",
        "What data source, cohort, sample, split or experiment protocol was used?",
        ("data", "evaluation", "method"),
        r"\b(?:dataset\w*|corpus|cohort\w*|participant\w*|split|sample\w*|protocol|test set|training data)\b"
        r"|dữ liệu|đối tượng|bộ kiểm thử|cỡ mẫu",
    ),
    Criterion(
        "metrics", "Chỉ số và đối chứng",
        "Which evaluation metrics, outcomes, benchmarks, baselines or controls were used to assess the approach?",
        ("evaluation", "results"),
        r"\b(?:metric\w*|baseline\w*|accuracy|precision|recall|F1|ROUGE|BLEU|AUC|RMSE|control group)\b"
        r"|chỉ số|đối chứng|độ chính xác",
    ),
    Criterion(
        "results", "Kết quả chính",
        "What are the reported findings, outcomes, numerical results, or comparisons to a baseline?",
        ("results", "evaluation", "conclusion", "abstract"),
        r"\b(?:outperform\w*|result\w*|improv\w+|achiev\w+|increas\w+|reduc\w+|effect size|confidence interval)\b"
        r"|kết quả|cải thiện|đạt được",
    ),
    Criterion(
        "limitations", "Hạn chế và rủi ro chuyển giao",
        "What limitations, threats to validity, failure cases or transfer caveats did the authors explicitly report?",
        ("limitations", "conclusion"),
        r"\b(?:limitation\w*|shortcoming\w*|threats? to validity|future work|cannot generalize|"
        r"limited to|in practice|real[- ]world|copyright restrictions)\b"
        r"|hạn chế|nguy cơ sai lệch|chuyển giao|hướng nghiên cứu tiếp",
    ),
    Criterion(
        "reproducibility", "Tài nguyên tái lập",
        "Where can the study's source code, dataset, artifact or materials be obtained, or are they unavailable?",
        ("method", "data", "evaluation", "appendix"),
        r"github\.com|gitlab\.com|bitbucket\.org|zenodo\.org|huggingface\.co|osf\.io|figshare\.com"
        r"|\b(?:source code|data availability|code availability|publicly available|available upon request)\b"
        r"|mã nguồn|công bố dữ liệu|có thể tải",
    ),
)

_SPECIFIC_CUES = {
    "objective": r"\b(?:we (?:aim|propose|present|address|introduce)|this study (?:aims|investigates)|research question)\b"
    r"|nghiên cứu này nhằm|chúng tôi đề xuất",
    "method": r"\b(?:we (?:develop|design|implement|construct|use|employ)|our (?:method|model|approach)|"
    r"construction protocol|randomi[sz]ed trial|case study|retrospective study)\b"
    r"|chúng tôi (?:sử dụng|xây dựng|đề xuất)",
    "data": r"\b(?:we (?:collect|construct|use|evaluate on)|held-out|train(?:ing)? and test|"
    r"samples? were|participants? were|collected from|created by combining|test set|training data)\b"
    r"|tập dữ liệu|chia tập|thu thập từ",
    "metrics": r"\b(?:ROUGE|BLEU|F1|AUC|RMSE|control group|baseline methods?|baselines?|"
    r"we (?:measure|report)|evaluation metric)\b|chỉ số đánh giá|nhóm đối chứng",
    "results": r"\b(?:we (?:find|show|observe)|results (?:show|indicate|suggest)|"
    r"outperform\w*|significant\w*|achieved)\b|kết quả cho thấy",
    "limitations": r"\b(?:limitation\w*|shortcoming\w*|threats? to validity|future work|"
    r"cannot (?:be generalized|generalize)|limited to|copyright restrictions)\b|hạn chế|hướng nghiên cứu tiếp",
    "reproducibility": r"github\.com|gitlab\.com|bitbucket\.org|zenodo\.org|huggingface\.co|osf\.io|figshare\.com"
    r"|\b(?:code|dataset|data|artifact|materials)\b.{0,90}\b(?:available|released|public|provided)\b"
    r"|\bavailable upon request\b|(?:mã nguồn|dữ liệu).{0,80}(?:công khai|cung cấp|tải xuống|khả dụng)",
}
_COMPILED_SIGNALS = {criterion.key: re.compile(criterion.signals, re.I) for criterion in MATRIX_CRITERIA}
_COMPILED_CUES = {key: re.compile(signal, re.I) for key, signal in _SPECIFIC_CUES.items()}
_EXPLICIT_ONLY = {"limitations", "reproducibility"}
_ARTIFACT_LOCATION = re.compile(
    r"\bhttps?://(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org|zenodo\.org|huggingface\.co|"
    r"osf\.io|figshare\.com)/", re.I
)
_TERMINAL_PUNCTUATION = re.compile(r"[.!?][\"'”’)]*\d{0,2}$")
_STUDY_AUTHOR = re.compile(r"\b(?:we|our|this (?:work|study|paper)|chúng tôi|nghiên cứu này)\b", re.I)
_BACKGROUND = re.compile(
    r"^(?:(?:prior|previous|earlier|existing|other) (?:work|research|studies)|"
    r"researchers have|in earlier work|các nghiên cứu trước)\b", re.I
)
_METRIC_SETUP = re.compile(
    r"\b(?:we (?:report|measure|evaluate)|evaluation (?:metric|was (?:done|performed|carried out))|"
    r"metrics? (?:used|include)|(?:ROUGE|BLEU|F1) results on)\b|đánh giá bằng", re.I
)


@dataclass(frozen=True)
class MatrixCell:
    quote: str
    source: Chunk


@dataclass(frozen=True)
class MatrixRow:
    article: Article
    cells: dict[str, MatrixCell | None]


@dataclass(frozen=True)
class EvidenceMatrix:
    criteria: tuple[Criterion, ...]
    rows: tuple[MatrixRow, ...]


def _cell(
    criterion: Criterion, segments: list[tuple[Chunk, str]], ranked: list[Chunk], evidence: Evidence
) -> MatrixCell | None:
    ranks = {chunk.id: index for index, chunk in enumerate(ranked)}
    signals = _COMPILED_SIGNALS[criterion.key]
    specific = _COMPILED_CUES[criterion.key]
    candidates: list[tuple[float, Chunk, str]] = []
    for chunk, excerpt in segments:
        if _BACKGROUND.search(excerpt):
            continue
        artifact = criterion.key == "reproducibility" and bool(_ARTIFACT_LOCATION.search(excerpt))
        table = criterion.key in {"data", "metrics", "results"} and bool(TABLE_ROW.search(excerpt))
        if not artifact and not table and not _TERMINAL_PUNCTUATION.search(excerpt):
            continue
        matches = signals.findall(excerpt)
        precise = bool(specific.search(excerpt))
        in_section = chunk.section in criterion.sections
        if criterion.key in _EXPLICIT_ONLY and not precise:
            continue
        if not precise and (not matches or not in_section):
            continue
        relevance = 1.8 / (1 + ranks[chunk.id]) if chunk.id in ranks else 0.0
        score = 3 * precise + 1.5 * in_section + min(len(matches), 3) + relevance
        score += 5 * artifact + 0.35 * excerpt[0].isupper()
        score += 1.2 * bool(_STUDY_AUTHOR.search(excerpt))
        if criterion.key == "metrics" and _METRIC_SETUP.search(excerpt):
            score += 2
        if criterion.key == "results" and chunk.section in {"results", "evaluation"} and MEASUREMENT.search(excerpt):
            score += 1
        candidates.append((score, chunk, excerpt))

    if not candidates:
        return None
    _, chunk, excerpt = max(candidates, key=lambda item: (item[0], -item[1].ordinal, len(item[2])))
    allowed = evidence.add([chunk])
    verified = evidence.excerpt((chunk.id, excerpt), allowed)
    if verified is None:
        return None
    return MatrixCell(quote=verified.references[0].quote, source=chunk)


def build_evidence_matrix(store: PaperStore, article_ids: Sequence[str]) -> EvidenceMatrix:
    """Tìm trích đoạn theo từng tiêu chí và từng PDF trên máy."""
    ids = tuple(article_ids)
    if not 2 <= len(ids) <= MAX_MATRIX_PAPERS or len(set(ids)) != len(ids):
        raise PaperLabError(f"Hãy chọn từ 2 đến {MAX_MATRIX_PAPERS} bài báo khác nhau.")
    articles = {article.id: article for article in store.list_articles()}
    if any(article_id not in articles for article_id in ids):
        raise PaperLabError("Hãy chọn bài báo hiện có trong thư viện.")

    rows = []
    queries = [criterion.query for criterion in MATRIX_CRITERIA]
    for article_id in ids:
        article = articles[article_id]
        ranked = store.search_many(queries, (article_id,), limit=6)
        chunks = store.readable_chunks(article_id)
        segments = [
            (chunk, excerpt)
            for chunk in chunks
            if chunk.article_id == article_id and 1 <= chunk.page <= article.pages
            and chunk.section not in {"related", "references"}
            for excerpt in excerpts(chunk.text, group_table_rows=True)
            if len(excerpt) >= 38
        ]
        evidence = Evidence()
        cells = {
            criterion.key: _cell(criterion, segments, candidates, evidence)
            for criterion, candidates in zip(MATRIX_CRITERIA, ranked, strict=True)
        }
        rows.append(MatrixRow(article, cells))
    return EvidenceMatrix(MATRIX_CRITERIA, tuple(rows))


def _spreadsheet_text(value: str) -> str:
    for char in unicodedata.normalize("NFKC", value):
        if char in "=+-@\t\r\n":
            return "(văn bản) " + value
        if not char.isspace() and unicodedata.category(char) != "Cf":
            break
    return value


def export_matrix_csv(matrix: EvidenceMatrix) -> bytes:
    """Xuất mỗi bài thành một hàng, kèm nguồn cho từng ô bằng chứng."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_ALL)
    headers = ["Bài báo", "Tệp PDF", "Mã bài"]
    for criterion in matrix.criteria:
        headers.extend((criterion.label, f"{criterion.label} · Trang PDF", f"{criterion.label} · Mã đoạn"))
    writer.writerow(headers)

    for row in matrix.rows:
        values = [_spreadsheet_text(row.article.title), _spreadsheet_text(row.article.filename),
                  _spreadsheet_text(row.article.id)]
        for criterion in matrix.criteria:
            cell = row.cells[criterion.key]
            if cell is None:
                values.extend((MISSING_MATRIX_EVIDENCE, "", ""))
            else:
                values.extend((_spreadsheet_text(cell.quote), str(cell.source.page), _spreadsheet_text(cell.source.id)))
        writer.writerow(values)
    return buffer.getvalue().encode("utf-8-sig")
