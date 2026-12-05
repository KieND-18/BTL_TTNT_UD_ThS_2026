import unittest

from paperlab.domain import Article, Chunk, PaperLabError
from paperlab.provider_base import ProviderError
from paperlab.rag import (
    CORPUS_BASE_K,
    CORPUS_FOLLOWUP_K,
    MAX_CORPUS_PAPERS,
    CorpusAnswerOutput,
    CorpusClaim,
    CorpusPlan,
    Reference,
    ResearchAssistant,
)


class CorpusFixture:
    response_query = "Find the evaluation split."

    def __init__(self):
        self.papers = [
            Article(key, title, f"{key}.pdf", 5, 5, 3, "")
            for key, title in (("a", "Summarization"), ("b", "Translation"), ("c", "Other paper"))
        ]
        self.initial = {
            "a": [
                self.chunk("a", 1, "The authors report ROUGE scores on the CleanBench dataset."),
                self.chunk("a", 2, "The evaluation uses a fixed set of prompts."),
            ],
            "b": [
                self.chunk("b", 1, "The authors report BLEU scores on the TestBench dataset."),
                self.chunk("b", 3, "The evaluation uses five translation directions."),
            ],
            "c": [self.chunk("c", 1, "This paper describes an unrelated simulation.")],
        }
        self.followup = {
            "b": [self.initial["b"][0], self.chunk("b", 4, "The held-out evaluation split contains 30 samples.")],
        }
        self.calls = []

    def chunk(self, article_id, page, text):
        title = next(paper.title for paper in self.papers if paper.id == article_id)
        return Chunk(f"{article_id}-{page}", article_id, title, page, page, "evaluation", text)

    def list_articles(self):
        return self.papers

    def readable_chunks(self, article_id):
        return list(self.initial[article_id])

    def search_many(self, queries, article_ids, limit):
        article_id, = article_ids
        return [self.search(query, article_id, limit) for query in queries]

    def search(self, query, article_id, limit):
        self.calls.append((query, article_id, limit))
        sources = self.followup if query == self.response_query else self.initial
        return sources.get(article_id, [])[:limit]


class PlannedComparison:
    def __init__(self, target="P2", invalid_only=False):
        self.target = target
        self.invalid_only = invalid_only
        self.calls = []

    def generate(self, instruction, payload, schema):
        self.calls.append((payload, schema))
        if schema is CorpusPlan:
            return CorpusPlan(search_again=True, query=CorpusFixture.response_query,
                              missing_facet="Thiết lập đánh giá", article_ids=[self.target])
        refs = {}
        for source in payload["sources"]:
            refs.setdefault(source["article_id"], Reference(source_id=source["source_id"], quote=source["text"]))
        missing_ref = CorpusClaim(text="Cross-paper claim without evidence from P2", article_ids=["P1", "P2"],
                                  cross_paper=True, references=[refs["P1"]])
        wrong_paper = CorpusClaim(text="Claim for P1 citing P2", article_ids=["P1"], cross_paper=False,
                                  references=[refs["P2"]])
        mock_claims = [
            CorpusClaim(text="The papers report distinct metrics.", article_ids=["P1", "P2"],
                        cross_paper=True, references=[refs["P1"], refs["P2"]]),
            missing_ref,
            wrong_paper,
        ]
        return CorpusAnswerOutput(claims=mock_claims[1:] if self.invalid_only else mock_claims,
                                  missing=["Cần kiểm tra cùng thiết lập đánh giá."])


class CorpusQuestions(unittest.TestCase):
    question = "What datasets and metrics were used?"

    def setUp(self):
        self.store = CorpusFixture()

    def test_agent_balances_papers_and_checks_per_claim_scope(self):
        model = PlannedComparison()
        answer = ResearchAssistant(self.store, model).ask_corpus(("a", "b"), self.question)

        self.assertEqual(self.store.calls, [
            (self.question, "a", CORPUS_BASE_K),
            (self.question, "b", CORPUS_BASE_K),
            (CorpusFixture.response_query, "b", CORPUS_FOLLOWUP_K),
        ])
        self.assertEqual([schema for _, schema in model.calls], [CorpusPlan, CorpusAnswerOutput])
        self.assertEqual([answer.sources[label].article_id for label in answer.initial], ["a", "b", "a", "b"])
        self.assertEqual([(answer.sources[label].article_id, answer.sources[label].page)
                          for label in answer.additional], [("b", 4)])
        self.assertEqual([claim.text for claim in answer.claims], ["The papers report distinct metrics."])
        self.assertIn("2/2", answer.trace_note)
        self.assertTrue(answer.missing)

    def test_unselected_paper_in_followup_never_becomes_a_search_target(self):
        model = PlannedComparison(target="P3")
        answer = ResearchAssistant(self.store, model).ask_corpus(("a", "b"), self.question)
        self.assertEqual(len(self.store.calls), 2)
        self.assertFalse(answer.followup_query)
        self.assertFalse(answer.additional)

    def test_all_misattributed_citations_trigger_local_fallback_signal(self):
        model = PlannedComparison(invalid_only=True)
        with self.assertRaises(ProviderError) as error:
            ResearchAssistant(self.store, model).ask_corpus(("a", "b"), self.question, agentic=False)
        self.assertEqual(error.exception.kind, "response")
        self.assertEqual([schema for _, schema in model.calls], [CorpusAnswerOutput])

    def test_corpus_selection_is_validated_before_retrieval(self):
        assistant = ResearchAssistant(self.store)
        for selection in (("a", "a"), ("a", "outside"), tuple(map(str, range(MAX_CORPUS_PAPERS + 1)))):
            with self.subTest(selection=selection), self.assertRaises(PaperLabError):
                assistant.ask_corpus(selection, self.question)
        self.assertFalse(self.store.calls)

    def test_local_mode_keeps_relevant_excerpts_for_distinct_metrics(self):
        assistant = ResearchAssistant(self.store)
        answer = assistant.ask_corpus(("a", "b", "c"), "What ROUGE and BLEU scores did the papers report?")
        by_article = {answer.sources[claim.references[0].source_id].article_id: claim for claim in answer.claims}
        self.assertEqual(set(by_article), {"a", "b"})
        self.assertIn("ROUGE", by_article["a"].references[0].quote)
        self.assertIn("BLEU", by_article["b"].references[0].quote)
        self.assertIn("Other paper", answer.missing[0])
        self.assertFalse(answer.additional)


if __name__ == "__main__":
    unittest.main()
