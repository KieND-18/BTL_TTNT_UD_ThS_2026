import argparse
import hashlib
import json
import os
import platform
import sys
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory

from evaluation.run import score, score_answer, validate_anchors
from paperlab.config import EMBEDDING_MODEL, EMBEDDING_REVISION, GEMINI_MODEL, ROOT
from paperlab.domain import PaperLabError
from paperlab.gemini import Gemini
from paperlab.provider_base import MAX_OUTPUT_TOKENS, SYSTEM, TEMPERATURE, StructuredModel
from paperlab.prompt_study import (
    PROFILES,
    STUDY_REVISION,
    PromptTrial,
    prepare_prompt_case,
    prompt_instruction,
    run_prompt_trial,
)
from paperlab.rag import BASE_K, AnswerOutput
from paperlab.store import PaperStore

QUESTION_FILE = ROOT / "evaluation" / "questions.json"


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _trial_record(trial: PromptTrial, gold_case: dict) -> dict:
    if trial.error or trial.result is None:
        return {"status": "error", "error": trial.error or "Lượt thử chưa có kết quả.",
                "latency_ms": trial.latency_ms}
    measurement = score_answer(trial.result, gold_case, trial.latency_ms)
    return {
        "status": "ok", **measurement,
        "citations_total": trial.total_citations,
        "citations_valid": trial.valid_citations,
        "citation_validity": trial.valid_citations / trial.total_citations if trial.total_citations else None,
        "rejected_claims": trial.rejected_claims,
        "clean_abstention": measurement["abstained"] and trial.rejected_claims == 0,
    }


def _average(values) -> float | None:
    available = [value for value in values if value is not None]
    return mean(available) if available else None


def _profile_summary(cases: list[dict], profile: str) -> dict:
    trials = [case["trials"][profile] for case in cases]
    successes = [trial for trial in trials if trial["status"] == "ok"]
    total = sum(trial["citations_total"] for trial in successes)
    valid = sum(trial["citations_valid"] for trial in successes)
    negatives = [trial for trial in successes if trial["citation_anchor_recall"] is None]
    return {
        "completed": len(successes),
        "errors": sum(trial["status"] == "error" for trial in trials),
        "skipped": sum(trial["status"] == "skipped" for trial in trials),
        "citation_anchor_recall": _average(trial["citation_anchor_recall"] for trial in successes),
        "negative_cases_completed": len(negatives),
        "clean_abstention_rate": _average(trial["clean_abstention"] for trial in negatives),
        "citations_valid": valid,
        "citations_total": total,
        "citation_validity": valid / total if total else None,
        "rejected_claims": sum(trial["rejected_claims"] for trial in successes),
        "median_latency_ms": median(trial["latency_ms"] for trial in successes) if successes else None,
    }


def run_prompt_study(
    store: PaperStore, cases: list[dict], *, model: StructuredModel | None = None,
    model_name: str | None = None,
) -> dict:
    articles = store.load_eval()
    records = []
    for index, gold_case in enumerate(cases):
        article = articles[gold_case["paper"]]
        order = PROFILES if index % 2 == 0 else PROFILES[::-1]
        record = {**gold_case, "article_id": article.id, "trial_order": list(order)}
        print(f'{gold_case["id"]} · {gold_case["question"]}', file=sys.stderr)
        try:
            validate_anchors(store, gold_case, article.id)
            case = prepare_prompt_case(store, article.id, gold_case["question"])
        except (PaperLabError, ValueError) as error:
            record["retrieval_error"] = str(error)
            record["trials"] = {profile: {"status": "skipped"} for profile in order}
        else:
            record["model_payload"] = case.payload()
            record["retrieval"] = score(list(case.sources.values()), gold_case)
            record["trials"] = {
                profile: (_trial_record(run_prompt_trial(model, case, profile), gold_case)
                          if model is not None else {"status": "not-run"})
                for profile in order
            }
        records.append(record)

    paired_cases = [case for case in records if all(case["trials"][profile]["status"] == "ok" for profile in PROFILES)]
    instructions = {profile: prompt_instruction(profile) for profile in PROFILES}
    return {
        "timestamp_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "mode": "live" if model is not None else "manifest",
        "study_revision": STUDY_REVISION,
        "gemini_model": model_name if model is not None else None,
        "case_count": len(cases),
        "answerable_cases": sum(bool(case["requirements"]) for case in cases),
        "question_file_sha256": hashlib.sha256(QUESTION_FILE.read_bytes()).hexdigest(),
        "case_order": "Thứ tự gốc của bộ câu hỏi. Đảo thứ tự hai prompt qua từng ca.",
        "baseline_k": BASE_K,
        "embedding_model": EMBEDDING_MODEL,
        "embedding_revision": EMBEDDING_REVISION,
        "versions": {package: version(package) for package in (
            "PyMuPDF", "sentence-transformers", "chromadb", "google-genai", "torch", "transformers",
        )},
        "host": f"{platform.system()} {platform.machine()} · Python {platform.python_version()}",
        "system_instruction": SYSTEM,
        "generation_parameters": {"temperature": TEMPERATURE, "max_output_tokens": MAX_OUTPUT_TOKENS},
        "profiles": {profile: {"instruction": instruction,
                              "system_and_instruction_sha256": _digest(f"{SYSTEM}\n\n{instruction}")}
                     for profile, instruction in instructions.items()},
        "response_schema": AnswerOutput.model_json_schema(),
        "scoring_notes": [
            "Độ bao phủ mốc dẫn chứng đo các cụm mốc xuất hiện trong trích dẫn đã kiểm chứng.",
            "Dẫn chứng hợp lệ có đúng mã nguồn và trích đoạn khớp. Chấm thủ công để xác định câu trả lời đúng nghĩa.",
            "Chỉ tính lượt từ chối khi vắng nhận định đã xác thực và tổng số nhận định bị loại bằng 0.",
            "So sánh cặp chỉ sử dụng câu có kết quả ở cả hai cấu hình. Mốc và đáp án tham chiếu chỉ dùng để chấm.",
            "Thời gian đo cho lời gọi tạo câu trả lời sau bước truy xuất.",
        ],
        "metrics": {profile: _profile_summary(records, profile) for profile in PROFILES} if model is not None else None,
        "paired": {
            "case_ids": [case["id"] for case in paired_cases],
            "metrics": {profile: _profile_summary(paired_cases, profile) for profile in PROFILES},
        } if model is not None else None,
        "cases": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="So sánh zero-shot và few-shot với cùng đoạn truy xuất.")
    parser.add_argument("--live", action="store_true", help="Gọi Gemini. Mỗi câu dùng một lượt tạo nội dung cho mỗi prompt.")
    parser.add_argument("--case", action="append", help="Chọn mã câu hỏi. Có thể lặp tham số.")
    parser.add_argument("--output", type=Path, help="Đường dẫn tệp JSON kết quả.")
    args = parser.parse_args()
    cases = json.loads(QUESTION_FILE.read_text(encoding="utf-8"))
    if args.case is not None:
        if unknown := set(args.case) - {case["id"] for case in cases}:
            parser.error(f"Mã câu hỏi không tồn tại: {', '.join(sorted(unknown))}")
        cases = [case for case in cases if case["id"] in args.case]
    if args.live and not args.case:
        parser.error("Dùng --case để chọn rõ số câu trước khi gọi Gemini.")
    api_key = os.getenv("GEMINI_API_KEY", "").strip() if args.live else ""
    if args.live and not api_key:
        parser.error("Cần đặt GEMINI_API_KEY để chạy --live.")
    output = args.output or (ROOT / "reports" / ("ket_qua_prompt.json" if args.live else "ke_hoach_prompt.json"))
    with TemporaryDirectory(prefix="paperlab-prompt-study-") as directory:
        store = PaperStore(Path(directory))
        if args.live:
            print(f"Dự kiến {len(cases) * len(PROFILES)} lượt tạo nội dung Gemini.", file=sys.stderr)
            with Gemini(api_key, GEMINI_MODEL) as model:
                report = run_prompt_study(store, cases, model=model, model_name=GEMINI_MODEL)
        else:
            report = run_prompt_study(store, cases)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.live:
        print(json.dumps(report["paired"], ensure_ascii=False, indent=2))
    print(f"Đã lưu {'kết quả' if args.live else 'kế hoạch ngoại tuyến'} tại {output}")
    return int(any("retrieval_error" in case or any(trial["status"] == "error" for trial in case["trials"].values())
                   for case in report["cases"]))


if __name__ == "__main__":
    raise SystemExit(main())
