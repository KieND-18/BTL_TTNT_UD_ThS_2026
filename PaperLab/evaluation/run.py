import argparse
import json
import os
import platform
import sys
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory
from time import perf_counter

from paperlab.config import EMBEDDING_MODEL, EMBEDDING_REVISION, GEMINI_MODEL, ROOT
from paperlab.domain import Chunk, PaperLabError, canonical
from paperlab.gemini import Gemini
from paperlab.rag import BASE_K, FOLLOWUP_K, LOCAL_K, AnswerResult, ResearchAssistant
from paperlab.store import PaperStore


def anchor_matches(requirement: dict, page: int, text: str) -> bool:
    text = canonical(text)
    return any(anchor["page"] == page and all(term in text for term in anchor["terms"])
               for anchor in requirement["anchors"])


def score(chunks: list[Chunk], case: dict) -> dict:
    requirements = case["requirements"]
    coverage = {
        requirement["label"]: next((index for index, chunk in enumerate(chunks, 1)
                                    if anchor_matches(requirement, chunk.page, chunk.text)), None)
        for requirement in requirements
    }
    ranks = [rank for rank in coverage.values() if rank is not None]
    return {
        "chunk_ids": [chunk.id for chunk in chunks],
        "pages": [chunk.page for chunk in chunks],
        "evidence_ranks": coverage,
        "hit": int(bool(ranks)) if requirements else None,
        "recall": len(ranks) / len(requirements) if requirements else None,
        "reciprocal_rank": (1 / min(ranks) if ranks else 0) if requirements else None,
        "complete": int(len(ranks) == len(requirements)) if requirements else None,
    }


def elapsed_call(operation):
    start = perf_counter()
    value = operation()
    return value, (perf_counter() - start) * 1000


def merge(a: list[Chunk], b: list[Chunk]) -> list[Chunk]:
    return list({item.id: item for item in a + b}.values())


def retrieval_case(store: PaperStore, article: str, case: dict) -> dict:
    baseline, first_ms = elapsed_call(lambda: store.search(case["question"], article, BASE_K))
    wider, wider_ms = elapsed_call(lambda: store.search(case["question"], article, BASE_K + FOLLOWUP_K))
    if case.get("followup"):
        second, second_ms = elapsed_call(lambda: store.search(case["followup"], article, FOLLOWUP_K))
    else:
        second, second_ms = [], 0
    return {
        "baseline": {**score(baseline, case), "latency_ms": first_ms},
        "wider": {**score(wider, case), "latency_ms": wider_ms},
        "targeted": {**score(merge(baseline, second), case), "latency_ms": first_ms + second_ms,
                     "followup": case.get("followup", "")},
    }


def score_answer(result: AnswerResult, case: dict, latency_ms: float) -> dict:
    labels = result.initial + result.additional
    chunks = [result.sources[label] for label in labels]
    refs = [ref for claim in result.claims for ref in claim.references]
    matched = [
        requirement["label"] for requirement in case["requirements"]
        if any(anchor_matches(requirement, result.sources[ref.source_id].page, ref.quote) for ref in refs)
    ]
    return {
        **score(chunks, case), "latency_ms": latency_ms,
        "followup": result.followup_query, "missing_facet": result.missing_facet,
        "claims": [claim.model_dump() for claim in result.claims], "missing": result.missing,
        "cited_pages": {ref.source_id: result.sources[ref.source_id].page for ref in refs},
        "requirements_in_citations": matched,
        "citation_anchor_recall": len(matched) / len(case["requirements"]) if case["requirements"] else None,
        "abstained": not result.claims,
        "cited_source_count": len({ref.source_id for ref in refs}),
    }


def answer_case(assistant: ResearchAssistant, article: str, case: dict, modes: tuple[str, ...]) -> dict:
    measurements = {}
    for mode in modes:
        try:
            result, timing = elapsed_call(lambda: assistant.ask(article, case["question"], agentic=mode == "agentic"))
        except PaperLabError as error:
            measurements[mode] = {"error": str(error)}
        else:
            measurements[mode] = score_answer(result, case, timing)
    return measurements


def metrics(cases: list[dict], key: str) -> dict:
    complete_runs = [case[key] for case in cases if "error" not in case[key]]
    answerable = [row for row in complete_runs if row["recall"] is not None]
    unanswered = [row for row in complete_runs if row["recall"] is None]
    measure = {
        "completed": len(complete_runs),
        "errors": len(cases) - len(complete_runs),
        "evidence_hit": mean(row["hit"] for row in answerable) if answerable else None,
        "evidence_recall": mean(row["recall"] for row in answerable) if answerable else None,
        "complete_evidence_rate": mean(row["complete"] for row in answerable) if answerable else None,
        "mrr": mean(row["reciprocal_rank"] for row in answerable) if answerable else None,
        "median_ms": median(row["latency_ms"] for row in complete_runs) if complete_runs else None,
        "followup_count": sum(bool(row.get("followup")) for row in complete_runs),
    }
    if complete_runs and "abstained" in complete_runs[0]:
        measure.update(
            no_answer_abstention=mean(row["abstained"] for row in unanswered) if unanswered else None,
            answerable_response_rate=mean(not row["abstained"] for row in answerable) if answerable else None,
            citation_anchor_recall=mean(row["citation_anchor_recall"] for row in answerable) if answerable else None,
        )
    return measure


def validate_anchors(store: PaperStore, case: dict, article_id: str):
    retrieved = store.index.get(where={"article_id": article_id}, include=["documents", "metadatas"])
    for requirement in case["requirements"]:
        if not any(anchor_matches(requirement, metadata["page"], text)
                   for text, metadata in zip(retrieved["documents"], retrieved["metadatas"], strict=True)):
            raise ValueError(f'{case["id"]} thiếu đoạn khớp với nhãn {requirement["label"]} trong kho.')


def run(store: PaperStore, cases: list[dict], mode: str, model=None) -> dict:
    articles = store.load_demo()
    modes = {
        "retrieval": ("baseline", "wider", "targeted"),
        "local": ("extractive",),
        "gemini": ("baseline", "agentic"),
    }[mode]
    assistant = ResearchAssistant(store, model)
    # Warm up the query encoder and vector index before recording timings.
    store.search("paper abstract and methods", next(iter(articles.values())).id, BASE_K)
    output = []
    for case in cases:
        article = articles[case["paper"]]
        validate_anchors(store, case, article.id)
        gold = sorted({anchor["page"] for req in case["requirements"] for anchor in req["anchors"]})
        print(f'{case["id"]} · {case["question"]}', file=sys.stderr)
        results = (retrieval_case(store, article.id, case) if mode == "retrieval"
                   else answer_case(assistant, article.id, case, modes))
        output.append({**case, "gold_pages": gold, **results})
    return {
        "timestamp_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "mode": mode, "gemini_model": GEMINI_MODEL if mode == "gemini" else None,
        "embedding_model": EMBEDDING_MODEL, "embedding_revision": EMBEDDING_REVISION,
        "versions": {package: version(package) for package in (
            "PyMuPDF", "sentence-transformers", "chromadb", "google-genai", "torch", "transformers"
        )},
        "host": f"{platform.system()} {platform.machine()} · Python {platform.python_version()}",
        "baseline_k": BASE_K, "followup_k": FOLLOWUP_K, "case_count": len(cases),
        "local_k": LOCAL_K if mode == "local" else None,
        "answerable_cases": sum(bool(case["requirements"]) for case in cases),
        "metrics": {key: metrics(output, key) for key in modes},
        "cases": output,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Chạy đánh giá PaperLab trên hai PDF thật.")
    parser.add_argument("--mode", choices=("retrieval", "local", "gemini"), default="retrieval")
    parser.add_argument("--output", type=Path, help="Đường dẫn tệp JSON kết quả.")
    parser.add_argument("--case", action="append", help="Chạy một mã câu hỏi. Có thể lặp tham số.")
    args = parser.parse_args()
    api_key = os.getenv("GEMINI_API_KEY", "").strip() if args.mode == "gemini" else ""
    if args.mode == "gemini" and not api_key:
        parser.error("Cần đặt GEMINI_API_KEY để đo chế độ Gemini.")
    cases = json.loads((ROOT / "evaluation" / "questions.json").read_text(encoding="utf-8"))
    if args.case:
        if unknown := set(args.case) - {case["id"] for case in cases}:
            parser.error(f"Mã câu hỏi không tồn tại: {', '.join(sorted(unknown))}")
        cases = [case for case in cases if case["id"] in args.case]
        if args.output is None:
            parser.error("Dùng --output khi chạy tập con để giữ tệp kết quả đầy đủ.")
    filenames = {"retrieval": "ket_qua_truy_xuat", "local": "ket_qua_trich_doan", "gemini": "ket_qua_gemini"}
    output = args.output or (ROOT / "reports" / f"{filenames[args.mode]}.json")
    with TemporaryDirectory(prefix="paperlab-eval-") as directory:
        store = PaperStore(Path(directory))
        if api_key:
            with Gemini(api_key, GEMINI_MODEL) as model:
                result = run(store, cases, args.mode, model)
        else:
            result = run(store, cases, args.mode)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["metrics"], ensure_ascii=False, indent=2))
    print(f"Tệp kết quả: {output}")
    return int(any(row["errors"] for row in result["metrics"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
