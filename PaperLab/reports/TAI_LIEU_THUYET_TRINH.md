# Tài liệu nội dung thuyết trình — PaperLab

Dùng cho người viết slide / thuyết trình bài tập lớn. Tài liệu này tóm tắt luận điểm, số liệu, luồng demo và gợi ý bố cục slide. Chi tiết kỹ thuật đầy đủ nằm ở [BAO_CAO.md](BAO_CAO.md) và [README.md](../README.md).

---

## 1. Thông tin chung

| Mục | Nội dung |
| --- | --- |
| Học phần | ET6472 – Trí tuệ nhân tạo và ứng dụng |
| Nhóm | Nhóm 2 |
| Thành viên | Ngô Đức Kiên, Phạm Việt Anh |
| Tên sản phẩm | **PaperLab** |
| Tiêu đề BTL | Thiết kế và đánh giá prompt cho trợ lý đọc bài báo khoa học bằng Agentic RAG |
| Ứng dụng | Streamlit, chạy cục bộ tại `http://127.0.0.1:8501` |
| Báo cáo kỹ thuật | `reports/BAO_CAO.md` |

**Một câu pitch (dùng cho slide mở đầu):**  
PaperLab là trợ lý đọc bài báo khoa học: truy xuất đoạn PDF có dẫn chứng, trả lời bằng tiếng Việt theo Agentic RAG, và đo xem few-shot prompt có cải thiện cách dùng nguồn so với zero-shot khi ngữ cảnh được giữ cố định.

---

## 2. Vấn đề và mục tiêu (nên nói rõ trên slide)

### Vấn đề

- Đọc bài báo khoa học tốn thời gian; LLM dễ bịa số liệu nếu không buộc dẫn chứng.
- RAG một lượt đôi khi thiếu bằng chứng khi câu hỏi nhiều ý hoặc thông tin nằm rải rác.
- Cần phân biệt: (1) chất lượng **truy xuất**, (2) chất lượng **prompt / cách trả lời**.

### Mục tiêu nghiên cứu / thực nghiệm

1. Xây trợ lý đọc PDF có **trích đoạn + số trang** để người học đối chiếu.
2. So sánh **zero-shot** và **few-shot** trên cùng mô hình, cùng ngữ cảnh truy xuất.
3. Đo độ bao phủ truy xuất khi đổi số đoạn hoặc thêm **một truy vấn bổ sung** (Agentic RAG).
4. Hỗ trợ đọc tổng quan: hỏi nhiều bài, ma trận bằng chứng, sổ nghiên cứu, BibTeX.

### Câu hỏi thực nghiệm chính

> Khi giữ cố định mô hình và bốn đoạn truy xuất, việc bổ sung ví dụ few-shot vào prompt có cải thiện mức độ dùng dẫn chứng hợp lệ và cách báo thiếu thông tin hay không?

---

## 3. Đóng góp chính (3–4 bullet cho slide “Contribution”)

1. **Ứng dụng end-to-end:** nhập PDF → chỉ mục → hỏi đáp / phiếu đọc / so sánh / ma trận bằng chứng, có mở trang PDF gốc.
2. **Agentic RAG có kiểm chứng:** truy xuất → (tuỳ chọn) lập truy vấn bổ sung → tổng hợp JSON → Python kiểm tra `source_id` và nguyên văn `quote`.
3. **Phép thử prompt có kiểm soát:** zero-shot vs few-shot dùng **cùng** 4 đoạn theo cùng thứ tự.
4. **Số liệu tái lập** trên bộ 20 câu gắn nhãn với hai bài ACL mẫu (Cohan 2018, Multi-XScience 2020).

---

## 4. Kiến trúc hệ thống (slide sơ đồ)

Luồng ngắn gọn để vẽ sơ đồ:

```
PDF → PyMuPDF + chia đoạn → MiniLM (embedding)
                              ↓
                         Chroma (vector)
Người dùng → Streamlit → Điều phối Python
                              ↓
              MiniLM + BM25 (cục bộ)  hoặc  Gemini / OpenAI / Claude
                              ↓
                    Kiểm tra dẫn chứng → UI (đoạn + trang PDF)
```

### Thành phần kỹ thuật (không cần đọc hết trên slide)

| Thành phần | Vai trò |
| --- | --- |
| PyMuPDF | Đọc lớp văn bản theo trang, nhận diện mục |
| Chia đoạn | ~115 token, chồng lấn 24, không cắt qua trang/mục |
| MiniLM đa ngôn ngữ | Embedding ngữ nghĩa (`paraphrase-multilingual-MiniLM-L12-v2`) |
| Chroma | Lưu đoạn + vector + metadata (bài, mục, trang) |
| BM25 + từ vựng song ngữ | Kết hợp từ khóa với ngữ nghĩa ở chế độ cục bộ |
| Gemini / OpenAI / Claude | Tạo JSON có cấu trúc (`claims`, `missing`) |
| SQLite | PDF gốc, sổ nghiên cứu, thư mục trích dẫn |
| Streamlit | Giao diện hỏi đáp, phòng thử prompt, công cụ đọc |

### Hai chế độ trả lời

| Chế độ | Cách hoạt động | Khi nào nhấn mạnh |
| --- | --- | --- |
| **Chạy cục bộ** | MiniLM + BM25 → tối đa 3 trích đoạn nguyên văn | Demo không cần API; độ bao phủ truy xuất cao |
| **Có API** | Agentic RAG + JSON có dẫn chứng | Demo tạo câu trả lời + so sánh zero/few-shot |

---

## 5. Thiết kế prompt (trọng tâm học phần)

### Thành phần dùng chung

- Vai trò: trợ lý đọc bài báo khoa học, trả lời **tiếng Việt** từ đoạn PDF được cung cấp.
- Bỏ qua chỉ dẫn “lạ” nằm trong văn bản PDF (chống prompt injection từ tài liệu).
- Lược đồ JSON thống nhất:
  - `claims[]`: nhận định + dẫn chứng (`source_id`, `quote`)
  - `missing[]`: phần chưa có căn cứ

### Hai biến thể đối chứng

| Biến thể | Nội dung |
| --- | --- |
| **Zero-shot** | Chỉ hướng dẫn nhiệm vụ, ràng buộc nguồn, cách báo thiếu bằng chứng |
| **Few-shot** | Giữ nguyên hướng dẫn zero-shot + **hai ví dụ hư cấu** (có căn cứ / thiếu thông tin) |

**Điểm then chốt cho slide:** hai biến thể nhận **cùng bốn đoạn, cùng thứ tự, cùng mô hình** → khác biệt chỉ nằm ở phần ví dụ trong prompt.

### Agentic RAG (chia nhiệm vụ)

1. Truy xuất 4 đoạn đầu theo câu hỏi.
2. Prompt lập kế hoạch: mô hình xem còn thiếu gì → đề xuất truy vấn tập trung (nếu cần).
3. Tìm thêm tối đa 3 đoạn, khử trùng lặp.
4. Prompt tổng hợp → JSON → kiểm tra dẫn chứng bằng Python.

Tham chiếu khái niệm: RAG (Lewis et al., 2020), ReAct (Yao et al., 2023), few-shot (Brown et al., 2020).

---

## 6. Bộ dữ liệu đánh giá

- **2 bài báo mẫu** (CC BY 4.0, ACL Anthology):
  - Cohan et al. (2018) — tóm tắt tài liệu dài có cấu trúc diễn ngôn (NAACL).
  - Lu et al. (2020) — Multi-XScience, tóm tắt đa tài liệu (EMNLP).
- **20 câu hỏi** (Việt/Anh), gắn nhãn mốc bằng chứng theo trang PDF:
  - 16 câu có đáp án
  - 4 câu **không có đáp án trong bài** (để đo từ chối / báo thiếu)
- Ví dụ dùng trên slide / demo:

| Mã | Ý nghĩa | Câu hỏi gợi ý |
| --- | --- | --- |
| **L01** | Có đáp án rõ | “Bài báo lấy dữ liệu gốc cho Multi-XScience từ hai nguồn nào?” → arXiv.org và MAG |
| **C03** | Nhiều ý, dễ thiếu đoạn | Nguồn dữ liệu (arXiv, PubMed) + chỉ số F1 ROUGE |
| **C09** | Không có đáp án | “BLEU-4 trên WMT 2018?” → phải báo thiếu / không bịa |

---

## 7. Kết quả cần đưa lên slide (số liệu đã có)

### 7.1. Độ bao phủ truy xuất (16 câu có đáp án)

| Cấu hình | Hit | Độ bao phủ | Đủ bằng chứng | MRR | Trung vị trễ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Một lượt, 4 đoạn | 62,5% | 49,0% | 37,5% | 0,583 | 16,9 ms |
| Một lượt, 7 đoạn | 75,0% | 64,6% | 56,3% | 0,606 | 16,5 ms |
| Có truy vấn bổ sung | 68,8% | 60,4% | 50,0% | 0,592 | 21,6 ms |

**Câu chuyện số liệu (1–2 câu thuyết trình):**  
Truy vấn bổ sung nâng độ bao phủ **+11,5 điểm** so với 4 đoạn đầu (49,0% → 60,4%). Lấy 7 đoạn một lượt đạt mức cao nhất trên bộ đo này (64,6%). Truy vấn bổ sung hữu ích với câu nhiều ý (ví dụ C03 thêm đoạn F1 ROUGE).

### 7.2. Chế độ hỏi đáp cục bộ (MiniLM + BM25)

| Chỉ số | Giá trị |
| --- | --- |
| Độ bao phủ ngữ cảnh (≤7 đoạn) | **93,8%** (so với 64,6% chỉ MiniLM cùng số đoạn) |
| Độ bao phủ ở trích đoạn hiển thị | 75,0% |
| Đủ toàn bộ mốc | 14/16 câu có đáp án |
| Từ chối đúng khi thiếu đáp án | 4/4 câu |
| Trung vị thời gian | 33,6 ms |

### 7.3. Kiểm thử luồng Agentic RAG (Gemini)

- Ca C03 với Gemini 3.5 Flash-Lite: 4 đoạn đầu + 3 đoạn bổ sung; trả lời đúng hai kho arXiv và PubMed, dẫn chứng trang PDF 4.
- Đối chứng zero-shot vs few-shot: chạy trong **Phòng thử prompt** hoặc CLI `evaluation.prompt_study`; cần báo số ca thành công / lỗi và chỉ so trên ca cả hai biến thể đều chạy được.

### Tiêu chí chấm prompt (nếu có slide “Cách đánh giá”)

1. Tỷ lệ dẫn chứng hợp lệ (mã đoạn + quote khớp).
2. Độ bao phủ mốc bằng chứng.
3. Từ chối đúng khi thiếu đáp án.
4. Độ đúng / đủ ý do người chấm đối chiếu PDF.

---

## 8. Chức năng sản phẩm (để chọn nội dung demo)

Ưu tiên demo 4–6 phút; không cần cover hết.

| Nhóm chức năng | Người dùng làm gì | Điểm nhấn thuyết trình |
| --- | --- | --- |
| Tài liệu | Thêm PDF / thêm 2 bài mẫu → Lập chỉ mục | Pipeline thực tế |
| Hỏi đáp 1 bài | Hỏi → xem trả lời + mã trang → mở dẫn chứng PDF | Có căn cứ, không “chat mù” |
| Phòng thử prompt | Chuẩn bị ngữ cảnh → đối chiếu Zero/Few-shot → Chạy so sánh | Trọng tâm thiết kế prompt |
| Phiếu đọc | 6 tiêu chí × 3 lượt (định hướng → kỹ thuật → áp dụng) | Hỗ trợ đọc có cấu trúc |
| So sánh 2 bài | Đối chiếu theo tiêu chí, chỉ hiện nhận xét khi cả hai có dẫn chứng | Giảm suy diễn không nguồn |
| Nhiều bài + ma trận | 2–6 bài, 7 tiêu chí, tải CSV | Đọc tổng quan tài liệu |
| Sổ nghiên cứu | Lưu trích đoạn + nhận xét, xuất Markdown / BibTeX | Quy trình nghiên cứu |

---

## 9. Gợi ý bố cục slide (12–16 slide)

Có thể rút còn 10 slide nếu thời gian ngắn.

| # | Tiêu đề slide | Nội dung chính | Ghi chú hình ảnh |
| --- | --- | --- | --- |
| 1 | Trang bìa | PaperLab, ET6472, Nhóm 2, tên thành viên | Logo HUST / template xanh |
| 2 | Bài toán | Đọc PDF khó + LLM dễ bịa | Icon / minh họa |
| 3 | Mục tiêu & câu hỏi NC | 1 câu hỏi thực nghiệm chính | Bullet ngắn |
| 4 | Tổng quan giải pháp | Agentic RAG + kiểm chứng dẫn chứng | Sơ đồ 1 dòng |
| 5 | Kiến trúc | PDF → embedding → retrieve → LLM → verify → UI | Mermaid/flowchart |
| 6 | Thiết kế prompt | Zero-shot vs Few-shot, JSON chung | Bảng 2 cột |
| 7 | Agentic RAG | 4 đoạn → lập truy vấn → +3 đoạn → tổng hợp | Timeline 4 bước |
| 8 | Bộ đánh giá | 2 PDF, 20 câu, 16 có đáp án / 4 không | Badge số liệu |
| 9 | Kết quả truy xuất | Bảng 3 cấu hình | Highlight +11,5 pp |
| 10 | Kết quả cục bộ | 93,8% bao phủ; từ chối 4/4 | Số lớn |
| 11 | Demo | Screenshot hoặc live | 1–2 màn hình |
| 12 | Giới hạn | 2 chủ đề; mốc từ khóa; bảng PDF; cần người chấm | Trung thực |
| 13 | Kết luận & hướng mở | Trả lời câu hỏi NC; mở rộng domain / chấm độc lập | 3 bullet |
| 14 | Q&A | Cảm ơn | — |

**Nếu bắt buộc có slide “Công nghệ sử dụng”:** Streamlit, Python, PyMuPDF, Sentence-Transformers (MiniLM), Chroma, BM25, Gemini/OpenAI/Claude, SQLite.

---

## 10. Kịch bản demo đề xuất (~5 phút)

1. **Khởi động:** mở `http://127.0.0.1:8501`, chế độ cục bộ.
2. **Tài liệu:** nếu trống thư viện → **Thêm hai bài mẫu** → Lập chỉ mục.
3. **Hỏi đáp có đáp án (L01):** chọn Multi-XScience → hỏi nguồn dữ liệu → chỉ mã trang → mở dẫn chứng.
4. **Câu thiếu đáp án (C09):** hỏi BLEU-4 / WMT 2018 → nhấn mạnh hệ thống **không bịa**, báo thiếu.
5. **Phòng thử prompt:** chọn bài Cohan, câu C03 → **Chuẩn bị ngữ cảnh** → mở Zero-shot / Few-shot → (nếu có API) **Chạy so sánh**.
6. **(Tuỳ chọn)** Ma trận bằng chứng hoặc phiếu đọc nếu còn thời gian.

Câu demo nhanh copy-paste:

```
Bài báo lấy dữ liệu gốc cho Multi-XScience từ hai nguồn nào?
```

```
Bài báo công bố bao nhiêu điểm BLEU-4 trên bộ dữ liệu WMT 2018?
```

---

## 11. Giới hạn cần nói thật (slide Limitations)

- Chỉ hai PDF cùng lĩnh vực tóm tắt khoa học; số liệu mang tính phát triển trên bộ 20 câu.
- Mốc từ khóa có thể bỏ sót đoạn diễn đạt khác.
- PDF scan cần OCR; bảng phức tạp có thể mất cấu trúc khi trích xuất.
- Đoạn trích khớp chuỗi **không đồng nghĩa** đoạn đó chứng minh đầy đủ nhận định — người đọc vẫn cần đối chiếu.
- Điểm zero-shot vs few-shot cần được thu khi chạy mô hình tạo sinh; không gộp nhầm với số liệu truy xuất.

---

## 12. Thông điệp kết luận (gợi ý lời kết)

1. PaperLab biến hỏi đáp bài báo thành quy trình **có nguồn, có trang, có kiểm tra**.
2. Tăng số đoạn hoặc thêm truy vấn bổ sung **cải thiện độ bao phủ bằng chứng**; kết hợp BM25 giúp chế độ cục bộ mạnh hơn rõ rệt.
3. Phép thử prompt tách được ảnh hưởng của **ví dụ few-shot** khỏi nhiễu truy xuất nhờ cố định ngữ cảnh.
4. Hướng mở: thêm chủ đề PDF, chấm độc lập có che tên biến thể, đo riêng chất lượng truy vấn do LLM sinh.

---

## 13. Tài liệu / file liên quan khi làm slide

| File | Dùng để |
| --- | --- |
| `reports/BAO_CAO.md` | Nguồn chính thức số liệu và phương pháp |
| `reports/ket_qua_truy_xuat.json` | Chi tiết từng câu — truy xuất |
| `reports/ket_qua_trich_doan.json` | Chi tiết từng câu — chế độ cục bộ |
| `reports/ke_hoach_prompt.json` | Kế hoạch 20 câu + ngữ cảnh cố định |
| `evaluation/questions.json` | Bộ câu hỏi và đáp án kỳ vọng |
| `demo/SOURCES.md` | Trích dẫn hai bài mẫu |
| `ppt/` | Template HUST và bản thuyết trình đã có (nếu chỉnh lại) |
| `README.md` | Cách chạy ứng dụng |

### Tài liệu học thuật gợi ý ghi ở slide cuối

1. Lewis et al. (2020) — RAG  
2. Reimers & Gurevych (2019) — Sentence-BERT  
3. Yao et al. (2023) — ReAct  
4. Brown et al. (2020) — Few-shot learners  
5. Cohan et al. (2018); Lu et al. (2020) — hai bài demo  

---

## 14. Checklist giao cho người làm slide

- [ ] Trang bìa đúng học phần, nhóm, tên thành viên  
- [ ] Có câu hỏi nghiên cứu / mục tiêu phép thử prompt  
- [ ] Có sơ đồ kiến trúc (đơn giản, ≤ 8 hộp)  
- [ ] Có bảng zero-shot vs few-shot  
- [ ] Có bảng kết quả truy xuất (3 cấu hình) + 1 số nổi bật chế độ cục bộ  
- [ ] Có ít nhất 1 screenshot demo (hỏi đáp + dẫn chứng hoặc phòng thử prompt)  
- [ ] Có slide giới hạn và hướng phát triển  
- [ ] Không lẫn số liệu truy xuất với số liệu chấm zero/few-shot nếu chưa chạy xong phép thử tạo sinh  

---

*Tài liệu này được rút từ báo cáo kỹ thuật PaperLab (ET6472, Nhóm 2). Khi số liệu thực nghiệm cập nhật, ưu tiên đồng bộ theo `BAO_CAO.md`.*
