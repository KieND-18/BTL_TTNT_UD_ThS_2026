import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
import pymupdf
from google import genai
from google.genai import types

from paperlab.config import EVAL_PAPERS, ROOT
from paperlab.domain import CRITERIA, PaperLabError, canonical
from paperlab.gemini import Gemini, GeminiError
from paperlab.providers import make_connection
from paperlab.rag import (
    BASE_K,
    FOLLOWUP_K,
    AnswerOutput,
    Claim,
    ComparisonItem,
    ComparisonOutput,
    Plan,
    Reference,
    ResearchAssistant,
    SummaryItem,
    SummaryOutput,
    TranslatedPassage,
    TranslationOutput,
)
from paperlab.store import PaperStore


def quote(source: dict) -> Reference:
    return Reference(source_id=source["source_id"], quote=source["text"][:100])


class FakeGemini:
    def __init__(self, search_again: bool):
        self.search_again = search_again
        self.calls = []

    def generate(self, instruction, payload, schema):
        self.calls.append((schema, payload))
        if schema is Plan:
            return Plan(search_again=self.search_again, missing_facet="Chỉ số đánh giá",
                        query="automatic evaluation full-length ROUGE scores")
        if schema is SummaryOutput:
            return SummaryOutput(items=[
                SummaryItem(criterion=row["criterion"],
                            claim=Claim(text="Có bằng chứng.", references=[quote(row["sources"][0])]))
                for row in payload["criteria"]
            ])
        if schema is ComparisonOutput:
            items = []
            for index, row in enumerate(payload["criteria"]):
                a_ref, b_ref = quote(row["a_sources"][0]), quote(row["b_sources"][0])
                items.append(ComparisonItem(
                    criterion=row["criterion"],
                    a=Claim(text="Bài A", references=[a_ref if index else b_ref]),
                    b=Claim(text="Bài B", references=[b_ref]),
                    difference=Claim(text="So sánh", references=[a_ref, b_ref] if index > 1 else [a_ref]),
                ))
            return ComparisonOutput(items=items)
        if schema is TranslationOutput:
            return TranslationOutput(passages=[
                TranslatedPassage(source_id=row["source_id"], translation=f"Bản dịch của {row['source_id']}.")
                for row in payload["passages"]
            ])
        sources = payload["sources"]
        return AnswerOutput(claims=[
            Claim(text="Có bằng chứng.", references=[quote(sources[-1])]),
            Claim(text="Sai mã nguồn.", references=[Reference(source_id="S404", quote="Nội dung tự tạo.")]),
            Claim(text="Sai trích dẫn.", references=[
                Reference(source_id=sources[0]["source_id"], quote="A manufactured quote that is absent.")
            ]),
        ], missing=[])


class RetrievalIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = TemporaryDirectory(prefix="paperlab-test-")
        cls.addClassCleanup(cls.directory.cleanup)
        cls.store = PaperStore(Path(cls.directory.name))
        cls.papers = cls.store.load_eval()

    def test_index_reopens_and_deduplicates_pdf(self):
        reopened = PaperStore(Path(self.directory.name), self.store.embedder)
        paper = self.papers["cohan"]
        payload = (ROOT / "demo" / EVAL_PAPERS["cohan"][0]).read_bytes()
        self.assertEqual(reopened.pdf(paper.id), payload)
        same, inserted = reopened.ingest("duplicate.pdf", payload)
        self.assertEqual(same, paper)
        self.assertFalse(inserted)

    def test_retrieval_keeps_sources_in_selected_paper(self):
        paper = self.papers["lu"]
        chunks = self.store.search("data sources Microsoft Academic Graph", paper.id, BASE_K)
        self.assertTrue(chunks)
        self.assertTrue(all(chunk.article_id == paper.id and 1 <= chunk.page <= paper.pages
                            and chunk.section != "references" for chunk in chunks))

    def test_local_vietnamese_query_cites_the_english_source(self):
        paper = self.papers["lu"]
        assistant = ResearchAssistant(self.store)
        result = assistant.ask(paper.id, "Hai nguồn dữ liệu gốc của Multi-XScience đến từ đâu?")
        references = [ref for claim in result.claims for ref in claim.references]
        direct = [ref for ref in references
                  if "arxiv" in canonical(ref.quote) and "microsoft academic graph" in canonical(ref.quote)]
        self.assertTrue(direct)
        self.assertEqual({(result.sources[ref.source_id].article_id, result.sources[ref.source_id].page)
                          for ref in direct}, {(paper.id, 2)})

    def test_local_abstains_for_named_benchmark_absent_in_paper(self):
        paper = self.papers["cohan"]
        result = ResearchAssistant(self.store).ask(paper.id, "Có chỉ số BLEU trên WMT trong bài này không?")
        self.assertTrue(result.initial)
        self.assertFalse(result.claims)
        self.assertTrue(result.missing)

    def test_local_cites_numeric_rows_near_the_requested_table(self):
        paper = self.papers["lu"]
        result = ResearchAssistant(self.store).ask(
            paper.id, "What ROUGE-L values are reported in Table 6?"
        )
        matches = [ref for claim in result.claims for ref in claim.references
                   if "pointer-generator 34.11 6.76 30.63" in canonical(ref.quote)]
        self.assertTrue(matches)
        self.assertTrue(all(result.sources[ref.source_id].page == 4 for ref in matches))

    def test_agent_respects_one_followup_and_checks_quotes(self):
        paper = self.papers["cohan"]
        model = FakeGemini(search_again=True)
        with patch.object(self.store, "search", wraps=self.store.search) as retrieve:
            result = ResearchAssistant(self.store, model).ask(paper.id, "Which datasets were used?")
        self.assertEqual([call.args[2] for call in retrieve.call_args_list], [BASE_K, FOLLOWUP_K])
        self.assertTrue(all(call.args[1] == paper.id for call in retrieve.call_args_list))
        self.assertEqual([schema for schema, _ in model.calls], [Plan, AnswerOutput])
        self.assertTrue(result.followup_query)
        self.assertTrue(result.additional)
        self.assertEqual(len(result.claims), 1)
        self.assertTrue(result.missing)
        ref = result.claims[0].references[0]
        self.assertIn(canonical(ref.quote), canonical(result.sources[ref.source_id].text))

    def test_agent_skips_followup_when_sufficient_or_disabled(self):
        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                model = FakeGemini(search_again=False)
                paper = self.papers["cohan"]
                with patch.object(self.store, "search", wraps=self.store.search) as retrieve:
                    result = ResearchAssistant(self.store, model).ask(paper.id, "Which datasets were used?", enabled)
                self.assertEqual(retrieve.call_count, 1)
                self.assertFalse(result.followup_query)
                self.assertEqual([schema for schema, _ in model.calls], [Plan, AnswerOutput] if enabled else [AnswerOutput])

    def test_invalid_agent_plan_still_answers_from_the_initial_sources(self):
        paper = self.papers["cohan"]
        model = FakeGemini(search_again=False)
        original = model.generate

        def invalid_plan(instruction, payload, schema):
            if schema is Plan:
                raise GeminiError("Invalid plan format.", "response")
            return original(instruction, payload, schema)

        with patch.object(model, "generate", side_effect=invalid_plan):
            result = ResearchAssistant(self.store, model).ask(paper.id, "Which datasets were used?")
        self.assertTrue(result.claims)
        self.assertFalse(result.additional)
        self.assertIn("lượt đầu", result.trace_note)

    def test_workbench_switches_to_local_when_gemini_hits_quota(self):
        from streamlit.testing.v1 import AppTest

        def rate_limited(request):
            return httpx.Response(429, json={"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}})

        fixture = httpx.Client(transport=httpx.MockTransport(rate_limited))
        fake_client = genai.Client(api_key="fixture-key", http_options=types.HttpOptions(httpx_client=fixture))
        with (patch.dict("os.environ", {"GEMINI_API_KEY": "fixture-key"}),
              patch("paperlab.config.DATA_DIR", Path(self.directory.name)),
              patch("google.genai.Client", return_value=fake_client)):
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=45)
            app.session_state.api_connections = {"gemini": make_connection("gemini", "fixture-model", "fixture-key")}
            app.session_state.active_provider = "gemini"
            app.run()
            app.chat_input[0].set_value("Bài Multi-XScience lấy dữ liệu gốc từ đâu?").run()
        self.assertFalse(app.exception)
        self.assertIsNone(app.session_state.active_provider)
        self.assertTrue(any("hạn mức" in warning.value for warning in app.warning))
        article = app.session_state.active_source
        answer = app.session_state.history[article][-1][1]
        self.assertFalse(answer.generated)
        self.assertTrue(answer.result.claims)

    def test_workbench_drafts_suggestions_and_opens_cited_pdf_page(self):
        from streamlit.testing.v1 import AppTest

        paper = self.papers["lu"]
        with (patch.dict("os.environ", {"GEMINI_API_KEY": ""}),
              patch("paperlab.config.DATA_DIR", Path(self.directory.name))):
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=45).run()
            app.button(key=f"pick_{paper.id}").click().run()
            app.button(key="suggest_pass1_0").click().run()
            self.assertFalse(app.chat_message)

            app.chat_input[0].set_value("Bài Multi-XScience lấy dữ liệu gốc từ đâu?").run()
            reference = next(button for button in app.button if button.key and button.key.startswith("cite_")
                             and button.label.endswith("trang 2"))
            reference.click().run()
            self.assertEqual(app.session_state.mobile_navigation, "tools")
            self.assertEqual(app.session_state.reading_citation.chunk.article_id, paper.id)
            app.button(key="citation_open_page").click().run()
            self.assertEqual(app.number_input[0].value, 2)
            self.assertFalse(app.exception)

    def test_prompt_lab_previews_offline_and_sends_only_the_explicit_pair(self):
        from streamlit.testing.v1 import AppTest

        requests = []

        def respond(request):
            body = json.loads(request.content)
            requests.append(body)
            payload = json.loads(body["contents"][0]["parts"][0]["text"])
            answer = AnswerOutput(claims=[Claim(text="Có dẫn chứng.", references=[quote(payload["sources"][0])])],
                                  missing=[])
            return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": [
                {"text": answer.model_dump_json()}
            ]}, "finishReason": "STOP"}]})

        with httpx.Client(transport=httpx.MockTransport(respond)) as fixture:
            client = genai.Client(api_key="fixture-key", http_options=types.HttpOptions(httpx_client=fixture))
            with (patch.dict("os.environ", {"GEMINI_API_KEY": "fixture-key"}),
                  patch("paperlab.config.DATA_DIR", Path(self.directory.name)),
                  patch("google.genai.Client", return_value=client)):
                # AppTest reruns the whole script for dialog widgets.
                app = AppTest.from_string("""
from app import current_backend, open_store, prompt_tool
from paperlab.config import DATA_DIR

store = open_store(DATA_DIR)
articles = {article.id: article for article in store.list_articles()}
prompt_tool(store, articles, next(iter(articles)), current_backend())
""", default_timeout=45)
                app.session_state.api_connections = {"gemini": make_connection("gemini", "fixture-model", "fixture-key")}
                app.session_state.active_provider = "gemini"
                app.run()
                next(field for field in app.text_area if field.label == "Câu hỏi thử nghiệm").set_value(
                    "Bài báo sử dụng dữ liệu nào?"
                )
                next(button for button in app.button if button.label == "Chuẩn bị ngữ cảnh").click().run()
                self.assertFalse(app.exception)
                self.assertTrue(app.session_state.prompt_case.sources)
                self.assertEqual(requests, [])
                next(button for button in app.button if button.label == "Chạy so sánh").click().run()

        self.assertFalse(app.exception)
        self.assertEqual(len(requests), 2)
        zero, few = requests
        self.assertEqual(zero["contents"], few["contents"])
        self.assertEqual(zero["generationConfig"], few["generationConfig"])
        zero_instruction = zero["systemInstruction"]["parts"][0]["text"]
        few_instruction = few["systemInstruction"]["parts"][0]["text"]
        self.assertTrue(few_instruction.startswith(zero_instruction))
        self.assertNotEqual(zero_instruction, few_instruction)
        self.assertEqual([trial.valid_citations for trial in app.session_state.prompt_trials[1]], [1, 1])

    def test_summary_and_comparison_keep_criterion_and_paper_scope(self):
        a, b = (self.papers[key].id for key in ("cohan", "lu"))
        assistant = ResearchAssistant(self.store, FakeGemini(search_again=False))
        summary = assistant.summarize(a)
        self.assertEqual([item.criterion for item in summary.items], [item.key for item in CRITERIA])
        self.assertEqual(len(CRITERIA), 6)
        self.assertIn("applicability", {item.key for item in CRITERIA})
        self.assertTrue(all(item.claim for item in summary.items))
        result = assistant.compare(a, b)
        self.assertIsNone(result.items[0].a)
        self.assertIsNone(result.items[0].difference)
        self.assertIsNone(result.items[1].difference)
        for row in result.items[2:]:
            self.assertEqual({result.sources[ref.source_id].article_id for ref in row.difference.references}, {a, b})
        with self.assertRaisesRegex(PaperLabError, "khác nhau"):
            assistant.compare(a, a)

    def test_translate_keeps_section_order_and_source_pages(self):
        paper = self.papers["lu"]
        local = ResearchAssistant(self.store).translate(paper.id, ("abstract", "introduction"))
        self.assertFalse(local.translated)
        self.assertTrue(local.units)
        self.assertEqual(local.sections, ("abstract", "introduction"))
        self.assertTrue(all(unit.chunk.article_id == paper.id and unit.translation == "" for unit in local.units))
        self.assertLessEqual(len(local.units), 6)
        model = FakeGemini(search_again=False)
        translated = ResearchAssistant(self.store, model).translate(paper.id, ("abstract",))
        self.assertTrue(translated.translated)
        self.assertTrue(all(unit.translation.startswith("Bản dịch của ") for unit in translated.units))
        self.assertEqual({unit.chunk.article_id for unit in translated.units}, {paper.id})
        self.assertEqual(model.calls[-1][0], TranslationOutput)
        with self.assertRaisesRegex(PaperLabError, "hợp lệ"):
            ResearchAssistant(self.store).translate(paper.id, ("references",))

    def test_upload_and_delete_update_both_indexes(self):
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((45, 85), "We compare an index of sources on a small PDF corpus.")
            payload = document.tobytes()
        paper, added = self.store.ingest("test.pdf", payload)
        self.assertTrue(added)
        self.assertTrue(self.store.search("small PDF corpus", paper.id, BASE_K))
        self.store.delete(paper.id)
        self.assertFalse(self.store.index.get(where={"article_id": paper.id})["ids"])
        with self.assertRaises(PaperLabError):
            self.store.pdf(paper.id)
        with self.assertRaises(PaperLabError):
            self.store.search("small PDF corpus", paper.id, BASE_K)

    def test_scan_and_damaged_pdf_are_rejected(self):
        with pymupdf.open() as document:
            document.new_page()
            blank = document.tobytes()
        for payload, expected in ((blank, "OCR"), (b"not a PDF", "Không mở")):
            with self.subTest(expected=expected):
                with self.assertRaisesRegex(PaperLabError, expected):
                    self.store.ingest("test.pdf", payload)


class GeminiContract(unittest.TestCase):
    def test_structured_response_through_sdk_without_external_request(self):
        def respond(request):
            body = json.loads(request.content)
            self.assertIn(":generateContent", request.url.path)
            self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
            self.assertIn("responseJsonSchema", body["generationConfig"])
            response = {"claims": [], "missing": ["Thiếu bằng chứng."]}
            return httpx.Response(200, json={"candidates": [{
                "content": {"parts": [{"text": json.dumps(response)}], "role": "model"},
                "finishReason": "STOP",
            }]})

        http_client = httpx.Client(transport=httpx.MockTransport(respond))
        client = genai.Client(api_key="local-test-key", http_options=types.HttpOptions(httpx_client=http_client))
        with patch("google.genai.Client", return_value=client), Gemini("local-test-key", "test-model") as model:
            result = model.generate("Đọc nguồn.", {"sources": []}, AnswerOutput)
        self.assertEqual(result.missing, ["Thiếu bằng chứng."])


if __name__ == "__main__":
    unittest.main()
