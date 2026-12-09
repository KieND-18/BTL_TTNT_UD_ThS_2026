# Sơ đồ thuật toán Agentic RAG — PaperLab

Khớp đúng `ResearchAssistant.ask()` trong `paperlab/rag.py`.  
Hằng số: tìm 4 đoạn ban đầu, nếu cần thì tìm thêm tối đa 3 đoạn (chỉ 1 lần).

## Sơ đồ

```mermaid
flowchart LR
    q(["Người dùng hỏi + chọn bài báo"]) --> r1["Lượt 1: tìm 4 đoạn liên quan trong bài"]
    r1 --> agentic{"Có bật Agentic và đã tìm được đoạn?"}
    agentic -->|"Không"| merge
    agentic -->|"Có"| plan["LLM xem còn thiếu gì và có cần tìm tiếp không"]
    plan --> follow{"Được phép tìm thêm? Có truy vấn mới hợp lệ"}
    follow -->|"Không hoặc kế hoạch lỗi"| merge
    follow -->|"Có"| r2["Lượt 2: tìm thêm tối đa 3 đoạn trong cùng bài"]
    r2 --> merge["Gộp các đoạn đã tìm được"]
    merge --> empty{"Có tìm được đoạn nào không?"}
    empty -->|"Không"| noEv["Báo: chưa tìm thấy đủ bằng chứng trong bài"]
    empty -->|"Có"| gen["LLM viết câu trả lời + dẫn chứng + phần còn thiếu"]
    gen --> check["Python kiểm tra dẫn chứng có khớp đoạn gốc không"]
    check --> final["Nếu thiếu căn cứ thì thêm cảnh báo thiếu bằng chứng"]
    noEv --> out(["Hiển thị câu trả lời tiếng Việt + trang PDF"])
    final --> out
```

## Giải thích ngắn

| Ô trên sơ đồ | Nghĩa dễ hiểu |
| --- | --- |
| Lượt 1 | Tìm 4 đoạn trong bài gần với câu hỏi nhất |
| LLM xem còn thiếu gì | Mô hình chỉ quyết định có cần tìm thêm không, chưa trả lời |
| Lượt 2 | Chỉ chạy thêm **một lần**, tối đa 3 đoạn |
| Gộp các đoạn đã tìm được | Ghép đoạn lượt 1 và lượt 2 để đưa cho LLM |
| Có tìm được đoạn nào không? | Nếu không có đoạn nào thì không thể trả lời có căn cứ |
| LLM viết câu trả lời | Trả lời phần có căn cứ; phần chưa có thì ghi là còn thiếu |
| Python kiểm tra dẫn chứng | Chỉ giữ dẫn chứng đúng đoạn và khớp chữ trong PDF |
| Cảnh báo thiếu bằng chứng | Khi trả lời không đủ căn cứ sau khi đã tìm (kể cả sau lượt 2) |

## Thêm 3 đoạn mà vẫn thiếu thì sao?

Không tìm lần 3. Vẫn viết câu trả lời từ các đoạn đang có, ghi rõ phần còn thiếu, kiểm tra dẫn chứng, rồi hiện kết quả cho người dùng.
