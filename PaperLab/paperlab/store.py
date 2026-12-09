import hashlib
import logging
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock

from .config import DEMO_PAPERS, EMBEDDING_MODEL, EMBEDDING_PATH, EMBEDDING_REVISION, EVAL_PAPERS, ROOT
from .domain import Article, Chunk, PaperLabError
from .pdf import read_pdf

LOGGER = logging.getLogger(__name__)
COLLECTION = "paperlab-minilm-v1"


class Embedder:
    def __init__(self, model_path: str = EMBEDDING_PATH):
        self.model_path = model_path
        self._model = None
        self._lock = RLock()

    @property
    def model(self):
        with self._lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                try:
                    revision = EMBEDDING_REVISION if self.model_path == EMBEDDING_MODEL else None
                    self._model = SentenceTransformer(self.model_path, revision=revision, device="cpu")
                except (OSError, RuntimeError, ValueError) as error:
                    raise PaperLabError(
                        "Không tải được MiniLM. Kiểm tra mạng hoặc đặt PAPERLAB_EMBEDDING_PATH "
                        "đến bản sao mô hình đã tải."
                    ) from error
            return self._model

    @property
    def tokenizer(self):
        return self.model.tokenizer

    def encode(self, texts: list[str]) -> list[list[float]]:
        with self._lock:
            return self.model.encode(
                texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False
            ).tolist()


class PaperStore:
    """SQLite quản lý thư viện PDF. Chroma chỉ truy xuất trong các bài đã xuất bản vào thư viện."""

    def __init__(self, directory: Path, embedder: Embedder | None = None):
        import chromadb

        directory.mkdir(parents=True, exist_ok=True)
        self.catalog_path = directory / "library.sqlite3"
        self.client = chromadb.PersistentClient(path=str(directory / "chroma"))
        self.index = self.client.get_or_create_collection(
            COLLECTION, embedding_function=None, configuration={"hnsw": {"space": "cosine"}}
        )
        self.embedder = embedder or Embedder()
        self.lock = RLock()
        with self._catalog() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS articles (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, filename TEXT NOT NULL,
                    pages INTEGER NOT NULL, text_pages INTEGER NOT NULL, chunks INTEGER NOT NULL,
                    added_at TEXT NOT NULL, pdf BLOB NOT NULL
                )
            """)

    @contextmanager
    def _catalog(self):
        db = sqlite3.connect(self.catalog_path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db
        finally:
            db.close()

    def list_articles(self) -> list[Article]:
        with self._catalog() as db:
            records = db.execute("""
                SELECT id, title, filename, pages, text_pages, chunks, added_at
                FROM articles ORDER BY added_at DESC, id
            """).fetchall()
        return [Article(**dict(row)) for row in records]

    def _article(self, article_id: str) -> Article | None:
        with self._catalog() as db:
            row = db.execute("""
                SELECT id, title, filename, pages, text_pages, chunks, added_at FROM articles WHERE id = ?
            """, (article_id,)).fetchone()
        return Article(**dict(row)) if row else None

    def ingest(self, filename: str, pdf: bytes, title: str | None = None) -> tuple[Article, bool]:
        filename = Path(filename.replace("\\", "/")).name[:255] or "article.pdf"
        article_id = hashlib.sha256(pdf).hexdigest()
        with self.lock:
            if existing := self._article(article_id):
                return existing, False
            name, pages, text_pages, chunks = read_pdf(pdf, filename, article_id, self.embedder.tokenizer, title)
            added_at = datetime.now(UTC).isoformat(timespec="microseconds")
            article = Article(article_id, name, filename, pages, text_pages, len(chunks), added_at)
            where = {"article_id": article_id}
            self.index.delete(where=where)
            try:
                for start in range(0, len(chunks), 128):
                    batch = chunks[start:start + 128]
                    self.index.upsert(
                        ids=[chunk.id for chunk in batch],
                        documents=[chunk.text for chunk in batch],
                        embeddings=self.embedder.encode([chunk.text for chunk in batch]),
                        metadatas=[{
                            "article_id": chunk.article_id, "title": chunk.title, "page": chunk.page,
                            "ordinal": chunk.ordinal, "section": chunk.section,
                        } for chunk in batch],
                    )
                with self._catalog() as db:
                    db.execute("INSERT INTO articles VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (
                        article.id, article.title, article.filename, article.pages, article.text_pages,
                        article.chunks, article.added_at, pdf,
                    ))
            except Exception:
                try:
                    self.index.delete(where=where)
                except Exception:
                    LOGGER.exception("Không thể dọn chỉ mục chưa hoàn tất.")
                raise
        return article, True

    def _load_bundle(self, papers: dict[str, tuple[str, str, str]]) -> dict[str, Article]:
        return {
            key: self.ingest(Path(filename).name, (ROOT / "demo" / filename).read_bytes(), title)[0]
            for key, (filename, title, _) in papers.items()
        }

    def load_demo(self) -> dict[str, Article]:
        """Nạp bộ SemCom (+ y sinh/đeo) dùng cho demo ứng dụng."""
        return self._load_bundle(DEMO_PAPERS)

    def load_eval(self) -> dict[str, Article]:
        """Nạp bộ ACL cũ dùng cho evaluation/tests."""
        return self._load_bundle(EVAL_PAPERS)

    def clear_library(self) -> int:
        """Xóa toàn bộ bài trong SQLite + Chroma. Trả về số bài đã gỡ."""
        with self.lock:
            articles = self.list_articles()
            for article in articles:
                with self._catalog() as db:
                    db.execute("DELETE FROM articles WHERE id = ?", (article.id,))
                self.index.delete(where={"article_id": article.id})
            return len(articles)

    def pdf(self, article_id: str) -> bytes:
        with self._catalog() as db:
            row = db.execute("SELECT pdf FROM articles WHERE id = ?", (article_id,)).fetchone()
        if row is None:
            raise PaperLabError("Bài báo đã được gỡ khỏi thư viện.")
        return row["pdf"]

    def delete(self, article_id: str) -> None:
        with self.lock:
            with self._catalog() as db:
                db.execute("DELETE FROM articles WHERE id = ?", (article_id,))
            self.index.delete(where={"article_id": article_id})

    def _require_articles(self, article_ids: tuple[str, ...]) -> None:
        if not article_ids:
            raise PaperLabError("Hãy chọn bài báo hiện có trong thư viện.")
        wanted = set(article_ids)
        with self._catalog() as db:
            placeholders = ", ".join("?" * len(wanted))
            found = db.execute(f"SELECT COUNT(*) FROM articles WHERE id IN ({placeholders})", tuple(wanted)).fetchone()[0]
        if found != len(wanted):
            raise PaperLabError("Hãy chọn bài báo hiện có trong thư viện.")

    @staticmethod
    def _chunks(ids, documents, metadatas) -> list[Chunk]:
        return [Chunk(id=chunk_id, text=document, **metadata)
                for chunk_id, document, metadata in zip(ids, documents, metadatas, strict=True)]

    def sections(self, article_id: str, sections: tuple[str, ...]) -> list[Chunk]:
        with self.lock:
            self._require_articles((article_id,))
            result = self.index.get(
                where={"$and": [{"article_id": article_id}, {"section": {"$in": list(sections)}}]},
                include=["documents", "metadatas"],
            )
        return sorted(self._chunks(result["ids"], result["documents"], result["metadatas"]),
                      key=lambda chunk: chunk.ordinal)

    def readable_chunks(self, article_id: str) -> list[Chunk]:
        with self.lock:
            self._require_articles((article_id,))
            result = self.index.get(
                where={"$and": [{"article_id": article_id}, {"section": {"$ne": "references"}}]},
                include=["documents", "metadatas"],
            )
        return self._chunks(result["ids"], result["documents"], result["metadatas"])

    def get_chunk(self, article_id: str, chunk_id: str) -> Chunk | None:
        with self.lock:
            result = self.index.get(
                ids=[chunk_id], where={"article_id": article_id},
                include=["documents", "metadatas"],
            )
        chunks = self._chunks(result["ids"], result["documents"], result["metadatas"])
        return chunks[0] if chunks else None

    def search_many(self, queries: list[str], article_ids: tuple[str, ...], limit: int) -> list[list[Chunk]]:
        with self.lock:
            self._require_articles(article_ids)
            result = self.index.query(
                query_embeddings=self.embedder.encode(queries),
                where={"$and": [{"article_id": {"$in": list(article_ids)}}, {"section": {"$ne": "references"}}]},
                n_results=limit,
                include=["documents", "metadatas"],
            )
        return [self._chunks(ids, docs, metas) for ids, docs, metas in zip(
            result["ids"], result["documents"], result["metadatas"], strict=True
        )]

    def search(self, query: str, article_id: str, limit: int) -> list[Chunk]:
        return self.search_many([query], (article_id,), limit)[0]
