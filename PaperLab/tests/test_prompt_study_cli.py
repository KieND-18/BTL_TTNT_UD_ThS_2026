import io
from contextlib import redirect_stderr
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from evaluation.prompt_study import run_prompt_study
from paperlab.domain import Chunk
from paperlab.gemini import GeminiError
from paperlab.prompt_study import PROFILES, prompt_instruction
from paperlab.rag import BASE_K, AnswerOutput, Claim, Reference


PASSAGE = "The authors collected sample records from a university archive."
ANSWERABLE = {
    "id": "X1", "paper": "demo", "question": "Tác giả lấy dữ liệu từ đâu?",
    "expected": "Nguồn là kho dữ liệu của một trường đại học.",
    "requirements": [{"label": "Nguồn dữ liệu", "anchors": [{"page": 3, "terms": ["university archive"]}]}],
}
NEGATIVE = {
    "id": "X2", "paper": "demo", "question": "Bài báo công bố chỉ số B-XYZ nào?",
    "expected": "Tài liệu không nêu chỉ số này.", "requirements": [],
}


class DemoStore:
    def __init__(self):
        self.chunk = Chunk("chunk-1", "paper-1", "Demo", 3, 0, "methods", PASSAGE)
        self.calls = []
        self.index = SimpleNamespace(get=lambda **kwargs: {
            "documents": [PASSAGE], "metadatas": [{"page": 3}],
        })

    def load_demo(self):
        return {"demo": SimpleNamespace(id="paper-1")}

    def search(self, query, article_id, limit):
        self.calls.append((query, article_id, limit))
        return [self.chunk]


class ModelFixture:
    def __init__(self, *, fail_first_few_shot=False):
        self.calls = []
        self.fail_first_few_shot = fail_first_few_shot

    def generate(self, instruction, payload, schema):
        self.calls.append((instruction, payload, schema))
        few_shot = instruction == prompt_instruction("few-shot")
        if payload["question"] == ANSWERABLE["question"]:
            if few_shot and self.fail_first_few_shot:
                raise GeminiError("Gemini chưa phản hồi.", "network")
            reference = Reference(source_id="S1", quote=PASSAGE)
            return AnswerOutput(claims=[Claim(text="Kho dữ liệu của trường đại học.", references=[reference])], missing=[])
        if few_shot:
            return AnswerOutput(claims=[], missing=["Thiếu chỉ số B-XYZ."])
        invented = Reference(source_id="S90", quote="The paper reported a B-XYZ score of 93 points.")
        return AnswerOutput(claims=[Claim(text="Điểm B-XYZ là 93.", references=[invented])], missing=[])


class PromptStudyCliTests(TestCase):
    def test_manifest_freezes_retrieval_without_generation_or_scores(self):
        store = DemoStore()
        with (redirect_stderr(io.StringIO()),
              patch("evaluation.prompt_study.run_prompt_trial", side_effect=AssertionError("Unexpected API call"))):
            report = run_prompt_study(store, [ANSWERABLE, NEGATIVE])
        self.assertEqual(report["mode"], "manifest")
        self.assertIsNone(report["metrics"])
        self.assertEqual(store.calls, [(case["question"], "paper-1", BASE_K) for case in (ANSWERABLE, NEGATIVE)])
        self.assertEqual(report["cases"][0]["trial_order"], list(PROFILES))
        self.assertEqual(report["cases"][1]["trial_order"], list(reversed(PROFILES)))
        for case in report["cases"]:
            self.assertEqual(case["model_payload"]["sources"][0]["text"], PASSAGE)
            self.assertTrue(all(trial["status"] == "not-run" for trial in case["trials"].values()))

    def test_only_instruction_changes_and_rejected_claim_is_not_clean_abstention(self):
        store = DemoStore()
        model = ModelFixture()
        with redirect_stderr(io.StringIO()):
            report = run_prompt_study(store, [ANSWERABLE, NEGATIVE], model=model, model_name="fixture")
        self.assertEqual(len(store.calls), 2)
        self.assertEqual(len(model.calls), 4)
        for index in (0, 2):
            first, second = model.calls[index:index + 2]
            self.assertNotEqual(first[0], second[0])
            self.assertEqual(first[1], second[1])
            self.assertEqual(set(first[1]), {"question", "sources"})
            self.assertIs(first[2], second[2])
        self.assertEqual(report["cases"][0]["trials"]["zero-shot"]["citation_anchor_recall"], 1)
        trials = report["cases"][1]["trials"]
        self.assertTrue(trials["zero-shot"]["abstained"])
        self.assertFalse(trials["zero-shot"]["clean_abstention"])
        self.assertTrue(trials["few-shot"]["clean_abstention"])
        self.assertEqual(report["paired"]["case_ids"], ["X1", "X2"])

    def test_failed_condition_excludes_its_case_from_paired_aggregate(self):
        model = ModelFixture(fail_first_few_shot=True)
        with redirect_stderr(io.StringIO()):
            report = run_prompt_study(DemoStore(), [ANSWERABLE, NEGATIVE], model=model)
        self.assertEqual(report["cases"][0]["trials"]["few-shot"]["status"], "error")
        self.assertEqual(report["metrics"]["few-shot"]["errors"], 1)
        self.assertEqual(report["paired"]["case_ids"], ["X2"])
        self.assertIsNone(report["paired"]["metrics"]["zero-shot"]["citation_anchor_recall"])
