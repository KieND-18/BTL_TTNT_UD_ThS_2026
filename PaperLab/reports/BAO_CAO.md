# Thiết kế và đánh giá prompt cho trợ lý đọc bài báo khoa học

**Học phần** ET6472 – Trí tuệ nhân tạo và ứng dụng  
**Nhóm 2** Ngô Đức Kiên và Phạm Việt Anh

## 1 Mục tiêu

PaperLab dùng Agentic RAG để khảo sát kỹ thuật thiết kế prompt trong hỏi đáp bài báo khoa học. Câu hỏi thực nghiệm là liệu việc bổ sung ví dụ vào prompt có cải thiện mức độ dùng dẫn chứng và cách xử lý khi thiếu thông tin, với mô hình và ngữ cảnh truy xuất được giữ cố định. Ứng dụng hiển thị đoạn trích và trang PDF gốc để người học kiểm tra mỗi câu trả lời.

Thiết kế gồm hai phép đo. Phép đo prompt so sánh zero-shot và few-shot trên cùng nguồn. Phép đo hệ thống truy xuất khảo sát độ bao phủ khi thay số đoạn hoặc dùng thêm một truy vấn tập trung. [Nghiên cứu về zero-shot và few-shot](https://arxiv.org/abs/2005.14165).

## 2 Kiến trúc và triển khai

```mermaid
flowchart LR
    A[PDF] --> B[PyMuPDF và chia đoạn]
    B --> C[MiniLM đa ngôn ngữ]
    B --> D[SQLite lưu PDF gốc]
    C --> E[Chroma lưu đoạn, vector và metadata]
    U[Người dùng] --> UI[Streamlit]
    UI --> R[Điều phối Python]
    R --> E
    R --> L[BM25 và chọn trích đoạn cục bộ]
    L --> K
    R --> G[Gemini, OpenAI hoặc Claude]
    G --> R
    R --> K[Kiểm tra dẫn chứng]
    K --> UI
    UI --> D
```

PyMuPDF đọc lớp văn bản theo trang. Chương trình ưu tiên thứ tự khối trong PDF, nhận diện một số tiêu đề mục và nối dòng để giảm đứt gãy. Đoạn có độ dài mục tiêu 115 token và chồng lấn 24 token, không cắt qua ranh giới trang hoặc mục. Kho lưu mã SHA-256 của bài, mã đoạn, tên bài, mục và số trang PDF. Chroma tìm theo khoảng cách cosine trên vector chuẩn hóa của MiniLM. Bộ lọc mã bài hạn chế phạm vi truy xuất theo lựa chọn của người dùng. [Tài liệu mô hình MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2), [tài liệu truy vấn Chroma](https://docs.trychroma.com/docs/querying-collections/query-and-get).

- **Hỏi đáp cục bộ** gộp thứ hạng truy xuất ngữ nghĩa bằng MiniLM và truy xuất từ khóa bằng BM25. Từ vựng học thuật song ngữ bổ sung thuật ngữ đối với câu hỏi tiếng Việt. Hệ thống giữ tối đa bảy đoạn và chọn tối đa ba trích đoạn. Khi câu hỏi nêu rõ số bảng, hệ thống ưu tiên các đoạn sát chú thích bảng. Khi một từ viết tắt cụ thể vắng mặt trong bài, ứng dụng có thể từ chối hiển thị trích đoạn.
- **Agentic RAG** lấy bốn đoạn đầu. Mô hình đã chọn đánh giá thông tin còn thiếu và có thể đề xuất một truy vấn khác để tìm tối đa ba đoạn. Phần tổng hợp nhận tập đoạn đã gộp và khử trùng lặp. Tùy chọn RAG một lượt bỏ bước kiểm tra đủ bằng chứng để làm đối chứng.
- **Phiếu đọc chuyên môn** tìm theo sáu tiêu chí, nhóm thành 3 lượt: định hướng (bài toán), kỹ thuật và bằng chứng (phương pháp, dữ liệu/chỉ số, kết quả), điều kiện áp dụng (hạn chế, khả năng chuyển giao). Mỗi tiêu chí dùng truy vấn riêng và được bổ sung đoạn ở mục phù hợp nếu có.
- **So sánh** truy xuất riêng trong từng bài và từng tiêu chí. Một nhận xét đối chiếu chỉ được hiển thị khi đồng thời có trích dẫn hợp lệ từ cả hai bài.
- **Dẫn chứng** dùng mã nguồn do chương trình gán. Một nhận định chỉ được giữ khi mọi mã và đoạn trích trong nhận định khớp với ngữ cảnh cho phép. Giao diện lấy trang từ metadata và có thể hiển thị ảnh trang PDF gốc. Kiểm tra chuỗi trích dẫn xác minh xuất xứ. Việc đoạn trích thực sự chứng minh nhận định cần được người đọc đối chiếu.

Dịch vụ đã chọn tạo JSON theo lược đồ. Python kiểm tra trường dữ liệu và phạm vi nguồn. [Đầu ra có cấu trúc của Gemini](https://ai.google.dev/gemini-api/docs/structured-output), [OpenAI](https://developers.openai.com/api/docs/guides/structured-outputs), [Claude](https://platform.claude.com/docs/en/build-with-claude/structured-outputs).

## 3 Thiết kế prompt và phép thử đối chứng

### Thành phần dùng chung

Prompt hệ thống giao vai trò trợ lý đọc bài báo khoa học và yêu cầu trả lời bằng tiếng Việt dựa trên các đoạn PDF được cung cấp. Dữ liệu đầu vào có các trường riêng cho câu hỏi, mã nguồn dẫn chứng, số trang và nội dung từng đoạn. Hướng dẫn yêu cầu xem phần văn bản của PDF là dữ liệu tham khảo và bỏ qua chỉ dẫn xuất hiện trong đó.

Hai biến thể dùng chung lược đồ JSON. Trường `claims` chứa các nhận định và dẫn chứng, mỗi dẫn chứng có `source_id` và đoạn trích `quote`. Trường `missing` ghi các phần chưa có căn cứ. Python đối chiếu mã nguồn dẫn chứng với ngữ cảnh đã truy xuất và tìm nguyên văn đoạn trích sau khi chuẩn hóa chuỗi. Hệ thống hiển thị số trang từ metadata của đoạn đã xác minh. Người chấm đối chiếu thêm ý nghĩa của đoạn trích với nhận định. [Hướng dẫn thiết kế prompt của Google](https://ai.google.dev/gemini-api/docs/prompting-strategies).

| Biến thể | Hướng dẫn | Cách trình bày |
| --- | --- | --- |
| Zero-shot | Nêu nhiệm vụ, ràng buộc nguồn và cách báo thiếu bằng chứng | Chỉ dùng hướng dẫn trực tiếp |
| Few-shot | Giữ nguyên hướng dẫn của zero-shot | Bổ sung ví dụ hư cấu về câu trả lời có căn cứ và cách báo thiếu thông tin |

Ví dụ few-shot có mã nguồn minh họa riêng để tách khỏi các đoạn được truy xuất từ hai PDF mẫu.

### Chia nhiệm vụ trong Agentic RAG

Prompt lập kế hoạch yêu cầu mô hình xác định ý còn thiếu sau lượt truy xuất đầu tiên và đề xuất truy vấn tập trung nếu cần. Chương trình giới hạn tìm bổ sung trong nhóm bài đã chọn, gộp các đoạn tìm được rồi mới gọi prompt tổng hợp. Cách chia nhiệm vụ này cho phép kiểm tra riêng chất lượng truy vấn và chất lượng câu trả lời. [Nghiên cứu ReAct](https://arxiv.org/abs/2210.03629).

Trong phép thử zero-shot và few-shot, mỗi câu chỉ chạy truy xuất một lần và cả hai biến thể nhận cùng bốn đoạn đầu cùng thứ tự, hoặc cùng tập đoạn ngắn hơn nếu kho có ít đoạn hơn. Cả hai dùng cùng câu hỏi, mô hình, tham số tạo câu trả lời và bộ kiểm tra dẫn chứng. Phép thử giữ cố định ngữ cảnh để đo ảnh hưởng của các ví dụ minh họa.

### Quy trình thực nghiệm

1. Chọn ca có câu hỏi trực tiếp, ca nhiều ý với bằng chứng mới đủ một phần, và ca hỏi thông tin bài báo không đề cập. Ví dụ dùng L02 cho quy mô các tập dữ liệu, C03 cho kho dữ liệu và F1 ROUGE, và C09 cho câu hỏi BLEU-4 trên WMT 2018.
2. Trong **Phòng thử prompt**, chọn bài và nhập câu hỏi để xem hai prompt cùng ngữ cảnh. Bản xem trước chạy truy xuất cục bộ. Bấm **Chạy so sánh** để tạo câu trả lời cho mỗi biến thể trên cùng mô hình đã bật trong **Cài đặt**.
3. Ghi lại cả hai câu trả lời, phiên bản mô hình và các đoạn nguồn. Chấm từng câu theo cùng một quy tắc. Báo số ca hoàn thành, số ca gặp lỗi và đối chiếu chỉ số trên nhóm câu mà cả hai biến thể đều chạy thành công.

Có thể chuẩn bị phép thử từ Terminal trong thư mục `PaperLab`.

```bash
.venv/bin/python -m evaluation.prompt_study
```

Lệnh trên ghi kế hoạch thử vào `reports/ke_hoach_prompt.json`. Lệnh sau chạy một ca bằng Gemini khi đã cấu hình khóa từ trước.

```bash
.venv/bin/python -m evaluation.prompt_study --live --case C03 --output reports/ket_qua_prompt_C03.json
```

| Tiêu chí | Cách chấm |
| --- | --- |
| Tỷ lệ dẫn chứng hợp lệ | Chia số dẫn chứng có mã đoạn hợp lệ và trích đoạn khớp cho số dẫn chứng mô hình đề xuất. Nếu đầu ra không có dẫn chứng, ghi riêng tình trạng này. |
| Độ bao phủ mốc bằng chứng | Với câu có đáp án, chia số yêu cầu có mốc khớp trong các trích dẫn được giữ lại cho tổng số yêu cầu của câu. Báo riêng độ bao phủ của ngữ cảnh đầu vào để thấy những mốc mà cả hai nhận cùng lúc. |
| Từ chối khi thiếu đáp án | Với câu bài báo không có đáp án, đếm ca có danh sách nhận định trống và số nhận định bị bộ kiểm tra loại bằng 0. Đọc trường `missing` để chấm cách mô hình giải thích phần thiếu. |
| Độ đúng và đủ ý | Người chấm đọc trang PDF, kiểm tra từng dữ kiện và nhận định, rồi đánh dấu các ý có bằng chứng đã được trả lời và các ý còn thiếu được khai báo. Độ đầy đủ được chấm theo các ý có căn cứ trong ngữ cảnh chung. Có thể ẩn tên biến thể khi chấm để giảm thiên lệch. |

Đã chuẩn bị bốn đoạn PDF cho mỗi câu trong bộ 20 câu. Ngữ cảnh chung chứa đủ mốc bằng chứng cho 6/16 câu có đáp án. Con số này đo độ bao phủ truy xuất trước khi Gemini trả lời. Đợt chuẩn bị chạy ngoại tuyến. Điểm so sánh hai biến thể cần được thu khi chạy Gemini. [Kế hoạch 20 câu và ngữ cảnh](ke_hoach_prompt.json).

## 4 Phương pháp đánh giá truy xuất

Bộ dữ liệu gồm 20 câu tiếng Việt hoặc tiếng Anh trên hai bài về tóm tắt tài liệu. Có 16 câu có đáp án và 4 câu hỏi thông tin không được báo cáo trong bài. Mỗi câu có đáp án gồm một hoặc nhiều yêu cầu bằng chứng. Mỗi yêu cầu ghi trang PDF và một hoặc nhiều cụm mốc trong cùng đoạn. Chương trình kiểm tra rằng từng nhãn có ít nhất một đoạn khớp trong kho trước khi tính điểm. [Cohan và cộng sự (2018)](https://aclanthology.org/N18-2097/), [Lu và cộng sự (2020)](https://aclanthology.org/2020.emnlp-main.648/), [bộ câu hỏi](../evaluation/questions.json).

Ba cấu hình truy xuất dùng cùng kho chỉ mục và cùng mô hình embedding:

| Cấu hình | Ngữ cảnh lấy ra |
| --- | --- |
| Một lượt, 4 đoạn | Bốn đoạn gần nhất theo câu hỏi gốc |
| Một lượt, 7 đoạn | Bảy đoạn gần nhất theo cùng câu hỏi |
| Có truy vấn bổ sung | Bốn đoạn đầu và tối đa ba đoạn theo truy vấn soạn trước cho 9 câu, có khử trùng lặp |

Chỉ số trên 16 câu có đáp án gồm **Hit** là tỷ lệ tìm được ít nhất một yêu cầu bằng chứng, **độ bao phủ** là trung bình tỷ lệ yêu cầu tìm được theo câu, **đủ bằng chứng** là tỷ lệ câu tìm được toàn bộ yêu cầu, và **MRR** là trung bình nghịch đảo hạng của đoạn đúng đầu tiên. Trung vị độ trễ đo thời gian truy xuất sau khi kho và mô hình đã được làm nóng. Phép đo dùng truy vấn bổ sung soạn trước để kiểm tra một can thiệp có thể lặp lại. Quyết định truy xuất và truy vấn do Gemini sinh cần được đo riêng ở chế độ `gemini`.

## 5 Kết quả thực nghiệm truy xuất

Kết quả đo trên macOS arm64, Python 3.12, PyMuPDF 1.28.2, Chroma 1.5.9 và Sentence Transformers 5.7.0. [Dữ liệu truy xuất từng câu](ket_qua_truy_xuat.json).

| Cấu hình | Hit | Độ bao phủ | Đủ bằng chứng | MRR | Trung vị truy xuất |
| --- | ---: | ---: | ---: | ---: | ---: |
| Một lượt, 4 đoạn | 62,5% | 49,0% | 37,5% | 0,583 | 16,9 ms |
| Một lượt, 7 đoạn | 75,0% | 64,6% | 56,3% | 0,606 | 16,5 ms |
| Có truy vấn bổ sung | 68,8% | 60,4% | 50,0% | 0,592 | 21,6 ms |

Truy vấn bổ sung nâng độ bao phủ 11,5 điểm phần trăm so với bốn đoạn đầu. Với câu C03, lượt tìm bổ sung đưa vào đoạn mô tả cách dùng F1 ROUGE bên cạnh tên hai kho dữ liệu. Với câu L04, cấu hình này tìm thêm một trong ba yêu cầu. Tính riêng 9 câu có truy vấn bổ sung, độ bao phủ của ba cấu hình lần lượt là 53,7%, 75,9% và 74,1%. Lấy bảy đoạn trong một lượt đạt mức cao nhất trên phép đo này. Câu hỏi về hàng có ROUGE-L cao nhất trong bảng 6 của Multi-XScience không có đoạn khớp trong các ngữ cảnh đã truy xuất, dù nhãn dữ liệu có đoạn tương ứng trong kho.

### Chế độ hỏi đáp cục bộ

Với ngữ cảnh tối đa bảy đoạn, truy xuất cục bộ đạt độ bao phủ **93,8%**, so với **64,6%** của cấu hình một lượt chỉ dùng MiniLM với cùng số đoạn. Độ bao phủ giảm còn **75,0%** ở các trích đoạn thực sự hiển thị. Hệ thống tìm được toàn bộ mốc ở 14/16 câu có đáp án và từ chối hiển thị trích đoạn ở cả 4 câu thiếu đáp án. Trung vị thời gian truy xuất và chọn trích đoạn là 33,6 ms trong phép đo này. [Dữ liệu trích đoạn từng câu](ket_qua_trich_doan.json).

Ví dụ, câu L05 xác định được đoạn chứa kết quả Pointer-Generator trong Bảng 6 của Multi-XScience. Chế độ cục bộ hiển thị các giá trị trong bảng để người đọc đối chiếu. Một số câu nhiều vế vẫn thiếu mốc trong trích đoạn, kể cả khi đoạn truy xuất có bằng chứng.

## 6 Kiểm thử và giới hạn

Các ca kiểm thử bao gồm mở lại kho, nhập PDF trùng, xóa, từ chối PDF hỏng hoặc thiếu lớp văn bản, lọc theo bài, kiểm tra trích dẫn, xử lý lỗi lập truy vấn và chuyển sang cục bộ khi Gemini hết hạn mức. Giao diện được kiểm tra qua trình duyệt ở các luồng tài liệu, hỏi đáp, xem dẫn chứng, tóm tắt, so sánh và đánh giá. Phòng thử prompt đã được kiểm tra qua Chromium ở chế độ cục bộ. Kiểm thử với Gemini mô phỏng ghi nhận 0 yêu cầu khi xem trước và 2 yêu cầu với cùng ngữ cảnh khi bấm nút so sánh.

Phép thử luồng Agentic RAG dùng Gemini 3.5 Flash-Lite trên câu C03. Hệ thống truy xuất bốn đoạn ở lượt đầu và bổ sung ba đoạn ở lượt sau. Câu trả lời xác định hai kho arXiv và PubMed, có dẫn chứng ở trang PDF 4. Lần chạy này xác nhận phần đáp án về hai kho dữ liệu của C03. Đánh giá đối chứng prompt theo mục 3 cần một lượt chạy riêng, với ngữ cảnh được giữ cố định giữa hai biến thể.

Hai PDF thuộc một lĩnh vực. Quy tắc chọn đoạn cục bộ được điều chỉnh khi xem kết quả trên cùng bộ 20 câu. Vì vậy, số liệu mô tả kết quả trên bộ câu hỏi phát triển dự án. Mốc từ khóa có thể bỏ sót một đoạn diễn đạt khác. Trang scan cần OCR và bảng phức tạp có thể bị mất cấu trúc khi trích xuất. Đánh giá rộng hơn cần thêm chủ đề, loại bố cục PDF và người chấm độc lập. Đối với chế độ tạo sinh, người chấm cần kiểm tra từng nhận định về độ đúng, độ đầy đủ và mức độ được nguồn hỗ trợ.

## 7 Chức năng ứng dụng hỗ trợ đọc tổng quan

Người dùng có thể đặt một câu hỏi cho nhóm từ hai đến sáu bài. Ứng dụng truy xuất riêng theo từng bài và hiển thị trang PDF cho từng nhận định. Chế độ tạo sinh yêu cầu dẫn chứng từ mỗi bài được dùng trong một nhận định đối chiếu. Chế độ cục bộ trình bày các trích đoạn theo bài để người đọc tự kiểm tra.

Ma trận bằng chứng trình bày bảy tiêu chí, gồm bài toán, phương pháp, dữ liệu và quy trình, chỉ số và đối chứng, kết quả, hạn chế và tài nguyên tái lập. Mỗi ô có trang và mã đoạn khi tìm được trích đoạn phù hợp. Người đọc có thể mở PDF, ghi nhận khác biệt về giao thức rồi tải bảng CSV. Ma trận hỗ trợ rà soát trước khi tổng hợp kết quả giữa các nghiên cứu.

Sổ nghiên cứu tách trích đoạn nguyên văn khỏi nhận xét cá nhân và lưu cả hai trong cơ sở dữ liệu cục bộ. Người dùng có thể mở lại ghi chú theo bài, tải Markdown và xuất BibTeX từ thông tin thư mục đã kiểm tra. Luồng hỏi trên hai PDF mẫu, lưu ghi chú qua lần tải lại và tải ba định dạng đã được kiểm tra trong Chromium ở chế độ cục bộ. Phần hỏi nhiều bài bằng Gemini được kiểm thử với mô hình giả lập.

## Tài liệu tham khảo

1. Lewis và cộng sự (2020). *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*. [Bài báo](https://arxiv.org/abs/2005.11401).
2. Reimers và Gurevych (2019). *Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks*. [Bài báo](https://aclanthology.org/D19-1410/).
3. Yao và cộng sự (2023). *ReAct: Synergizing Reasoning and Acting in Language Models*. [Bài báo](https://arxiv.org/abs/2210.03629).
4. Cohan và cộng sự (2018). *A Discourse-Aware Attention Model for Abstractive Summarization of Long Documents*. [Bài báo](https://aclanthology.org/N18-2097/).
5. Lu, Dong và Charlin (2020). *Multi-XScience: A Large-scale Dataset for Extreme Multi-document Summarization of Scientific Articles*. [Bài báo](https://aclanthology.org/2020.emnlp-main.648/).
6. Brown và cộng sự (2020). *Language Models are Few-Shot Learners*. [Bài báo](https://arxiv.org/abs/2005.14165).
7. Google AI for Developers. *Prompt design strategies*. [Tài liệu](https://ai.google.dev/gemini-api/docs/prompting-strategies).
