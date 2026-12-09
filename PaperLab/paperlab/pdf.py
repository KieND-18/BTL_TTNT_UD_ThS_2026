import re
from bisect import bisect_left
from pathlib import Path
from typing import Protocol

import pymupdf

from .config import MAX_PDF_PAGES, MAX_PDF_SIZE
from .domain import Chunk, PaperLabError, canonical

# Model MiniLM receives 128 tokens including special tokens.
CHUNK_TOKENS = 115
OVERLAP = 24

HEADINGS = {
    "abstract": r"abstract|tóm tắt",
    "introduction": r"introduction|background|giới thiệu|đặt vấn đề",
    "related": r"related (?:work|works)|prior work|nghiên cứu liên quan",
    "method": r"methods?|methodology|(?:our |the )?(?:model|approach|architecture|framework)|phương pháp",
    "data": r"data|datasets?|data(?:set)? (?:source|creation|collection|construction|statistics(?: and analysis)?)|multi-xscience dataset|corpus|dữ liệu",
    "evaluation": r"experiments?(?: (?:and|&) results)?|experimental (?:setup|settings|evaluation)|implementation details|(?:automatic |human )?evaluation|baselines?|đánh giá|thực nghiệm",
    "results": r"(?:experimental )?results?(?: and discussion| analysis)?|analysis|discussion|kết quả|thảo luận",
    "limitations": r"limitations?(?: and future work)?|future work|hạn chế",
    "conclusion": r"conclusions?(?: and future work)?|kết luận",
    "references": r"references|bibliography|tài liệu tham khảo",
    "appendix": r"appendi(?:x|ces)(?: [a-z0-9])?|phụ lục",
}
NUMBERED = re.compile(r"^(?:\d+(?:\.\d+)*[.)]?|[IVX]+\.)\s+", re.I)
SECTION_NUMBER = re.compile(r"(?:\d{1,2}(?:\.\d+)*[.)]?|[IVX]+\.)")
TEXT_BLOCK_FLAGS = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_LIGATURES
COMPOUND_PREFIXES = set((
    "cross discourse fine first graph high in lead long low mid multi non one open re section self "
    "semi sequence short single state sub test time top two unsupervised well word zero"
).split())


class TextTokenizer(Protocol):
    def __call__(self, text: str, **kwargs): ...


def _heading(line: str) -> str | None:
    cleaned = NUMBERED.sub("", canonical(line)).strip(" .:")
    for key, pattern in HEADINGS.items():
        if re.fullmatch(pattern, cleaned):
            return key
    # IEEE/arXiv often glues the banner to the body: "Abstract—This paper..."
    prefix = re.split(r"[—–−:]", cleaned, maxsplit=1)[0].strip(" .-")
    if prefix != cleaned:
        for key, pattern in HEADINGS.items():
            if re.fullmatch(pattern, prefix):
                return key
    return None


def _join_lines(lines: list[str]) -> str:
    merged = ""
    for line in lines:
        if merged.endswith("-") and line[0].isalpha():
            last = merged.split()[-1][:-1]
            if line[0].islower() and last.islower() and last.isalpha() and last not in COMPOUND_PREFIXES:
                merged = merged[:-1]
            merged += line
        else:
            merged = f"{merged} {line}" if merged else line
    return merged


def _page_groups(page: pymupdf.Page, current: str) -> tuple[list[tuple[str, str]], str]:
    groups: list[tuple[str, list[str]]] = [(current, [])]
    # The native content stream usually keeps each column coherent in research PDFs.
    for _, y0, _, y1, text, _, block_type in page.get_text("blocks", flags=TEXT_BLOCK_FLAGS):
        if block_type != 0:
            continue
        if text.strip().isdigit() and (y0 < 45 or y1 > page.rect.height - 45):
            continue
        lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
        if not lines:
            continue
        numbered = len(lines) > 1 and bool(SECTION_NUMBER.fullmatch(lines[0]))
        heading = " ".join(lines[:2]) if numbered else lines[0]
        new_section = _heading(heading)
        # Accept when the first line alone is a heading (common in IEEE: "I. INTRODUCTION" + body).
        first_line_heading = (not numbered) and _heading(lines[0]) is not None
        if new_section and (
            numbered
            or first_line_heading
            or new_section in {"abstract", "references", "appendix"}
            or len(lines) == 1
        ):
            current = new_section
            groups.append((current, [heading]))
            lines = lines[2 if numbered else 1:]
        if lines:
            groups[-1][1].append(_join_lines(lines))
    return [(section, "\n\n".join(parts)) for section, parts in groups if parts], current


def _split(text: str, tokenizer: TextTokenizer) -> list[str]:
    offsets = tokenizer(text, add_special_tokens=False, truncation=False, verbose=False,
                        return_offsets_mapping=True)["offset_mapping"]
    if not offsets:
        return []
    starts = [start for start, _ in offsets]
    boundaries = [match.end() for match in re.finditer(r"(?<=[.!?])\s+|\n\n", text)]
    windows = []
    start = 0
    while start < len(offsets):
        end = min(start + CHUNK_TOKENS, len(offsets))
        if end < len(offsets):
            boundary = bisect_left(boundaries, starts[end]) - 1
            if boundary >= 0 and boundaries[boundary] > starts[start + CHUNK_TOKENS * 2 // 3]:
                end = bisect_left(starts, boundaries[boundary])
        left = 0 if start == 0 else starts[start]
        right = len(text) if end == len(offsets) else starts[end]
        if start:
            # Avoid starting in the middle of a word split into multiple tokens.
            original = left
            while left > 0 and original - left < 24 and not text[left - 1].isspace():
                left -= 1
        excerpt = text[left:right].strip()
        if len(excerpt) >= 16 and any(char.isalpha() for char in excerpt):
            windows.append(excerpt)
        if end == len(offsets):
            break
        start = end - OVERLAP
    return windows


def read_pdf(
    payload: bytes, filename: str, article_id: str, tokenizer: TextTokenizer, title: str | None = None
) -> tuple[str, int, int, list[Chunk]]:
    if len(payload) > MAX_PDF_SIZE:
        raise PaperLabError("Tệp PDF vượt quá 35 MB.")
    try:
        pdf = pymupdf.open(stream=payload, filetype="pdf")
    except (RuntimeError, ValueError) as error:
        raise PaperLabError("Không mở được tệp PDF. Kiểm tra định dạng hoặc thử tải lại tệp.") from error

    with pdf:
        if not pdf.is_pdf:
            raise PaperLabError("Tệp tải lên cần có định dạng PDF.")
        if pdf.needs_pass:
            raise PaperLabError("Tệp PDF có mật khẩu. Hãy mở khóa tệp trước khi tải lên.")
        if pdf.page_count > MAX_PDF_PAGES:
            raise PaperLabError(f"PDF vượt quá giới hạn {MAX_PDF_PAGES} trang.")
        metadata_title = (pdf.metadata or {}).get("title", "") or ""
        if re.search(r"\.(?:dvi|docx?|tex|pdf|indd)\b", metadata_title, re.I):
            metadata_title = ""
        title = " ".join(((title or "").strip() or metadata_title.strip() or Path(filename).stem).split())[:300]
        chunks: list[Chunk] = []
        section = "other"
        text_pages = 0
        for page in pdf:
            page_number = page.number + 1
            groups, section = _page_groups(page, section)
            before = len(chunks)
            for group_section, text in groups:
                for excerpt in _split(text, tokenizer):
                    ordinal = len(chunks)
                    chunks.append(Chunk(
                        id=f"{article_id}-p{page_number}-c{ordinal}",
                        article_id=article_id, title=title, page=page_number, ordinal=ordinal,
                        section=group_section, text=excerpt,
                    ))
            text_pages += len(chunks) > before
        if not chunks:
            raise PaperLabError("PDF không có lớp văn bản đọc được. Hãy chạy OCR cho bản scan rồi tải lại.")
        return title, pdf.page_count, text_pages, chunks
