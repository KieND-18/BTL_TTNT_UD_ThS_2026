import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape
from urllib.parse import unquote, urlsplit

import pymupdf

from .config import DEMO_PAPERS, EVAL_PAPERS
from .domain import PaperLabError, canonical
from .store import PaperStore

_PAPER_URLS = {**DEMO_PAPERS, **EVAL_PAPERS}


@dataclass(frozen=True)
class CitationMetadata:
    title: str
    authors: tuple[str, ...] = ()
    year: int | None = None
    venue: str = ""
    doi: str = ""
    url: str = ""


@dataclass(frozen=True)
class ResearchNote:
    id: int
    article_id: str
    article_title: str
    page: int | None
    chunk_id: str | None
    quote: str
    annotation: str
    created_at: str
    updated_at: str


# Map content hashes so a PDF that merely shares a filename cannot inherit these details.
_DEMO_REFERENCES = {
    # Bộ SemCom / y sinh đeo (demo ứng dụng)
    "55e9532aa8d375164ae6bed6a688a30695b5e9ff5a46de768eaadf9cc69303d6": (
        "deepsc", ("Huiqiang Xie", "Zhijin Qin", "Geoffrey Ye Li", "Biing-Hwang Juang"),
        2021, "IEEE Transactions on Signal Processing", "",
    ),
    "521dcf071d27a4a087ce9b1382f2489d05635693d422ec6008da095fcd1aecda": (
        "ldeepsc", ("Huiqiang Xie", "Zhijin Qin"),
        2020, "IEEE Journal on Selected Areas in Communications", "",
    ),
    "0714f11ab0c8b0f035ecafe3db7e8abdfd9d13e1a413a9125225bb9b78f619cd": (
        "survey_2022", ("Sridhar Iyer", "Rajashri Khanai"),
        2022, "arXiv preprint", "",
    ),
    "7bb0d813cd9a319fec4784b981e157d2fe3ac8e8680c69c9282b71bb9138d668": (
        "survey_2025",
        ("Loc X. Nguyen", "Avi Deb Raha", "Pyae Sone Aung", "Dusit Niyato", "Zhu Han", "Choong Seon Hong"),
        2025, "IEEE Communications Surveys & Tutorials", "",
    ),
    "2378dca853abf862c459f41c3ed324eba83b7e5200fc339b484cae109c3d1f7b": (
        "std_6g", (),
        2025, "arXiv preprint", "",
    ),
    "e12fc3846b1f72c8574c18acb788ee58a7356be02f66e4377835be3994064f01": (
        "edge_sec", ("Milin Zhang", "Mohammad Abdi", "Venkat R. Dasari"),
        2024, "arXiv preprint", "",
    ),
    "423a522dbe783c042219b1135023a4237edd34e9033323ca88d4daa18bd203cc": (
        "hywban",
        ("Simone Soderi", "Mariella Sarestoniemi", "Syifaul Fuada",
         "Matti Hamalainen", "Marcos Katz", "Jari Iinatti"),
        2024, "Digital Health and Wireless Solutions", "10.1007/978-3-031-59091-7_24",
    ),
    "144029e2773159ac939308559784d6d787de8e691b8844fc9f24c34e6bd88ef0": (
        "iscsc_ehealth",
        ("Yinchao Yang", "Yahao Ding", "Zhaohui Yang", "Chongwen Huang",
         "Zhaoyang Zhang", "Dusit Niyato", "Mohammad Shikh-Bahaei"),
        2025, "arXiv preprint", "",
    ),
    "57bf43402e355907fa31639c176f0bb2d1160e30b363b9c54151c4c297179c81": (
        "iscsc_secure", (),
        2024, "arXiv preprint", "",
    ),
    "ebe611453b438fe11d93daef416d73914e1131f4043cb612be9bd782cdd14c9c": (
        "esi_ecg", (),
        2024, "arXiv preprint", "",
    ),
    # Bộ ACL cũ (evaluation)
    "41668e9c431f5695f7a390e45564d14c7d0f5364a5286f9a4d399e28f53b9748": (
        "cohan", ("Arman Cohan", "Franck Dernoncourt", "Doo Soon Kim", "Trung Bui",
                  "Seokhwan Kim", "Walter Chang", "Nazli Goharian"),
        2018, "NAACL-HLT", "10.18653/v1/N18-2097",
    ),
    "3bdd64101b101b7f1c10615de2bb5907ff0df0ebd2d75a837c97e2372ff4202f": (
        "lu", ("Yao Lu", "Yue Dong", "Laurent Charlin"),
        2020, "EMNLP", "10.18653/v1/2020.emnlp-main.648",
    ),
}
_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)", re.I)
_EXPLICIT_DOI = re.compile(
    r"(?:\bdoi\s*:\s*|\bdoi\.org/|<prism:doi>\s*|\bprism:doi\s*=\s*['\"])"
    r"(10\.\d{4,9}/[-._;()/:A-Z0-9]+)",
    re.I,
)
_NOTE_SELECT = """
    SELECT n.id, n.article_id, COALESCE(m.title, a.title) AS article_title,
           n.page, n.chunk_id, n.quote, n.annotation, n.created_at, n.updated_at
    FROM research_notes n
    JOIN articles a ON a.id = n.article_id
    LEFT JOIN citation_metadata m ON m.article_id = n.article_id
"""
_TEX_ESCAPES = str.maketrans({
    "\\": r"{\textbackslash}", "{": r"{\textbraceleft}", "}": r"{\textbraceright}",
    "&": r"\&", "%": r"\%", "$": r"\$", "_": r"\_", "#": r"\#",
    "~": r"{\textasciitilde}", "^": r"{\textasciicircum}",
})


def _timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def _tidy_doi(candidate: str) -> str:
    doi = candidate.rstrip(".,;")
    while doi.endswith(")") and doi.count(")") > doi.count("("):
        doi = doi[:-1]
    return doi


def _validate_metadata(metadata: CitationMetadata) -> CitationMetadata:
    title = " ".join(metadata.title.split())
    if not title:
        raise PaperLabError("Hãy nhập tiêu đề để xuất trích dẫn.")
    if metadata.year is not None and (
        type(metadata.year) is not int or not 1 <= metadata.year <= 9999
    ):
        raise PaperLabError("Năm xuất bản cần là một số nguyên từ 1 đến 9999.")
    doi = _DOI_PREFIX.sub("", metadata.doi.strip())
    if doi and not re.fullmatch(r"10\.\d{4,9}/[!-~]+", doi, re.I):
        raise PaperLabError("DOI cần có dạng 10.xxxx/định-danh.")
    url = metadata.url.strip()
    if url:
        try:
            address = urlsplit(url)
            valid = (
                not any(char.isspace() or ord(char) < 32 for char in url)
                and address.scheme in {"http", "https"}
                and bool(address.hostname)
                and address.username is None
            )
        except ValueError:
            valid = False
        if not valid:
            raise PaperLabError("URL cần là một địa chỉ HTTP hoặc HTTPS đầy đủ.")
    return CitationMetadata(
        title, tuple(name.strip() for name in metadata.authors if name.strip()),
        metadata.year, " ".join(metadata.venue.split()), doi, url,
    )


def _pdf_metadata(article_id: str, title: str, store: PaperStore) -> CitationMetadata:
    if article_id in _DEMO_REFERENCES:
        demo, authors, year, venue, doi = _DEMO_REFERENCES[article_id]
        return CitationMetadata(title, authors, year, venue, doi, _PAPER_URLS[demo][2])

    try:
        with pymupdf.open(stream=store.pdf(article_id), filetype="pdf") as document:
            info = document.metadata or {}
            first_page = document[0]
            links = (link.get("uri", "") for link in first_page.get_links())
            candidates = (
                info.get("subject", ""), info.get("keywords", ""), document.get_xml_metadata(),
                first_page.get_text(), *links,
            )
    except (RuntimeError, ValueError):
        return CitationMetadata(title)
    # Import only explicitly labeled identifiers. A creation date need not be a publication date.
    dois = {
        value.casefold(): value
        for item in candidates if item
        for match in _EXPLICIT_DOI.finditer(unquote(item))
        if (value := _tidy_doi(match.group(1)))
    }
    author = info.get("author") or ""
    authors = tuple(name.strip() for name in re.split(r";|\n|\s+and\s+", author) if name.strip())
    return CitationMetadata(title, authors=authors, doi=next(iter(dois.values())) if len(dois) == 1 else "")


def _markdown_text(value: str) -> str:
    value = escape(value, quote=False)
    return re.sub(r"([\\`*_[\]~|#+!-])", r"\\\1", value)


def _bib_value(value: str) -> str:
    return " ".join(value.split()).translate(_TEX_ESCAPES)


def _bib_entry(article_id: str, meta: CitationMetadata) -> str:
    authors = []
    for author in meta.authors:
        name = _bib_value(author)
        authors.append("{" + name + "}" if " and " in name else name)
    fields = (
        ("title", "{" + _bib_value(meta.title) + "}"),
        ("author", " and ".join(authors)),
        ("year", str(meta.year) if meta.year is not None else ""),
        ("howpublished", _bib_value(meta.venue)),
        ("doi", meta.doi),
        ("url", meta.url),
    )
    lines = [f"@misc{{paperlab-{article_id[:12]},"]
    for name, value in fields:
        if value:
            # DOI and URL preserve their literal spellings for reference-manager import.
            raw = value.replace("{", "%7B").replace("}", "%7D") if name in {"doi", "url"} else value
            lines.append(f"  {name} = {{{raw}}},")
    return "\n".join([*lines, "}"])


class ResearchStore:
    """Personal annotations and citation metadata in the library's local SQLite catalog."""

    def __init__(self, store: PaperStore):
        self.store = store
        with self.store._catalog() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS citation_metadata (
                    article_id TEXT PRIMARY KEY REFERENCES articles(id) ON DELETE CASCADE,
                    title TEXT NOT NULL, authors TEXT NOT NULL, year INTEGER,
                    venue TEXT NOT NULL, doi TEXT NOT NULL, url TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS research_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    article_id TEXT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
                    page INTEGER CHECK (page >= 1), chunk_id TEXT,
                    quote TEXT NOT NULL, quote_key TEXT,
                    annotation TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    CHECK ((page IS NULL AND chunk_id IS NULL AND quote = '' AND quote_key IS NULL)
                        OR (page IS NOT NULL AND chunk_id IS NOT NULL AND quote <> '' AND quote_key IS NOT NULL)),
                    UNIQUE (article_id, page, quote_key)
                );
                CREATE INDEX IF NOT EXISTS research_notes_paper_order ON research_notes(article_id, id DESC);
            """)

    @staticmethod
    def _article(db, article_id: str):
        row = db.execute("SELECT title, pages FROM articles WHERE id = ?", (article_id,)).fetchone()
        if row is None:
            raise PaperLabError("Bài báo không còn trong thư viện.")
        return row

    @staticmethod
    def _metadata(db, article_id: str) -> CitationMetadata | None:
        row = db.execute(
            "SELECT title, authors, year, venue, doi, url FROM citation_metadata WHERE article_id = ?",
            (article_id,),
        ).fetchone()
        if row is None:
            return None
        return CitationMetadata(
            row["title"], tuple(json.loads(row["authors"])), row["year"], row["venue"], row["doi"], row["url"]
        )

    def get_metadata(self, article_id: str) -> CitationMetadata:
        with self.store.lock, self.store._catalog() as db:
            if metadata := self._metadata(db, article_id):
                return metadata
            title = self._article(db, article_id)["title"]
            metadata = _pdf_metadata(article_id, title, self.store)
            db.execute("""
                INSERT INTO citation_metadata VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(article_id) DO NOTHING
            """, (
                article_id, metadata.title, json.dumps(metadata.authors, ensure_ascii=False),
                metadata.year, metadata.venue, metadata.doi, metadata.url,
            ))
            return self._metadata(db, article_id) or metadata

    def save_metadata(self, article_id: str, metadata: CitationMetadata) -> CitationMetadata:
        metadata = _validate_metadata(metadata)
        with self.store.lock, self.store._catalog() as db:
            self._article(db, article_id)
            db.execute("""
                INSERT INTO citation_metadata VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(article_id) DO UPDATE SET
                    title = excluded.title, authors = excluded.authors, year = excluded.year,
                    venue = excluded.venue, doi = excluded.doi, url = excluded.url
            """, (
                article_id, metadata.title, json.dumps(metadata.authors, ensure_ascii=False),
                metadata.year, metadata.venue, metadata.doi, metadata.url,
            ))
        return metadata

    def export_bibtex(self, article_ids: tuple[str, ...] | None = None) -> str:
        ids = (tuple(dict.fromkeys(article_ids)) if article_ids is not None
               else tuple(article.id for article in self.store.list_articles()))
        entries = [_bib_entry(article_id, self.get_metadata(article_id)) for article_id in ids]
        return "\n\n".join(entries) + "\n" if entries else ""

    @staticmethod
    def _note(db, note_id: int) -> ResearchNote:
        row = db.execute(_NOTE_SELECT + " WHERE n.id = ?", (note_id,)).fetchone()
        if row is None:
            raise PaperLabError("Ghi chú không còn trong sổ nghiên cứu.")
        return ResearchNote(**dict(row))

    def add_note(
        self, article_id: str, *, annotation: str = "", chunk_id: str | None = None, quote: str = ""
    ) -> ResearchNote:
        annotation, quote = annotation.strip(), quote.strip()
        if (chunk_id is None and (quote or not annotation)) or (chunk_id is not None and not quote):
            raise PaperLabError("Hãy nhập nhận xét hoặc chọn một đoạn trích từ bài báo.")
        with self.store.lock, self.store._catalog() as db:
            article = self._article(db, article_id)
            page = None
            quote_key = None
            if chunk_id is not None:
                chunk = self.store.get_chunk(article_id, chunk_id)
                quote_key = canonical(quote)
                if not chunk or not 1 <= chunk.page <= article["pages"] or quote_key not in canonical(chunk.text):
                    raise PaperLabError("Đoạn trích không khớp với văn bản đã lập chỉ mục của bài báo.")
                page = chunk.page
            now = _timestamp()
            cursor = db.execute("""
                INSERT INTO research_notes (article_id, page, chunk_id, quote, quote_key, annotation, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(article_id, page, quote_key) DO NOTHING
            """, (article_id, page, chunk_id, quote, quote_key, annotation, now, now))
            if cursor.rowcount:
                return self._note(db, cursor.lastrowid)
            existing = db.execute("""
                SELECT id FROM research_notes WHERE article_id = ? AND page = ? AND quote_key = ?
            """, (article_id, page, quote_key)).fetchone()
            return self._note(db, existing["id"])

    def list_notes(self, article_id: str | None = None) -> list[ResearchNote]:
        where, args = (" WHERE n.article_id = ?", (article_id,)) if article_id is not None else ("", ())
        with self.store._catalog() as db:
            rows = db.execute(_NOTE_SELECT + where + " ORDER BY n.id DESC", args).fetchall()
        return [ResearchNote(**dict(row)) for row in rows]

    def update_note(self, note_id: int, annotation: str) -> ResearchNote:
        annotation = annotation.strip()
        with self.store.lock, self.store._catalog() as db:
            note = self._note(db, note_id)
            if note.chunk_id is None and not annotation:
                raise PaperLabError("Ghi chú cá nhân cần có nội dung.")
            if annotation == note.annotation:
                return note
            db.execute("UPDATE research_notes SET annotation = ?, updated_at = ? WHERE id = ?",
                       (annotation, _timestamp(), note_id))
            return self._note(db, note_id)

    def delete_note(self, note_id: int) -> None:
        with self.store.lock, self.store._catalog() as db:
            db.execute("DELETE FROM research_notes WHERE id = ?", (note_id,))

    def export_notes(self, article_id: str | None = None) -> str:
        groups: dict[str, list[ResearchNote]] = {}
        for note in self.list_notes(article_id):
            groups.setdefault(note.article_id, []).append(note)
        lines = ["# Sổ nghiên cứu PaperLab"]
        for notes in groups.values():
            meta = self.get_metadata(notes[0].article_id)
            lines.extend(("", f"## {_markdown_text(meta.title)}"))
            details = [", ".join(meta.authors), str(meta.year) if meta.year else "", meta.venue]
            if context := " · ".join(item for item in details if item):
                lines.extend(("", _markdown_text(context)))
            if meta.doi or meta.url:
                lines.extend(("", _markdown_text(f"DOI {meta.doi}" if meta.doi else meta.url)))
            for note in notes:
                lines.extend(("", f"### Trang PDF {note.page}" if note.page else "### Ghi chú cá nhân"))
                if note.quote:
                    lines.extend(("", *("> " + _markdown_text(line) for line in note.quote.splitlines())))
                if note.annotation:
                    label = ("**Nhận xét cá nhân**", "") if note.quote else ()
                    lines.extend(("", *label, _markdown_text(note.annotation)))
        return "\n".join(lines) + "\n"
