import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

from paperlab.domain import PaperLabError
from paperlab.research import CitationMetadata, ResearchStore
from paperlab.store import PaperStore


class FixtureEmbedder:
    @staticmethod
    def tokenizer(text, **_):
        return {"offset_mapping": [word.span() for word in re.finditer(r"\S+", text)]}

    @staticmethod
    def encode(texts):
        return [[1.0, 0.0, 0.0] for _ in texts]


def pdf_fixture(title: str) -> bytes:
    with pymupdf.open() as document:
        document.set_metadata({
            "title": title,
            "author": "Maya Nguyen; T. Tran",
            "subject": "doi: 10.1234/fixture_v1.",
            "creationDate": "D:20261202100000Z",
        })
        for page_no in (1, 2):
            page = document.new_page()
            page.insert_text(
                (60, 90), f"Page {page_no} reports a repeated-measures design with 24 paired observations."
            )
        return document.tobytes()


class ResearchStoreIntegration(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix="paperlab-research-test-")
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.store = PaperStore(self.directory, FixtureEmbedder())
        self.paper, _ = self.store.ingest("study.pdf", pdf_fixture("Controlled Study"))
        self.other, _ = self.store.ingest("study-b.pdf", pdf_fixture("Pilot Study"))
        self.page_two = next(chunk for chunk in self.store.readable_chunks(self.paper.id) if chunk.page == 2)
        # Model an existing library from before the research tools were introduced.
        self.research = ResearchStore(self.store)

    def test_notes_are_persisted_with_verified_document_and_page(self):
        note = self.research.add_note(
            self.paper.id, annotation="Check how the pairs were selected.",
            chunk_id=self.page_two.id, quote="a repeated-measures design with 24 paired observations.",
        )
        self.assertEqual((note.article_id, note.page, note.chunk_id), (self.paper.id, 2, self.page_two.id))
        repeated = self.research.add_note(
            self.paper.id, chunk_id=self.page_two.id,
            quote="A repeated-measures design with 24 paired observations.",
        )
        self.assertEqual(repeated, note)
        reopened = ResearchStore(PaperStore(self.directory, FixtureEmbedder()))
        self.assertEqual(reopened.list_notes(self.paper.id), [note])
        self.assertEqual(reopened.list_notes(self.other.id), [])
        edited = reopened.update_note(note.id, "Find the inclusion criteria.")
        self.assertEqual(edited.annotation, "Find the inclusion criteria.")
        self.assertEqual(edited.quote, note.quote)
        self.assertEqual(edited.created_at, note.created_at)

    def test_rejects_forged_quote_and_cross_paper_chunk(self):
        with self.assertRaisesRegex(PaperLabError, "không khớp"):
            self.research.add_note(self.paper.id, chunk_id=self.page_two.id, quote="An unrelated excerpt.")
        with self.assertRaisesRegex(PaperLabError, "không khớp"):
            self.research.add_note(self.other.id, chunk_id=self.page_two.id, quote=self.page_two.text)
        self.assertEqual(self.research.list_notes(), [])

    def test_deleting_paper_cascades_to_metadata_and_notes(self):
        self.research.get_metadata(self.paper.id)
        self.research.add_note(self.paper.id, annotation="Compare with the pilot.")
        retained = self.research.add_note(self.other.id, annotation="Review the sensitivity analysis.")
        self.store.delete(self.paper.id)
        with self.store._catalog() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM citation_metadata").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM research_notes").fetchone()[0], 1)
        self.assertEqual(self.research.list_notes(), [retained])
        with self.assertRaises(PaperLabError):
            self.research.get_metadata(self.paper.id)

    def test_metadata_uses_explicit_identifiers_and_roundtrips_edits(self):
        defaults = self.research.get_metadata(self.paper.id)
        self.assertEqual(defaults.title, "Controlled Study")
        self.assertEqual(defaults.authors, ("Maya Nguyen", "T. Tran"))
        self.assertEqual(defaults.doi, "10.1234/fixture_v1")
        self.assertIsNone(defaults.year)
        edited = self.research.save_metadata(self.paper.id, CitationMetadata(
            "   A {Controlled} Comparison & Results ", ("Maya Nguyen", "T. Tran", "Research and Methods Group"),
            2024, "Research & Methods", "https://doi.org/10.1000/reference", "https://example.org/study?a=1&b=2",
        ))
        self.assertEqual(ResearchStore(self.store).get_metadata(self.paper.id), edited)
        export = self.research.export_bibtex((self.paper.id, self.paper.id))
        self.assertEqual(export.count("@misc{"), 1)
        self.assertIn(r"\textbraceleft", export)
        self.assertIn(r"Comparison \& Results", export)
        self.assertIn("{Research and Methods Group}", export)
        self.assertIn("year = {2024}", export)
        self.assertIn("doi = {10.1000/reference}", export)
        self.assertIn("url = {https://example.org/study?a=1&b=2}", export)

    def test_notes_export_separates_evidence_from_personal_annotations(self):
        personal = self.research.add_note(self.paper.id, annotation="Recreate the control setup.")
        self.research.add_note(
            self.paper.id, chunk_id=self.page_two.id, quote=self.page_two.text, annotation="Check *selection*."
        )
        self.research.add_note(self.other.id, annotation="A different paper.")
        export = self.research.export_notes(self.paper.id)
        self.assertIn("## Controlled Study", export)
        self.assertIn("### Trang PDF 2", export)
        self.assertIn("> Page 2 reports", export)
        self.assertIn("**Nhận xét cá nhân**", export)
        self.assertIn(r"Check \*selection\*.", export)
        self.assertIn("### Ghi chú cá nhân", export)
        self.assertNotIn("A different paper.", export)
        self.research.delete_note(personal.id)
        self.assertNotIn("Recreate the control setup.", self.research.export_notes())

    def test_rejects_invalid_citation_metadata(self):
        for metadata in (
            CitationMetadata(" "),
            CitationMetadata("Study", doi="not a doi"),
            CitationMetadata("Study", url="javascript:alert(1)"),
            CitationMetadata("Study", year=0),
        ):
            with self.subTest(metadata=metadata), self.assertRaises(PaperLabError):
                self.research.save_metadata(self.paper.id, metadata)


if __name__ == "__main__":
    unittest.main()
