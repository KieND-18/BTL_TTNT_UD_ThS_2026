"""Phép thử prompt dùng một ảnh chụp bằng chứng cho cả hai biến thể."""

from dataclasses import dataclass
from time import perf_counter

from .domain import Chunk, PaperLabError
from .provider_base import ProviderError, StructuredModel
from .prompts import PROFILES, prompt_instruction
from .rag import BASE_K, NO_EVIDENCE, AnswerOutput, AnswerResult, Evidence, validate_question
from .store import PaperStore

STUDY_REVISION = "qa-examples-v1"


@dataclass(frozen=True)
class PromptCase:
    article_id: str
    question: str
    sources: dict[str, Chunk]

    def payload(self) -> dict:
        return {
            "question": self.question,
            "sources": [
                {"source_id": label, "page": chunk.page, "section": chunk.section, "text": chunk.text}
                for label, chunk in self.sources.items()
            ],
        }


@dataclass(frozen=True)
class PromptTrial:
    profile: str
    result: AnswerResult | None
    total_citations: int
    valid_citations: int
    rejected_claims: int
    latency_ms: float
    error: str = ""
    error_kind: str = ""


def prepare_prompt_case(store: PaperStore, article_id: str, question: str) -> PromptCase:
    question = validate_question(question)
    evidence = Evidence()
    labels = evidence.add([
        chunk for chunk in store.search(question, article_id, BASE_K) if chunk.article_id == article_id
    ])
    if not labels:
        raise PaperLabError("Chưa tìm được đoạn PDF để chạy phép thử prompt.")
    return PromptCase(article_id, question, evidence.sources)


def run_prompt_trial(model: StructuredModel, case: PromptCase, profile: str) -> PromptTrial:
    instruction = prompt_instruction(profile)
    started = perf_counter()
    try:
        output = model.generate(instruction, case.payload(), AnswerOutput)
    except ProviderError as error:
        return PromptTrial(profile, None, 0, 0, 0, (perf_counter() - started) * 1000, str(error), error.kind)
    elapsed = (perf_counter() - started) * 1000

    evidence = Evidence()
    evidence.sources.update(case.sources)
    labels = tuple(case.sources)
    raw_refs = [reference for claim in output.claims for reference in claim.references]
    valid_refs = sum(evidence.reference_matches(ref, labels) for ref in raw_refs)
    claims = [
        verified for claim in output.claims[:4]
        if (verified := evidence.verify(claim, labels)) is not None
    ]
    rejected = len(output.claims) - len(claims)
    missing = [gap.strip()[:500] for gap in output.missing[:5] if gap.strip()]
    if rejected or (not claims and not missing):
        missing.append(NO_EVIDENCE)
    result = AnswerResult(claims, list(dict.fromkeys(missing)), evidence.sources, labels, ())
    return PromptTrial(profile, result, len(raw_refs), valid_refs, rejected, elapsed)
