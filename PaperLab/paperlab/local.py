import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from .domain import Chunk, Criterion, canonical

STOP_WORDS = set("""
a an the how which does when where what is are in for that did do and of on this about to its
were was it them they these their with by from author authors use used using report reported
paper study article respectively each both one two main give given get say says mention
bai bao tac gia gi nao la cac co tai tren trong voi dua dung su dung duoc bao nhieu
cua cho hay va nhung ra nhu the nao tung ve khong may mot hai ca toi nho luc khi
cung giup ten sao con nay nhom ho lay lam ra bang nhu da dat ban o de gom
""".split())
ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{2,}(?:-[A-Z0-9]+)*\b")
GENERIC_ACRONYMS = {"pdf", "ai", "rag"}
QUANTITY = re.compile(r"how (?:many|much)|what.*(?:size|score|value|length)|highest|bao nhieu|so luong|cao nhat")
MEASUREMENT = re.compile(
    r"\b\d+(?:[.,/]\d+)+\b|\b\d+\s*(?:%|(?:points?|tokens?|pairs?|samples?|examples?|words?|trang|mẫu)\b)"
)
TABLE_ROW = re.compile(r"\d+[.,]\d+\s+-?\d+[.,]\d+")


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    return "".join(char for char in text if not unicodedata.combining(char))


def _tokenize(text: str) -> list[str]:
    words = re.findall(r"[^\W_]+", fold(text))
    return [
        word.removesuffix("s") if len(word) > 4 and word.endswith("s")
        and not word.endswith(("ss", "ous", "ies", "ics")) else word
        for word in words
    ]


def keywords(text: str) -> set[str]:
    return {word for word in _tokenize(text) if len(word) > 2 and word not in STOP_WORDS}


@dataclass(frozen=True)
class Intent:
    question: str
    phrases: tuple[str, ...]


INTENTS = (
    Intent(r"research problem|muc tieu|van de|motivation|why did", (
        "we propose", "we introduce", "this work", "challenging task", "main contribution",
    )),
    Intent(r"repositor|data source|du lieu goc|nguon nao|nguon du lieu|data collect|gather", (
        "data source", "dataset collected", "collected from", "scientific repositories", "created by combining",
    )),
    Intent(r"du lieu|dataset|corpus|benchmark|cohort", (
        "dataset", "corpus", "benchmark", "collection",
    )),
    Intent(r"evaluation|metric|chi so|danh gia|do luong", (
        "evaluation metric", "evaluation scores", "experiment", "performance",
    )),
    Intent(r"split|huan luyen|kiem thu|xac thuc|validation|test set|training set", (
        "train and test", "train validation test", "validation data", "test set", "training dataset",
    )),
    Intent(r"phuong phap|mo hinh|kien truc|what model|approach|architecture", (
        "we propose", "our model", "our approach", "algorithm", "architecture", "we construct",
    )),
    Intent(r"ma hoa|giai ma|encod|decod", (
        "hierarchical encoder", "attention decoder", "encoding", "decoding", "encoder", "decoder",
    )),
    Intent(r"han che|bo sot|limitation|future work|weakness|drawback", (
        "limitation", "future work", "not captured", "cannot", "difficult",
    )),
    Intent(r"ket qua|cao nhat|highest|improve|outperform|finding|best|conclusion", (
        "outperforms", "improvement", "results", "observed", "scores", "best performance",
    )),
    Intent(r"so sanh|baseline|compared", (
        "baseline", "outperforms", "comparison", "scores", "table",
    )),
    Intent(r"tham chieu|references|cited|related work|abstract|tom tat|summar", (
        "target summary", "abstracts", "cited references", "related work", "summarization",
    )),
    Intent(r"tieu de|section headings|cau truc|discourse", (
        "section headings", "document structure", "discourse information", "text representation",
    )),
    Intent(r"doi sang|chuyen.*van ban|convert|preproces", (
        "convert to plain text", "converted", "data cleaning", "normalization",
    )),
    Intent(r"beam|generation length|do dai sinh|giai ma", (
        "beam search", "decoding process", "generation length", "length in tokens",
    )),
    Intent(r"nguoi cham|thu cong|manually|human judg|human eval", (
        "human judges", "human evaluation", "pairs sampled", "quality score", "evaluators",
    )),
    Intent(r"tap kiem thu|test size|how many|bao nhieu|what.*size|so luong", (
        "statistics", "number", "count", "test set", "examples",
    )),
)


@dataclass(frozen=True)
class LocalQuery:
    words: set[str]
    required: set[str]
    intents: tuple[Intent, ...]
    expansion: str
    primary: bool
    quantity: bool
    table: str

    @classmethod
    def parse(cls, question: str):
        normalized = fold(question)
        words = keywords(question)
        required = {
            acronym.split("-")[0].casefold() for acronym in ACRONYM.findall(question)
            if acronym.split("-")[0].casefold() not in GENERIC_ACRONYMS
        } if not question.isupper() else set()
        if re.search(r"\btieng viet\b|\bvietnamese\b", normalized):
            required.add("vietnamese")
        intents = tuple(intent for intent in INTENTS if re.search(intent.question, normalized))
        # Focus on the first recognized vocabulary groups to keep the embedding query short.
        expansion = " ".join(dict.fromkeys(
            phrase for intent in intents[:5] for phrase in intent.phrases[:3]
        ))
        if expansion and required:
            expansion += " " + " ".join(sorted(required))
        primary = bool(re.search(r"research problem|muc tieu|van de nghien cuu|objective", normalized))
        table = re.search(r"\b(?:table|bang)\s+(\d+)\b", normalized)
        return cls(words, required, intents, expansion, primary, bool(QUANTITY.search(normalized)),
                   table[1] if table else "")

    @property
    def weights(self) -> dict[str, float]:
        weights = dict.fromkeys(keywords(self.expansion), 0.55)
        weights.update(dict.fromkeys(self.words, 1.0))
        weights.update(dict.fromkeys(self.required, 1.9))
        return weights


def _table_context(chunks: list[Chunk], table: str) -> set[str]:
    if not table:
        return set()
    caption = re.compile(rf"(?:^|\n\n)(?:table|bang)\s+{table}\s*[:.]", re.I)
    anchors = {(chunk.page, chunk.ordinal) for chunk in chunks if caption.search(fold(chunk.text))}
    return {chunk.id for chunk in chunks
            if any((chunk.page, chunk.ordinal + offset) in anchors for offset in range(3))}


def rank_chunks(
    profile: LocalQuery, chunks: list[Chunk], dense: list[list[Chunk]], limit: int
) -> tuple[list[Chunk], bool]:
    """Gộp hạng cosine và BM25. Trả cờ thiếu thuật ngữ bắt buộc để hỗ trợ từ chối."""
    vocab = profile.weights
    terms_by_chunk = [Counter(_tokenize(chunk.text)) for chunk in chunks]
    doc_freq = Counter(word for terms in terms_by_chunk for word in vocab if word in terms)
    doc_count = len(chunks) or 1
    avg_len = sum(terms.total() for terms in terms_by_chunk) / doc_count or 1
    idf = {word: math.log1p((doc_count - freq + 0.5) / (freq + 0.5)) for word, freq in doc_freq.items()}
    lexical = []
    for chunk, terms in zip(chunks, terms_by_chunk, strict=True):
        norm = 1.2 * (0.25 + 0.75 * terms.total() / avg_len)
        score = sum(vocab[word] * idf[word] * (2.2 * terms[word]) / (terms[word] + norm)
                    for word in sorted(idf.keys() & terms.keys()))
        if score:
            lexical.append((score, chunk))
    lexical.sort(key=lambda item: (-item[0], item[1].ordinal))

    scores: dict[str, float] = {}
    pool: dict[str, Chunk] = {}
    sources = [(1.0, dense[0]), (1.15, [chunk for _, chunk in lexical[:limit * 3]])]
    if len(dense) > 1:
        sources.append((0.55, dense[1]))
    for weight, candidates in sources:
        for rank, chunk in enumerate(candidates, 1):
            score = weight / (10 + rank)
            scores[chunk.id] = scores.get(chunk.id, 0) + score
            pool[chunk.id] = chunk

    table_context = _table_context(chunks, profile.table)
    if table_context:
        for chunk in chunks:
            if chunk.id in table_context:
                pool[chunk.id] = chunk
                scores.setdefault(chunk.id, 0.0)
    for key, chunk in pool.items():
        if profile.primary and chunk.section in {"abstract", "introduction"}:
            scores[key] += 0.042
        if profile.quantity and MEASUREMENT.search(chunk.text):
            scores[key] += 0.016
    ordered = sorted(pool.values(), key=lambda chunk: (
        chunk.id not in table_context, -scores[chunk.id], chunk.ordinal
    ))
    return ordered[:limit], not profile.required <= doc_freq.keys()


def excerpts(text: str, group_table_rows: bool = False) -> list[str]:
    parts = re.split(r"(?<=[!?])\s+|(?<=\.)\s+(?=[A-ZÀ-Ỹ0-9“\[])|\n\n", text)
    if group_table_rows:
        grouped: list[str] = []
        for part in parts:
            if grouped and TABLE_ROW.search(grouped[-1]) and TABLE_ROW.search(part):
                grouped[-1] += " " + part
            else:
                grouped.append(part)
        parts = grouped
    options = []
    for part in parts:
        part = " ".join(part.split())
        while len(part) > 480:
            head = part[:480].rsplit(" ", 1)[0]
            options.append(head)
            part = part[max(1, len(head) - 65):].split(" ", 1)[-1]
        if len(part) >= 22 and any(char.isalpha() for char in part):
            options.append(part)
    return options


def _intent_hits(text: str, intents: tuple[Intent, ...]) -> set[int]:
    text = " " + " ".join(_tokenize(text)) + " "
    return {index for index, intent in enumerate(intents)
            if any(" " + " ".join(_tokenize(phrase)) + " " in text for phrase in intent.phrases)}


@dataclass(frozen=True)
class _ExcerptCandidate:
    score: float
    rank: int
    chunk_id: str
    text: str
    intents: set[int]
    table_measurement: bool


def answer_excerpts(profile: LocalQuery, chunks: list[Chunk]) -> list[tuple[str, str]]:
    weights = profile.weights
    candidates = []
    table_context = _table_context(chunks, profile.table)
    for rank, chunk in enumerate(chunks):
        table_quantities = profile.quantity and chunk.id in table_context
        for sentence in excerpts(chunk.text, group_table_rows=table_quantities):
            words = keywords(sentence)
            explicit = profile.required & words
            direct = profile.words & words
            hits = _intent_hits(sentence, profile.intents)
            score = sum(weights[word] for word in sorted(words & weights.keys())) + len(hits) * 1.4
            has_measurement = MEASUREMENT.search(sentence) is not None
            table_measurement = table_quantities and has_measurement
            if has_measurement and profile.quantity:
                score += 2.8
            if profile.primary and chunk.section in {"abstract", "introduction"}:
                score += 1.5
            if (explicit or direct or hits or table_measurement) and score >= 1.8:
                candidates.append(_ExcerptCandidate(score, rank, chunk.id, sentence, hits, table_measurement))
    seen = set()
    covered = set()
    used_chunks = set()
    selected = []
    for _ in range(3):
        if not candidates:
            break
        item = max(candidates, key=lambda candidate: (
            candidate.table_measurement and candidate.chunk_id not in used_chunks,
            candidate.table_measurement,
            candidate.score + 1.9 * len(candidate.intents - covered),
            -candidate.rank,
        ))
        selected.append((item.chunk_id, item.text))
        covered |= item.intents
        used_chunks.add(item.chunk_id)
        seen.add(canonical(item.text))
        candidates = [row for row in candidates if canonical(row.text) not in seen]
    return selected


CRITERION_CUES = {
    "problem": r"\bwe (?:propose|introduce|address)|challenging task|research problem|mục tiêu|bài toán",
    "method": r"\bwe (?:propose|introduce|construct|design|combine)|our (?:encoder|model|approach|dataset|pipeline)|chúng tôi đề xuất",
    "evaluation": r"evaluation metric|\bdatasets? collected|rouge|baseline|\bvalidation and test|chỉ số đánh giá|đối chứng",
    "results": r"significantly outperform|main results|\bwe (?:observe|find)|show that|\b\d+\.\d+\b|đạt được",
    "limitations": r"future work|\bnot captured|\bnot available|\bwere unavailable|our limitation|unaddressed|"
                   r"threats? to validity|cannot generalize|hạn chế",
    "applicability": r"\bin practice\b|real[- ]world|deploy(?:ment)?|assumption|computational (?:cost|resources)|"
                     r"available upon request|github\.com|áp dụng|triển khai|giả định|điều kiện",
}


def criterion_excerpt(criterion: Criterion, chunks: list[Chunk]) -> tuple[str, str] | None:
    candidates = []
    for rank, chunk in enumerate(chunks):
        for sentence in excerpts(chunk.text):
            if len(sentence) < 48:
                continue
            matches = re.findall(criterion.signals, sentence, re.I)
            strong = bool(re.search(CRITERION_CUES[criterion.key], sentence, re.I))
            if not matches and not strong:
                continue
            if criterion.key in {"limitations", "applicability"} and not strong:
                continue
            score = min(len(matches), 2) + 2.5 * strong + 1.4 * (chunk.section in criterion.sections)
            if chunk.section == "related":
                score -= 1.5
            candidates.append((score, -rank, chunk.id, sentence))
    if not candidates:
        return None
    _, _, chunk_id, sentence = max(candidates)
    return chunk_id, sentence
