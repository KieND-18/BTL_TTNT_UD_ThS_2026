# Sơ đồ khối toàn hệ thống — PaperLab

Bản gọn. Mũi tên theo **chiều dữ liệu**.

## Sơ đồ khối

```mermaid
flowchart LR
    user([Người dùng]) -->|thao tác| ui[Streamlit UI]
    ui -->|câu hỏi / lệnh| core[ResearchAssistant]
    core -->|truy vấn| retrieve[MiniLM + BM25 + Chroma]
    retrieve -->|các đoạn PDF| core
    core -->|câu hỏi + đoạn| llm[Gemini / OpenAI / Claude]
    llm -->|JSON trả lời| core
    core -->|claims + quotes| check[Kiểm chứng dẫn chứng]
    check -->|kết quả đã kiểm| ui
    ui -->|hiển thị| user

    pdf[PDF] -->|file| ingest[PyMuPDF + chia đoạn]
    ingest -->|đoạn + vector| retrieve
    ingest -->|PDF gốc + metadata| db[(SQLite)]

    db -->|danh sách bài · trang PDF · sổ nghiên cứu · BibTeX| ui
    db -->|thông tin bài / PDF khi cần| core
    core -->|ghi chú · trích dẫn| db
```

## Chiều dữ liệu với SQLite

| Chiều | Nội dung |
| --- | --- |
| PyMuPDF → SQLite | Ghi PDF gốc và metadata bài khi lập chỉ mục |
| SQLite → UI | Đọc danh sách bài, mở trang PDF, sổ nghiên cứu, BibTeX |
| SQLite → ResearchAssistant | Đọc thông tin bài / PDF khi xử lý |
| ResearchAssistant → SQLite | Ghi chú dẫn chứng, thông tin trích dẫn |
