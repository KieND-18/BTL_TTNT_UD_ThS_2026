import unittest
from unittest.mock import Mock

from paperlab.domain import Chunk
from paperlab.gemini import GeminiError
from paperlab.prompt_study import prepare_prompt_case, run_prompt_trial
from paperlab.prompts import PROFILES, prompt_instruction
from paperlab.rag import BASE_K, AnswerOutput, Claim, Reference, ResearchAssistant


SOURCE_TEXT = "The authors collected 510 examples for the final test set."


class PromptProfilesTest(unittest.TestCase):
    def setUp(self):
        self.store = Mock()
        self.store.search.return_value = [Chunk(
            id="part-1", article_id="article-a", title="Example paper", page=2,
            ordinal=0, section="evaluation", text=SOURCE_TEXT,
        )]
        self.valid = Claim(text="Tập kiểm thử có 510 mẫu.", references=[Reference(source_id="S1", quote=SOURCE_TEXT)])

    def test_pair_changes_only_synthetic_examples_and_reuses_retrieval(self):
        case = prepare_prompt_case(self.store, "article-a", "Có bao nhiêu mẫu kiểm thử?")
        model = Mock()
        model.generate.return_value = AnswerOutput(claims=[self.valid], missing=[])
        trials = [run_prompt_trial(model, case, profile) for profile in PROFILES]

        self.store.search.assert_called_once_with(case.question, "article-a", BASE_K)
        zero, few = (call.args for call in model.generate.call_args_list)
        self.assertEqual(zero[1:], few[1:])
        self.assertTrue(few[0].startswith(zero[0]))
        self.assertNotIn("EX_A", zero[0])
        self.assertIn("EX_A", few[0])
        self.assertIn("EX_B", few[0])
        self.assertNotIn("EX_A", str(zero[1]))
        self.assertEqual([trial.valid_citations for trial in trials], [1, 1])
        self.assertEqual([trial.result.sources["S1"].page for trial in trials], [2, 2])

    def test_trial_separates_invalid_model_citations_from_abstention(self):
        case = prepare_prompt_case(self.store, "article-a", "Nêu bằng chứng trong bài báo.")
        model = Mock()
        model.generate.return_value = AnswerOutput(
            claims=[self.valid, Claim(text="Nhận định sai nguồn", references=[
                Reference(source_id="EX_A", quote=SOURCE_TEXT),
                Reference(source_id="S1", quote="This sentence was not present in the indexed paper."),
            ])],
            missing=[],
        )
        trial = run_prompt_trial(model, case, "few-shot")
        self.assertEqual((trial.total_citations, trial.valid_citations, trial.rejected_claims), (3, 1, 1))
        self.assertEqual(trial.result.claims, [self.valid])

    def test_trial_reports_model_error_as_its_own_outcome(self):
        case = prepare_prompt_case(self.store, "article-a", "Có bao nhiêu mẫu kiểm thử?")
        model = Mock()
        model.generate.side_effect = GeminiError("Lỗi kiểm thử", "network")
        trial = run_prompt_trial(model, case, "zero-shot")
        self.assertEqual(trial.error, "Lỗi kiểm thử")
        self.assertIsNone(trial.result)

    def test_single_paper_chat_uses_the_selected_prompt(self):
        model = Mock()
        model.generate.return_value = AnswerOutput(claims=[self.valid], missing=[])
        answer = ResearchAssistant(self.store, model).ask(
            "article-a", "Có bao nhiêu mẫu kiểm thử?", agentic=False, prompt_profile="zero-shot",
        )
        self.assertEqual(model.generate.call_args.args[0], prompt_instruction("zero-shot"))
        self.assertEqual(answer.claims, [self.valid])


if __name__ == "__main__":
    unittest.main()
