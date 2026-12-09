# PaperLab

Thiết kế và đánh giá prompt cho tác vụ hỏi đáp bài báo khoa học bằng Agentic RAG. Bài tập lớn môn **ET6472 – Trí tuệ nhân tạo và ứng dụng**, Nhóm 2 gồm Ngô Đức Kiên và Phạm Việt Anh.

## Chạy ứng dụng

Mở Terminal trong thư mục `Project/PaperLab`. Nếu bản trước đang chạy, dừng bằng Ctrl+C rồi chạy lệnh sau.

```bash
.venv/bin/python -m streamlit run app.py
```

Nếu chuyển dự án sang máy khác, dùng Python 3.12 và chạy các lệnh sau từ thư mục `PaperLab`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Mở [PaperLab trên localhost](http://127.0.0.1:8501). Trên Windows PowerShell, kích hoạt môi trường bằng `.venv\Scripts\Activate.ps1`. Lần đầu dùng cần mạng để lấy trọng số MiniLM, khoảng 450 MB. Có thể dùng bản sao đã tải của cùng mô hình bằng cách đặt `PAPERLAB_EMBEDDING_PATH` trong `.env`.

## Thiết kế prompt và cách trình bày bài tập lớn

1. Mở **Công cụ đọc → Phòng thử prompt** và chọn một bài. Nhập câu hỏi rồi bấm **Chuẩn bị ngữ cảnh**. Ứng dụng giữ một tập tối đa bốn đoạn truy xuất cho cả hai biến thể.
2. Mở **Chỉ dẫn và lược đồ phản hồi** để đối chiếu Zero-shot và Few-shot. Hai prompt dùng chung chỉ dẫn về vai trò, dữ kiện, dẫn chứng và phần thiếu thông tin. Few-shot bổ sung hai ví dụ minh họa hư cấu. Cả hai trả về cùng một lược đồ JSON.
3. Trong **Cài đặt**, bật Gemini, OpenAI hoặc Claude, rồi dùng **Chạy so sánh**. Một lần bấm dùng tối đa hai lượt tạo câu trả lời trên cùng mô hình. Đối chiếu từng câu trả lời theo độ đúng và đủ ý, dẫn chứng khớp nguồn và cách báo thiếu dữ kiện. [Thiết kế phép thử](reports/BAO_CAO.md#3-thiết-kế-prompt-và-phép-thử-đối-chứng).

Hỏi đáp một bài có thể dùng Zero-shot hoặc Few-shot trực tiếp. Bước lập truy vấn bổ sung của Agentic RAG được chọn riêng. Phòng thử giữ cố định ngữ cảnh để đo tác động của các ví dụ.

Lệnh sau chuẩn bị kế hoạch trên bộ 20 câu mẫu và ghi vào [ke_hoach_prompt.json](reports/ke_hoach_prompt.json).

```bash
.venv/bin/python -m evaluation.prompt_study
```

Để chạy trực tiếp với Gemini, chọn rõ các mã câu hỏi. Ví dụ dưới đây chạy một câu nhiều ý và một câu thiếu đáp án, tổng cộng bốn lượt tạo sinh theo kế hoạch.

```bash
.venv/bin/python -m evaluation.prompt_study --live --case C03 --case C09
```

## Làm việc với bài báo

1. Trong vùng **Tài liệu**, bấm **Thêm PDF**. Tải bài báo của bạn rồi bấm **Lập chỉ mục**, hoặc chọn **Thêm 10 bài SemCom** (truyền thông ngữ nghĩa + y sinh / thiết bị đeo).
2. Chọn một bài (ví dụ DeepSC hoặc HyWBAN) ở vùng **Tài liệu** và hỏi về khái niệm / ứng dụng trong vùng **Hỏi đáp**. Câu hỏi gợi ý được điền vào ô soạn thảo để bạn sửa trước khi gửi. Lịch sử của mỗi bài được giữ riêng trong phiên.
3. Bấm mã trang dưới đoạn trả lời để mở vùng **Dẫn chứng**. Tại đây, bạn có thể đọc thêm ngữ cảnh hoặc mở đúng trang PDF gốc. Số trang đếm từ trang đầu của tệp.
4. Trong **Hỏi đáp**, chọn lượt đọc (định hướng → kỹ thuật → áp dụng) rồi dùng câu gợi ý. Trong **Công cụ**, mở **Phiếu đọc** để lập phiếu 6 tiêu chí theo 3 lượt; **Dịch bài báo** dịch Anh → Việt theo mục (cần API); **So sánh** đối chiếu cùng khung. **Đánh giá** hiển thị số liệu thực nghiệm.

Trên điện thoại, dùng thanh chuyển vùng phía trên. Khi mở dẫn chứng, PaperLab tự chuyển sang vùng đọc nguồn. Bấm **Về hỏi đáp** để tiếp tục cuộc trò chuyện. Bản cục bộ kết hợp MiniLM và BM25 để chọn tối đa ba đoạn có nguồn. Tóm tắt và so sánh ở chế độ này dùng trích đoạn nguyên văn.

## Chuẩn bị tổng quan tài liệu

1. Chọn chế độ **Nhiều bài** trong **Hỏi đáp** và chọn từ 2 đến 6 bài liên quan đến câu hỏi nghiên cứu. Mỗi bài được truy xuất riêng. Khi dùng Gemini, mô hình có thể tìm bổ sung một lượt trong các bài đã chọn. Bản cục bộ hiển thị trích đoạn và tên bài để bạn tự đối chiếu.
2. Bấm mã trang dưới câu trả lời, chọn **Lưu dẫn chứng** và thêm nhận xét về cách sử dụng đoạn trích. Trích đoạn, số trang PDF và nhận xét được lưu riêng. Trong **Sổ nghiên cứu**, bạn có thể lọc theo bài, sửa nhận xét và tải Markdown.
3. Mở **Ma trận bằng chứng** để đối chiếu từ 2 đến 6 bài theo bảy tiêu chí, gồm bài toán, phương pháp, dữ liệu và quy trình, chỉ số và đối chứng, kết quả, hạn chế và tài nguyên tái lập. Mỗi ô có trích đoạn và trang PDF khi tìm được căn cứ. Tải CSV để tiếp tục rà soát và ghi nhận khác biệt về giao thức.
4. Mở **Thông tin trích dẫn** của tài liệu để kiểm tra tiêu đề, tác giả, năm, nơi xuất bản và DOI. Tải BibTeX của một bài hoặc cả thư viện để nhập vào trình quản lý tài liệu tham khảo. [Cách nhập BibTeX vào Zotero](https://www.zotero.org/support/moving_to_zotero).

Sổ nghiên cứu và thông tin thư mục được lưu trong `data/library.sqlite3`. Gỡ bài khỏi thư viện sẽ xóa ghi chú và thông tin trích dẫn gắn với bài đó sau khi xác nhận. Ma trận được tạo trên máy từ trích đoạn PDF. Nó hỗ trợ rà soát tài liệu và đối chiếu giao thức trước khi tổng hợp kết quả.

### Cài đặt API

Mỗi phiên bắt đầu ở chế độ **Chạy cục bộ**. Mở **Cài đặt**, chọn nhà cung cấp, chọn mô hình, nhập khóa rồi bấm **Kiểm tra và bật**. Thao tác này chỉ đọc thông tin mô hình từ nhà cung cấp. Quyền tạo câu trả lời, hạn mức và thanh toán được nhà cung cấp kiểm tra khi có yêu cầu tạo câu trả lời.

| Lựa chọn | Mô hình mặc định | Biến khóa trong `.env` |
| --- | --- | --- |
| Gemini Free Tier | `gemini-3.5-flash-lite` | `GEMINI_FREE_API_KEY` |
| Gemini API | `gemini-3.5-flash-lite` | `GEMINI_API_KEY` |
| OpenAI (ChatGPT) | `gpt-5.4-mini` | `OPENAI_API_KEY` |
| Claude (Anthropic) | `claude-haiku-5-5` | `ANTHROPIC_API_KEY` |

**Gemini Free Tier.** Trong Google AI Studio, mở **Projects**, chọn dự án hiển thị **Free Tier** và chưa liên kết Cloud Billing, rồi tạo khóa cho dự án đó trong **API Keys**. Nếu Google yêu cầu xác minh dự án, dùng **Verify project**. Trong PaperLab chọn **Gemini Free Tier**, nhập khóa và xác nhận hạng của dự án. PaperLab dùng mô hình được Google liệt kê có đầu vào và đầu ra miễn phí trong hạn mức Free Tier. Hạng thanh toán nằm ở dự án Google và cần được xác minh trong AI Studio. Google có thể dùng dữ liệu gửi qua Free Tier để cải thiện dịch vụ. [Dự án Google](https://aistudio.google.com/projects), [tạo khóa](https://aistudio.google.com/apikey), [xác minh dự án](https://aistudio.google.com/docs/verification), [bảng giá Gemini](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite).

Khóa nhập qua giao diện giữ riêng cho mỗi nhà cung cấp trong phiên. Dùng **Quên khóa trong phiên** để xóa cấu hình phiên của nhà cung cấp đã chọn. Có thể điền `.env` theo mẫu `.env.example`, khởi động lại, rồi để trống ô khóa khi bật nhà cung cấp. Giữ `.env` ngoài bản nộp hoặc bản chia sẻ dự án. Với **Mô hình khác**, dùng mã mô hình hỗ trợ đầu ra có cấu trúc JSON của nhà cung cấp.

Khi bật **Cho phép AI tìm thêm một lượt**, mô hình xem kết quả đầu và quyết định có cần truy vấn bổ sung hay không. Hỏi đáp, tóm tắt và so sánh bài báo dùng bộ truy xuất cục bộ nếu dịch vụ gặp lỗi. Phòng thử prompt giữ thông báo lỗi của lượt thử và dừng sớm nếu gặp lỗi quyền, mô hình, thanh toán hoặc hạn mức. PaperLab chỉ gửi yêu cầu tới nhà cung cấp mà bạn đã chọn.

PDF gốc và kho chỉ mục nằm trong `data/`. Khi bạn dùng dịch vụ AI, PaperLab gửi câu hỏi và các đoạn được chọn. Ứng dụng dành cho một thư viện cục bộ, chạy mặc định trên localhost. PDF scan cần có lớp văn bản từ OCR trước khi nhập. Mỗi PDF tối đa 35 MB và 250 trang.

## Kiểm thử và tái lập đánh giá

```bash
python -m unittest discover -s tests -v
python -m evaluation.run --mode retrieval
python -m evaluation.run --mode local
```

Khi có khóa Gemini, dùng các lệnh sau để kiểm tra một ca và chạy toàn bộ bộ câu hỏi.

```bash
python -m evaluation.run --mode gemini --case C03 --output reports/gemini_C03.json
python -m evaluation.run --mode gemini
```

Hai lệnh Gemini cần khóa trong biến môi trường hoặc tệp `.env`. Lượt chạy đầy đủ so sánh từng câu giữa RAG một lượt và Agentic RAG. Mã đánh giá ghi báo cáo JSON có nhãn, kết quả từng câu, nguồn trích dẫn, thời gian và lỗi gọi API. Nó tạo kho chỉ mục tạm để kết quả độc lập với thư viện của người dùng.

| Vị trí | Nội dung |
| --- | --- |
| [app.py](app.py) | Điểm vào Streamlit |
| [paperlab/ui/](paperlab/ui/) | Panels và dialogs giao diện |
| [paperlab/](paperlab/) | Tách PDF, MiniLM, Chroma, Gemini và điều phối |
| [demo/](demo/) | Hai PDF mẫu cùng thông tin ghi công |
| [evaluation/questions.json](evaluation/questions.json) | 20 câu hỏi có nhãn và các mốc dẫn chứng |
| [reports/BAO_CAO.md](reports/BAO_CAO.md) | Kiến trúc, cách đo, kết quả và giới hạn |
| [reports/ket_qua_truy_xuat.json](reports/ket_qua_truy_xuat.json) | Kết quả truy xuất từng câu |
| [reports/ket_qua_trich_doan.json](reports/ket_qua_trich_doan.json) | Kết quả chế độ cục bộ từng câu |
