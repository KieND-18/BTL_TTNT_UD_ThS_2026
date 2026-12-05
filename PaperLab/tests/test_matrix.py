import csv
import io
import unittest
from dataclasses import replace

from paperlab.domain import Article, Chunk, PaperLabError, canonical
from paperlab.matrix import (
    MATRIX_CRITERIA,
    MISSING_MATRIX_EVIDENCE,
    EvidenceMatrix,
    MatrixCell,
    MatrixRow,
    build_evidence_matrix,
    export_matrix_csv,
)


class DemoMatrixStore:
    def __init__(self):
        self.articles = {
            name: Article(name, f"Bài {name}", f"{name}.pdf", 5, 5, 1, "")
            for name in ("a", "b", "omitted")
        }
        self.chunks = {
            "a": [
                Chunk("a-p1", "a", "Bài a", 1, 0, "data",
                      "Researchers have constructed training data from news articles and reference publications."),
                Chunk("a-p2", "a", "Bài a", 2, 1, "data",
                      "Our dataset is created by combining independent samples from two established repositories."),
                Chunk("a-p3", "a", "Bài a", 3, 2, "results",
                      "The results show that the transformation reduced median error by 13 percent."),
                Chunk("a-invalid", "a", "Bài a", 19, 3, "limitations",
                      "The main limitation of our research is the lack of observations in this fabricated page."),
            ],
            "b": [
                Chunk("b-p4", "b", "Bài b", 4, 0, "appendix",
                      "Our implementation is available at https://github.com/example/research-artifact."),
                Chunk("b-p3", "b", "Bài b", 3, 2, "related",
                      "The limitations of the approach reported by the previous authors are substantial."),
            ],
            "omitted": [
                Chunk("o-p1", "omitted", "Bài omitted", 1, 0, "limitations",
                      "Our main limitation was due to instrument uncertainty across sites and sampling periods."),
            ],
        }
        self.retrieved = []

    def list_articles(self):
        return list(self.articles.values())

    def search_many(self, queries, article_ids, limit):
        self.retrieved.append(article_ids)
        return [self.chunks[article_ids[0]][:limit] for _ in queries]

    def readable_chunks(self, article_id):
        return self.chunks[article_id] + self.chunks["omitted"]


class EvidenceMatrixTest(unittest.TestCase):
    def test_paper_order_and_grounded_scope(self):
        store = DemoMatrixStore()
        matrix = build_evidence_matrix(store, ("b", "a"))
        self.assertEqual([row.article.id for row in matrix.rows], ["b", "a"])
        self.assertEqual(store.retrieved, [("b",), ("a",)])
        first, second = matrix.rows
        self.assertEqual(first.cells["reproducibility"].source.page, 4)
        self.assertEqual(second.cells["data"].source.page, 2)
        self.assertEqual(second.cells["results"].source.page, 3)
        for row in matrix.rows:
            self.assertIsNone(row.cells["limitations"])
            for cell in row.cells.values():
                if cell is not None:
                    self.assertEqual(cell.source.article_id, row.article.id)
                    self.assertIn(canonical(cell.quote), canonical(cell.source.text))

    def test_invalid_selections_do_not_retrieve(self):
        store = DemoMatrixStore()
        for ids in (("a",), ("a", "a"), ("a", "missing"), tuple(str(i) for i in range(7))):
            with self.subTest(ids=ids), self.assertRaises(PaperLabError):
                build_evidence_matrix(store, ids)
        self.assertEqual(store.retrieved, [])

    def test_export_pages_missing_cells_and_formula_prefix(self):
        store = DemoMatrixStore()
        criterion = MATRIX_CRITERIA[0]
        quote = '\u200b ＝sum(1, 2) "quoted"\nsecond line'
        source = replace(store.chunks["a"][1], text=quote)
        first = replace(store.articles["a"], title="\t@research", filename="-file.pdf")
        matrix = EvidenceMatrix(
            (criterion,),
            (MatrixRow(first, {criterion.key: MatrixCell(quote, source)}),
             MatrixRow(store.articles["b"], {criterion.key: None})),
        )
        payload = export_matrix_csv(matrix)
        self.assertTrue(payload.startswith(b"\xef\xbb\xbf"))
        one, two = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))
        self.assertEqual(one["Bài báo"], "(văn bản) \t@research")
        self.assertEqual(one["Tệp PDF"], "(văn bản) -file.pdf")
        self.assertEqual(one[criterion.label], "(văn bản) " + quote)
        self.assertEqual(one[f"{criterion.label} · Trang PDF"], "2")
        self.assertEqual(one[f"{criterion.label} · Mã đoạn"], "a-p2")
        self.assertEqual(two[criterion.label], MISSING_MATRIX_EVIDENCE)
        self.assertEqual(two[f"{criterion.label} · Trang PDF"], "")
