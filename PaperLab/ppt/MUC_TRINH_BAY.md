# Mục trình bày thuyết trình — PaperLab

**Học phần:** ET6472 – Trí tuệ nhân tạo và ứng dụng  
**Nhóm 2:** Ngô Đức Kiên, Phạm Việt Anh  
**Thời lượng gợi ý:** 12–15 phút + demo 3–5 phút  

File slide đã sinh: [`PaperLab_ET6472_Muc_trinh_bay.pptx`](PaperLab_ET6472_Muc_trinh_bay.pptx)  
Bộ slide demo chức năng: [`PaperLab_Demo_chuc_nang.pptx`](PaperLab_Demo_chuc_nang.pptx) (sinh bằng `build_demo_slides.py`)  
Nội dung chi tiết: [`../reports/TAI_LIEU_THUYET_TRINH.md`](../reports/TAI_LIEU_THUYET_TRINH.md)

---

## Mục lục

1. Đặt vấn đề và mục tiêu  
2. Cơ sở lý thuyết và hướng tiếp cận  
3. Triển khai hệ thống PaperLab  
4. Thiết kế prompt và phép thử đối chứng  
5. Đánh giá truy xuất và kết quả  
6. Demo ứng dụng  
7. Kết luận, giới hạn và hướng phát triển  

---

## 0. Mở đầu (bìa)

- **PaperLab** — Thiết kế và đánh giá prompt cho trợ lý đọc bài báo khoa học  
- Agentic RAG · dẫn chứng có kiểm tra · zero-shot vs few-shot  
- ET6472 · Nhóm 2 · Ngô Đức Kiên · Phạm Việt Anh  

---

## 1. Đặt vấn đề và mục tiêu (~2 phút)

### 1.1. Bài toán
- Đọc bài báo khoa học tốn thời gian; LLM dễ bịa nếu không buộc dẫn chứng  
- RAG một lượt dễ thiếu bằng chứng khi câu hỏi nhiều ý / thông tin rải rác  
- Cần tách hai phép đo: **truy xuất** vs **thiết kế prompt**

### 1.2. Mục tiêu và câu hỏi nghiên cứu
- Trợ lý đọc PDF có trích đoạn + số trang để đối chiếu  
- So sánh zero-shot / few-shot trên cùng mô hình, cùng ngữ cảnh  
- Đo độ bao phủ khi đổi số đoạn hoặc thêm một truy vấn bổ sung  
- **Câu hỏi chính:** few-shot có cải thiện dẫn chứng hợp lệ và cách báo thiếu thông tin khi ngữ cảnh cố định?

---

## 2. Cơ sở lý thuyết và hướng tiếp cận (~1,5 phút)

### 2.1. Nền tảng
- RAG (Lewis et al., 2020)  
- Sentence-BERT / MiniLM  
- ReAct / Agentic RAG (Yao et al., 2023)  
- Zero-shot vs Few-shot (Brown et al., 2020)

### 2.2. Hướng giải pháp PaperLab
- Chỉ mục PDF cục bộ (PyMuPDF → MiniLM → Chroma + BM25)  
- Hỏi đáp có kiểm chứng `source_id` + `quote`  
- Agentic RAG: 4 đoạn → lập truy vấn → +3 đoạn → JSON  
- Phòng thử prompt cố định ngữ cảnh để đối chứng

---

## 3. Triển khai hệ thống PaperLab (~2,5 phút)

### 3.1. Kiến trúc
- PDF → chia đoạn → MiniLM → Chroma  
- Streamlit → điều phối Python → retrieve / LLM → verify  
- SQLite · Gemini / OpenAI / Claude (JSON có cấu trúc)

### 3.2. Hai chế độ hỏi đáp
- **Cục bộ:** MiniLM + BM25 → tối đa 3 trích đoạn  
- **API / Agentic RAG:** tạo `claims` + `missing`, kiểm tra dẫn chứng bằng Python

### 3.3. Chức năng hỗ trợ đọc
- Hỏi một bài / nhiều bài; mở trang PDF gốc  
- Phiếu đọc 6 tiêu chí · so sánh · ma trận 7 tiêu chí · sổ nghiên cứu · BibTeX  
- Phòng thử prompt

---

## 4. Thiết kế prompt và phép thử đối chứng (~2,5 phút)

### 4.1. Prompt dùng chung
- Trả lời tiếng Việt từ đoạn PDF được cung cấp  
- Chống chỉ dẫn lạ trong PDF  
- JSON: `claims[]`, `missing[]` · Python kiểm tra quote

### 4.2. Zero-shot vs Few-shot
- Zero-shot: chỉ hướng dẫn  
- Few-shot: cùng hướng dẫn + 2 ví dụ hư cấu  
- **Cùng 4 đoạn, cùng thứ tự, cùng mô hình** → chỉ khác ví dụ

### 4.3. Agentic planning
- Lập kế hoạch sau lượt đầu → truy vấn bổ sung trong bài đã chọn  
- Tách chất lượng truy vấn và chất lượng câu trả lời

---

## 5. Đánh giá truy xuất và kết quả (~3 phút)

### 5.1. Bộ dữ liệu
- 2 bài: Cohan (2018), Multi-XScience (2020)  
- 20 câu: 16 có đáp án, 4 không có đáp án  
- Ví dụ slide: L01 · C03 · C09

### 5.2. Kết quả truy xuất (16 câu có đáp án)

| Cấu hình | Hit | Bao phủ | Đủ bằng chứng |
| --- | ---: | ---: | ---: |
| 1 lượt, 4 đoạn | 62,5% | 49,0% | 37,5% |
| 1 lượt, 7 đoạn | 75,0% | 64,6% | 56,3% |
| Có truy vấn bổ sung | 68,8% | 60,4% | 50,0% |

→ Truy vấn bổ sung: **+11,5 điểm** bao phủ so với 4 đoạn đầu

### 5.3. Chế độ cục bộ
- Bao phủ ngữ cảnh: **93,8%**  
- Đủ mốc: 14/16 · Từ chối đúng: 4/4  
- Trung vị: 33,6 ms

---

## 6. Demo ứng dụng (~3–5 phút)

1. Thêm hai bài mẫu → lập chỉ mục  
2. Hỏi L01 → mở dẫn chứng theo trang  
3. Hỏi C09 → báo thiếu, không bịa  
4. Phòng thử prompt (C03): cùng ngữ cảnh → Zero-shot / Few-shot  

---

## 7. Kết luận, giới hạn và hướng phát triển (~1,5 phút)

### 7.1. Kết luận
- Hỏi đáp có nguồn, có trang, có kiểm tra  
- Tăng đoạn / truy vấn bổ sung cải thiện bao phủ  
- BM25 giúp chế độ cục bộ mạnh hơn rõ  
- Phép thử prompt tách được ảnh hưởng few-shot khỏi nhiễu retrieve

### 7.2. Giới hạn & hướng mở
- Mới 2 PDF cùng lĩnh vực; bộ 20 câu mang tính phát triển  
- Mốc từ khóa / bảng PDF còn hạn chế  
- Cần người chấm đối chiếu ý nghĩa  
- Mở rộng domain · chấm độc lập · đo truy vấn do LLM sinh

### Phân công (điền trước khi thuyết trình)
- Ngô Đức Kiên: …  
- Phạm Việt Anh: …  

---

## Mapping nhanh: mục → số slide trong file PPTX

| Mục | Slide gợi ý |
| --- | --- |
| Bìa | 1 |
| Mục lục | 2 |
| Mục 1 (divider + 1.1 + 1.2) | 3–5 |
| Mục 2 | 6–8 |
| Mục 3 | 9–12 |
| Mục 4 | 13–16 |
| Mục 5 | 17–20 |
| Mục 6 | 21–22 |
| Mục 7 + phân công + cảm ơn | 23–26 |
