import re
from dataclasses import dataclass, replace
from itertools import zip_longest

from pydantic import BaseModel

from .domain import CRITERIA, Article, Chunk, Criterion, PaperLabError, canonical
from .provider_base import ProviderError, StructuredModel
from .local import LocalQuery, answer_excerpts, criterion_excerpt, keywords, rank_chunks
from .prompts import prompt_instruction
from .store import PaperStore

BASE_K = 4
FOLLOWUP_K = 3
LOCAL_K = 7
MAX_CORPUS_PAPERS = 6
CORPUS_BASE_K = 3
CORPUS_FOLLOWUP_K = 2
NO_EVIDENCE = "Chưa tìm thấy đủ bằng chứng trong tài liệu đã chọn."
PLAN_FALLBACK_NOTE = "Bước lập truy vấn bổ sung không hợp lệ. Đã dùng kết quả lượt đầu."
MAX_QUERY_CHARS = 250
MAX_FACET_CHARS = 350
FOLLOWUP_REFERENCE = re.compile(
    r"^còn\b|\b(?:điều đó|kết quả đó|phương pháp đó|mô hình đó|chỉ số đó|"
    r"this result|that method|that model|those results)\b", re.I,
)

PLAN_TASK = """Đánh giá bộ bằng chứng tìm ở lượt đầu đối với từng phần của question.
Nếu thiếu một dữ kiện cần để trả lời, đặt search_again=true, ghi một câu ngắn
mô tả dữ kiện thiếu vào missing_facet và đặt query là truy vấn tập trung (tối đa
250 ký tự) theo ngôn ngữ của bài báo, thường là tiếng Anh. Hệ thống chỉ tìm trong
chính bài đã chọn. Nếu các phần đã được chứng minh, đặt search_again=false và
trả query rỗng. Chỉ đưa ra quyết định truy xuất chứ không trả lời câu hỏi."""
CORPUS_PLAN_TASK = """Đánh giá bằng chứng cho từng ý của question trong nhóm bài papers.
Khi cần tìm thêm, đặt search_again=true và nêu một truy vấn tập trung, tối đa 250
ký tự, trong query. article_ids phải chứa các mã P của những bài cần tìm từ papers.
Ghi thông tin còn thiếu trong missing_facet. Nếu bằng chứng đã đủ, đặt
search_again=false, với query rỗng và article_ids rỗng."""
CORPUS_QA_TASK = """Trả lời question bằng tối đa mười nhận định có dẫn chứng.
Trước mỗi nhận định, nêu rõ bài báo hoặc nhóm bài mà nhận định đề cập.
article_ids liệt kê chính xác mã P của các bài được dùng trong nhận định.
Nếu đối chiếu hoặc tổng hợp nhiều bài, đặt cross_paper=true và dẫn chứng từ
từng bài đó. Nếu nhận định về một bài, đặt cross_paper=false và chỉ dẫn bài đó.
Khi đối chiếu kết quả, ghi rõ tập dữ liệu, thước đo và thiết lập nếu nguồn có nêu.
Không xếp hạng kết quả dựa trên những thước đo, tập dữ liệu hoặc thiết lập khác nhau.
Phân biệt nội dung tác giả báo cáo với kết luận tổng hợp của bạn. Ghi phần thiếu
bằng chứng vào missing. previous_question chỉ giúp hiểu tham chiếu."""
SUMMARY_TASK = """Tóm tắt bài báo theo đúng các criterion được cung cấp (định hướng,
kỹ thuật và điều kiện áp dụng). Trả một claim ngắn cho mỗi criterion. Bằng chứng
của mỗi criterion chỉ được lấy từ sources của chính mục đó. Với hạn chế và điều
kiện áp dụng, chỉ dùng nội dung tác giả nêu rõ trong nguồn."""
COMPARE_TASK = """So sánh hai bài báo theo đúng các criterion được cung cấp.
Mỗi hàng gồm một claim a về bài A, một claim b về bài B, và một claim difference
đối chiếu trực tiếp hai bài. Claim a và b chỉ được dẫn từ tập tương ứng. Claim
difference phải dẫn cả hai bài, so sánh đúng cùng tiêu chí, và không xếp hạng
khi các thiết lập đánh giá khác nhau. Khi thiếu bằng chứng ở một bài, trả null
cho difference."""
TRANSLATE_TASK = """Dịch các đoạn PDF khoa học từ tiếng Anh sang tiếng Việt.
Mỗi phần tử trong passages có source_id và text gốc. Trả về đúng các source_id đó.
translation là bản dịch tiếng Việt trung thành với text gốc, giữ nguyên tên riêng,
tên mô hình, tập dữ liệu và chỉ số đánh giá bằng tiếng Anh khi cần.
Không thêm nhận xét, tiêu đề hay nội dung không có trong đoạn gốc."""

READING_SECTIONS = (
    ("abstract", "Abstract"),
    ("introduction", "Introduction"),
    ("related", "Related Work"),
    ("method", "Method"),
    ("data", "Data"),
    ("evaluation", "Evaluation"),
    ("results", "Results"),
    ("limitations", "Limitations"),
    ("conclusion", "Conclusion"),
    ("other", "Nội dung (chưa tách mục)"),
)
READING_SECTION_LABELS = dict(READING_SECTIONS)
DEFAULT_TRANSLATE_SECTIONS = ("abstract", "introduction", "conclusion")
MAX_TRANSLATE_CHUNKS = 10
MAX_CHUNKS_PER_SECTION = 3


class Reference(BaseModel):
    source_id: str
    quote: str


class Claim(BaseModel):
    text: str
    references: list[Reference]


class Plan(BaseModel):
    search_again: bool
    missing_facet: str
    query: str


class AnswerOutput(BaseModel):
    claims: list[Claim]
    missing: list[str]


class CorpusPlan(Plan):
    article_ids: list[str]


class CorpusClaim(Claim):
    article_ids: list[str]
    cross_paper: bool


class CorpusAnswerOutput(BaseModel):
    claims: list[CorpusClaim]
    missing: list[str]


class SummaryItem(BaseModel):
    criterion: str
    claim: Claim | None


class SummaryOutput(BaseModel):
    items: list[SummaryItem]


class ComparisonItem(BaseModel):
    criterion: str
    a: Claim | None
    b: Claim | None
    difference: Claim | None


class ComparisonOutput(BaseModel):
    items: list[ComparisonItem]


class TranslatedPassage(BaseModel):
    source_id: str
    translation: str


class TranslationOutput(BaseModel):
    passages: list[TranslatedPassage]


@dataclass(frozen=True)
class AnswerResult:
    claims: list[Claim]
    missing: list[str]
    sources: dict[str, Chunk]
    initial: tuple[str, ...]
    additional: tuple[str, ...]
    followup_query: str = ""
    missing_facet: str = ""
    trace_note: str = ""


@dataclass(frozen=True)
class SummaryResult:
    items: list[SummaryItem]
    sources: dict[str, Chunk]


@dataclass(frozen=True)
class ComparisonResult:
    items: list[ComparisonItem]
    sources: dict[str, Chunk]


@dataclass(frozen=True)
class TranslationUnit:
    label: str
    section: str
    section_label: str
    original: str
    translation: str
    chunk: Chunk


@dataclass(frozen=True)
class TranslationResult:
    units: tuple[TranslationUnit, ...]
    sources: dict[str, Chunk]
    sections: tuple[str, ...]
    translated: bool


class Evidence:
    def __init__(self):
        self.sources: dict[str, Chunk] = {}
        self._labels: dict[str, str] = {}

    def add(self, chunks: list[Chunk]) -> tuple[str, ...]:
        labels = []
        for chunk in chunks:
            if chunk.id not in self._labels:
                name = f"S{len(self.sources) + 1}"
                self._labels[chunk.id] = name
                self.sources[name] = chunk
            labels.append(self._labels[chunk.id])
        return tuple(labels)

    def prompt(self, labels: tuple[str, ...], paper_aliases: dict[str, str] | None = None) -> list[dict]:
        result = []
        for label in labels:
            chunk = self.sources[label]
            item = {"source_id": label, "page": chunk.page, "section": chunk.section, "text": chunk.text}
            if paper_aliases is not None:
                item["article_id"] = paper_aliases[chunk.article_id]
            result.append(item)
        return result

    def reference_matches(self, ref: Reference, allowed: tuple[str, ...]) -> bool:
        chunk = self.sources.get(ref.source_id)
        if ref.source_id not in allowed or chunk is None:
            return False
        quote = canonical(ref.quote)
        return 16 <= len(quote) <= 500 and quote in canonical(chunk.text)

    def verify(
        self, claim: Claim | None, allowed: tuple[str, ...], required_articles: set[str] | None = None
    ) -> Claim | None:
        if not claim or not claim.text.strip() or not claim.references:
            return None
        references = []
        seen = set()
        papers = set()
        for ref in claim.references:
            if not self.reference_matches(ref, allowed):
                return None
            identity = (ref.source_id, canonical(ref.quote))
            if identity not in seen:
                references.append(ref)
                seen.add(identity)
            papers.add(self.sources[ref.source_id].article_id)
        if required_articles and not required_articles <= papers:
            return None
        return Claim(text=claim.text.strip(), references=references)

    def excerpt(self, match: tuple[str, str], allowed: tuple[str, ...]) -> Claim | None:
        chunk_id, text = match
        claim = Claim(text=text, references=[Reference(source_id=self._labels[chunk_id], quote=text)])
        return self.verify(claim, allowed)


def _local_criterion(criterion: Criterion, labels: tuple[str, ...], evidence: Evidence) -> Claim | None:
    match = criterion_excerpt(criterion, [evidence.sources[label] for label in labels])
    return evidence.excerpt(match, labels) if match else None


def validate_question(question: str) -> str:
    question = question.strip()
    if not 3 <= len(question) <= 1200:
        raise PaperLabError("Nhập câu hỏi dài từ 3 đến 1.200 ký tự.")
    return question


def _question_and_prior(question: str, previous_question: str) -> tuple[str, str]:
    question = validate_question(question)
    prior = previous_question[:280] if len(question) < 280 and FOLLOWUP_REFERENCE.search(question) else ""
    return question, prior


def _followup_query(plan: Plan, *excluded: str) -> tuple[str, str]:
    candidate = " ".join(plan.query.split())[:MAX_QUERY_CHARS]
    if not plan.search_again or not candidate or canonical(candidate) in {canonical(text) for text in excluded}:
        return "", ""
    return candidate, plan.missing_facet.strip()[:MAX_FACET_CHARS]


def _final_missing(gaps: list[str], limit: int, kept: int, proposed: int) -> list[str]:
    missing = [gap.strip()[:500] for gap in gaps[:limit] if gap.strip()]
    if not kept or kept < proposed:
        missing.append(NO_EVIDENCE)
    return list(dict.fromkeys(missing))


class ResearchAssistant:
    def __init__(self, store: PaperStore, model: StructuredModel | None = None):
        self.store = store
        self.model = model

    def _plan(self, task: str, payload: dict, schema: type[Plan], notes: list[str]) -> Plan | None:
        try:
            return self.model.generate(task, payload, schema)
        except ProviderError as error:
            if error.kind != "response":
                raise
            notes.append(PLAN_FALLBACK_NOTE)
            return None

    def _local_matches(
        self, article_id: str, question: str, profile: LocalQuery, evidence: Evidence, limit: int,
        *, allow_partial_terms: bool = False,
    ) -> tuple[tuple[str, ...], list[Claim]]:
        corpus = self.store.readable_chunks(article_id)
        required = profile.required
        if allow_partial_terms and len(required) > 1:
            available = {word for chunk in corpus for word in keywords(chunk.text) & required}
            if available:
                profile = replace(profile, required=available)
        queries = [question, profile.expansion] if profile.expansion else [question]
        dense = self.store.search_many(queries, (article_id,), limit=limit * 2)
        chunks, missing_term = rank_chunks(profile, corpus, dense, limit)
        labels = evidence.add(chunks)
        matches = [] if missing_term else answer_excerpts(profile, chunks)
        if profile.required != required:
            matches = [match for match in matches if profile.required & keywords(match[1])]
        claims = [claim for match in matches if (claim := evidence.excerpt(match, labels)) is not None]
        return labels, claims

    def _ask_local(self, article_id: str, question: str) -> AnswerResult:
        evidence = Evidence()
        labels, claims = self._local_matches(article_id, question, LocalQuery.parse(question), evidence, LOCAL_K)
        return AnswerResult(claims, [] if claims else [NO_EVIDENCE], evidence.sources, labels, ())

    def ask(
        self, article_id: str, question: str, agentic: bool = True, *,
        previous_question: str = "", prompt_profile: str = "few-shot",
    ) -> AnswerResult:
        question, prior = _question_and_prior(question, previous_question)
        retrieval_query = f"{question}\n{prior}" if prior else question
        if not self.model:
            return self._ask_local(article_id, retrieval_query)
        instruction = prompt_instruction(prompt_profile)
        evidence = Evidence()
        first = evidence.add(self.store.search(retrieval_query, article_id, BASE_K))
        extra: tuple[str, ...] = ()
        query = ""
        facet = ""
        notes = []
        request = {"question": question}
        if prior:
            request["previous_question"] = prior
            notes.append("Câu hỏi trước được dùng để hiểu tham chiếu.")
        if agentic and first:
            plan = self._plan(PLAN_TASK, {**request, "sources": evidence.prompt(first)}, Plan, notes)
            if plan:
                query, facet = _followup_query(plan, question)
            if query:
                retry = evidence.add(self.store.search(query, article_id, FOLLOWUP_K))
                extra = tuple(label for label in retry if label not in first)
        allowed = first + extra
        if not allowed:
            claims, missing = [], [NO_EVIDENCE]
        else:
            output = self.model.generate(
                instruction, {**request, "sources": evidence.prompt(allowed)}, AnswerOutput
            )
            proposed = output.claims[:4]
            claims = [verified for claim in proposed if (verified := evidence.verify(claim, allowed)) is not None]
            if proposed and not claims:
                raise ProviderError("Dẫn chứng do mô hình trả về chưa khớp với đoạn nguồn.", "response")
            missing = _final_missing(output.missing, 5, len(claims), len(proposed))
        return AnswerResult(claims, missing, evidence.sources, first, extra, query, facet, " ".join(notes))

    def _ask_corpus_local(self, articles: list[Article], question: str) -> AnswerResult:
        evidence = Evidence()
        profile = LocalQuery.parse(question)
        initial = []
        claims = []
        missing = []
        for article in articles:
            labels, matches = self._local_matches(
                article.id, question, profile, evidence, LOCAL_K, allow_partial_terms=True,
            )
            initial.extend(labels)
            if matches:
                excerpts = matches[:2]
                claims.append(Claim(
                    text="\n\n".join([article.title, *(excerpt.text for excerpt in excerpts)]),
                    references=[ref for excerpt in excerpts for ref in excerpt.references],
                ))
            else:
                missing.append(f"Chưa tìm được trích đoạn phù hợp trong «{article.title}».")
        note = f"Trích đoạn cục bộ từ {len(claims)}/{len(articles)} bài đã chọn."
        return AnswerResult(claims, missing, evidence.sources, tuple(initial), (), trace_note=note)

    def _balanced_search(self, query: str, article_ids: list[str], limit: int) -> list[Chunk]:
        groups = [
            [chunk for chunk in self.store.search(query, article_id, limit) if chunk.article_id == article_id]
            for article_id in article_ids
        ]
        return [chunk for row in zip_longest(*groups) for chunk in row if chunk is not None]

    def ask_corpus(
        self, article_ids: tuple[str, ...], question: str, agentic: bool = True, *, previous_question: str = "",
    ) -> AnswerResult:
        """Answer from an explicit group of papers with equal initial retrieval budgets."""
        question, prior = _question_and_prior(question, previous_question)
        selected = list(dict.fromkeys(article_ids))
        if not 2 <= len(selected) <= MAX_CORPUS_PAPERS:
            raise PaperLabError(f"Chọn từ 2 đến {MAX_CORPUS_PAPERS} bài báo để hỏi trên nhiều bài.")
        by_id = {article.id: article for article in self.store.list_articles()}
        if not set(selected) <= by_id.keys():
            raise PaperLabError("Hãy chọn bài báo hiện có trong thư viện.")
        retrieval_query = f"{question}\n{prior}" if prior else question
        if not self.model:
            return self._ask_corpus_local([by_id[article_id] for article_id in selected], retrieval_query)

        evidence = Evidence()
        aliases = {article_id: f"P{index}" for index, article_id in enumerate(selected, 1)}
        ids_by_alias = {alias: article_id for article_id, alias in aliases.items()}
        first = evidence.add(self._balanced_search(retrieval_query, selected, CORPUS_BASE_K))
        extra: tuple[str, ...] = ()
        query, facet = "", ""
        request = {
            "question": question,
            "papers": [{"article_id": aliases[article_id], "title": by_id[article_id].title} for article_id in selected],
        }
        if prior:
            request["previous_question"] = prior
        notes = []
        if agentic and first:
            plan = self._plan(CORPUS_PLAN_TASK, {**request, "sources": evidence.prompt(first, aliases)},
                              CorpusPlan, notes)
            wanted = set(plan.article_ids) if plan else set()
            if plan and wanted and wanted <= ids_by_alias.keys():
                query, facet = _followup_query(plan, question, retrieval_query)
            if query:
                papers = [article_id for article_id in selected if aliases[article_id] in wanted]
                retry = evidence.add(self._balanced_search(query, papers, CORPUS_FOLLOWUP_K))
                extra = tuple(label for label in retry if label not in first)

        labels = first + extra
        if not labels:
            return AnswerResult([], [NO_EVIDENCE], evidence.sources, first, extra)
        output = self.model.generate(CORPUS_QA_TASK, {**request, "sources": evidence.prompt(labels, aliases)},
                                     CorpusAnswerOutput)
        covered = set()
        claims = []
        proposed = output.claims[:10]
        for claim in proposed:
            declared = set(claim.article_ids)
            if not declared or not declared <= ids_by_alias.keys() or claim.cross_paper != (len(declared) > 1):
                continue
            required = {ids_by_alias[alias] for alias in declared}
            allowed = tuple(label for label in labels if evidence.sources[label].article_id in required)
            if verified := evidence.verify(claim, allowed, required_articles=required):
                claims.append(verified)
                covered.update(required)
        if proposed and not claims:
            raise ProviderError("Dẫn chứng do mô hình trả về chưa khớp với đoạn nguồn.", "response")
        missing = _final_missing(output.missing, 6, len(claims), len(proposed))
        notes.append(f"Câu trả lời dẫn chứng từ {len(covered)}/{len(selected)} bài đã chọn.")
        return AnswerResult(claims, missing, evidence.sources, first, extra, query, facet, " ".join(notes))

    def _coverage(self, article: str, evidence: Evidence) -> dict[str, tuple[str, ...]]:
        ranked = self.store.search_many([section.query for section in CRITERIA], (article,), limit=4)
        pools = {}
        for criterion, chunks in zip(CRITERIA, ranked, strict=True):
            section_chunks = self.store.sections(article, criterion.sections)
            have = {chunk.id for chunk in chunks}
            supplement = [
                chunk for chunk in section_chunks
                if chunk.id not in have and re.search(criterion.signals, chunk.text, re.I)
            ]
            if supplement:
                chunks = chunks + [supplement[0]]
                if supplement[-1].page != supplement[0].page:
                    chunks = chunks + [supplement[-1]]
            pools[criterion.key] = evidence.add(chunks)
        return pools

    def summarize(self, article_id: str) -> SummaryResult:
        evidence = Evidence()
        pools = self._coverage(article_id, evidence)
        if not self.model:
            return SummaryResult(
                [SummaryItem(criterion=item.key, claim=_local_criterion(item, pools[item.key], evidence))
                 for item in CRITERIA],
                evidence.sources,
            )
        output = self.model.generate(SUMMARY_TASK, {"criteria": [
            {"criterion": item.key, "label": item.label, "sources": evidence.prompt(pools[item.key])}
            for item in CRITERIA
        ]}, SummaryOutput)
        claims = {item.criterion: item.claim for item in output.items}
        return SummaryResult(
            [SummaryItem(criterion=item.key, claim=evidence.verify(claims.get(item.key), pools[item.key]))
             for item in CRITERIA], evidence.sources,
        )

    def compare(self, a: str, b: str) -> ComparisonResult:
        if a == b:
            raise PaperLabError("Hãy chọn hai bài báo khác nhau.")
        evidence = Evidence()
        a_pools, b_pools = self._coverage(a, evidence), self._coverage(b, evidence)
        if not self.model:
            return ComparisonResult([ComparisonItem(
                criterion=item.key, a=_local_criterion(item, a_pools[item.key], evidence),
                b=_local_criterion(item, b_pools[item.key], evidence), difference=None,
            ) for item in CRITERIA], evidence.sources)
        output = self.model.generate(COMPARE_TASK, {"criteria": [
            {"criterion": item.key, "label": item.label,
             "a_sources": evidence.prompt(a_pools[item.key]), "b_sources": evidence.prompt(b_pools[item.key])}
            for item in CRITERIA
        ]}, ComparisonOutput)
        rows = {row.criterion: row for row in output.items}
        result = []
        for item in CRITERIA:
            key = item.key
            row = rows.get(key)
            a_refs, b_refs = a_pools[key], b_pools[key]
            a_claim = evidence.verify(row.a, a_refs) if row else None
            b_claim = evidence.verify(row.b, b_refs) if row else None
            difference = (
                evidence.verify(row.difference, a_refs + b_refs, required_articles={a, b})
                if row and a_claim and b_claim else None
            )
            result.append(ComparisonItem(criterion=key, a=a_claim, b=b_claim, difference=difference))
        return ComparisonResult(result, evidence.sources)

    def _translation_pool(self, article_id: str, sections: tuple[str, ...]) -> tuple[Evidence, list[tuple[str, str, Chunk]]]:
        known = {key for key, _ in READING_SECTIONS}
        chosen = tuple(key for key in sections if key in known)
        if not chosen:
            raise PaperLabError("Chọn ít nhất một mục hợp lệ để dịch.")
        evidence = Evidence()
        pool: list[tuple[str, str, Chunk]] = []
        remaining = MAX_TRANSLATE_CHUNKS
        for key in chosen:
            if remaining <= 0:
                break
            chunks = self.store.sections(article_id, (key,))[:MAX_CHUNKS_PER_SECTION]
            for chunk in chunks[:remaining]:
                label = evidence.add([chunk])[0]
                pool.append((label, key, chunk))
                remaining -= 1
        if not pool:
            # PDF chưa tách mục chuẩn (thường chỉ còn "other") → lấy đoạn đọc được đầu bài.
            fallback = [
                chunk for chunk in self.store.readable_chunks(article_id)
                if chunk.section != "appendix"
            ][:MAX_TRANSLATE_CHUNKS]
            for chunk in fallback:
                key = chunk.section if chunk.section in known else "other"
                label = evidence.add([chunk])[0]
                pool.append((label, key, chunk))
        if not pool:
            raise PaperLabError("Các mục đã chọn chưa có đoạn văn bản để dịch.")
        return evidence, pool

    def translate(self, article_id: str, sections: tuple[str, ...] = DEFAULT_TRANSLATE_SECTIONS) -> TranslationResult:
        evidence, pool = self._translation_pool(article_id, sections)
        labels = tuple(label for label, _, _ in pool)
        if not self.model:
            units = tuple(
                TranslationUnit(
                    label=label,
                    section=section,
                    section_label=READING_SECTION_LABELS[section],
                    original=chunk.text,
                    translation="",
                    chunk=chunk,
                )
                for label, section, chunk in pool
            )
            return TranslationResult(units, evidence.sources, tuple(dict.fromkeys(s for _, s, _ in pool)), False)

        output = self.model.generate(
            TRANSLATE_TASK,
            {"passages": evidence.prompt(labels)},
            TranslationOutput,
        )
        by_id = {
            item.source_id: item.translation.strip()
            for item in output.passages
            if item.source_id in evidence.sources and item.translation.strip()
        }
        units = []
        for label, section, chunk in pool:
            translation = by_id.get(label, "")
            if not translation:
                continue
            units.append(TranslationUnit(
                label=label,
                section=section,
                section_label=READING_SECTION_LABELS[section],
                original=chunk.text,
                translation=translation,
                chunk=chunk,
            ))
        if not units:
            raise ProviderError("Mô hình chưa trả về bản dịch khớp với các đoạn nguồn.", "response")
        return TranslationResult(tuple(units), evidence.sources, tuple(dict.fromkeys(u.section for u in units)), True)
