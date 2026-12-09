# Sơ đồ chức năng — PaperLab

Phân nhóm theo giao diện Streamlit thực tế: **Tài liệu · Hỏi đáp · Công cụ · Cài đặt**.

## Sơ đồ tổng quan

```mermaid
flowchart TB
    app(["PaperLab - Tro ly doc bai bao khoa hoc"])

    app --> docs["1. Quan ly tai lieu"]
    app --> qa["2. Hoi dap"]
    app --> tools["3. Cong cu"]
    app --> settings["4. Cai dat"]

    docs --> d1["Them PDF / them 2 bai mau"]
    docs --> d2["Lap chi muc PDF"]
    docs --> d3["Chon / tim / go bai"]
    docs --> d4["Mo trang PDF goc"]
    docs --> d5["Thong tin trich dan / xuat BibTeX"]

    qa --> q1["Hoi 1 bai"]
    qa --> q2["Hoi nhieu bai 2-6"]
    qa --> q3["Che do cuc bo MiniLM + BM25"]
    qa --> q4["Che do API + Agentic RAG"]
    qa --> q5["Chon Zero-shot / Few-shot"]
    qa --> q6["Xem dan chung + so trang"]
    qa --> q7["Luu dan chung vao so"]

    tools --> tRead["Doc bai bao"]
    tools --> tStudy["Nghien cuu / do an"]

    tRead --> r1["Phieu doc 6 tieu chi"]
    tRead --> r2["Dich Anh sang Viet theo muc"]
    tRead --> r3["So sanh 2 bai"]
    tRead --> r4["So nghien cuu"]

    tStudy --> s1["Phong thu prompt Zero/Few-shot"]
    tStudy --> s2["Ma tran bang chung"]
    tStudy --> s3["Xem ket qua danh gia"]

    settings --> c1["Chay cuc bo"]
    settings --> c2["Bat Gemini / OpenAI / Claude"]
    settings --> c3["Bat/tat AI tim them 1 luot"]
```

## Sơ đồ chức năng (tiếng Việt có dấu)

```mermaid
flowchart TB
    app(["PaperLab"])

    app --> docs["1. Quản lý tài liệu"]
    app --> qa["2. Hỏi đáp"]
    app --> tools["3. Công cụ"]
    app --> settings["4. Cài đặt"]

    docs --> d1["Thêm PDF / thêm 2 bài mẫu"]
    docs --> d2["Lập chỉ mục"]
    docs --> d3["Chọn / tìm / gỡ bài"]
    docs --> d4["Mở trang PDF gốc"]
    docs --> d5["Thông tin trích dẫn / BibTeX"]

    qa --> q1["Hỏi một bài"]
    qa --> q2["Hỏi nhiều bài 2 đến 6"]
    qa --> q3["Chạy cục bộ"]
    qa --> q4["Chạy API + Agentic RAG"]
    qa --> q5["Zero-shot / Few-shot"]
    qa --> q6["Xem dẫn chứng và trang PDF"]
    qa --> q7["Lưu dẫn chứng"]

    tools --> tRead["Đọc bài báo"]
    tools --> tStudy["Nghiên cứu và đồ án"]

    tRead --> r1["Phiếu đọc"]
    tRead --> r2["Dịch bài báo"]
    tRead --> r3["So sánh hai bài"]
    tRead --> r4["Sổ nghiên cứu"]

    tStudy --> s1["Phòng thử prompt"]
    tStudy --> s2["Ma trận bằng chứng"]
    tStudy --> s3["Đánh giá"]

    settings --> c1["Chế độ cục bộ"]
    settings --> c2["Gemini / OpenAI / Claude"]
    settings --> c3["Cho phép AI tìm thêm một lượt"]
```

## Mô tả ngắn theo nhóm

### 1. Quản lý tài liệu
Người dùng thêm PDF (hoặc 2 bài mẫu), lập chỉ mục, chọn bài, mở trang PDF, xem/sửa thông tin trích dẫn và xuất BibTeX.

### 2. Hỏi đáp
Hỏi trên một bài hoặc nhiều bài; chạy cục bộ hoặc qua API kèm Agentic RAG; chọn Zero-shot/Few-shot; xem dẫn chứng theo trang; lưu dẫn chứng vào sổ.

### 3. Công cụ
- **Đọc bài báo:** phiếu đọc, dịch, so sánh, sổ nghiên cứu  
- **Nghiên cứu / đồ án:** phòng thử prompt, ma trận bằng chứng, xem kết quả đánh giá  

### 4. Cài đặt
Chọn chế độ cục bộ hoặc bật Gemini / OpenAI / Claude; bật/tắt «Cho phép AI tìm thêm một lượt» (Agentic RAG) ngay trong hộp Cài đặt.
