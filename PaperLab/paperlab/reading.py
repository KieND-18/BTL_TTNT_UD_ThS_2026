"""Khung đọc bài báo theo 3 lượt, hướng ứng dụng và chuyên môn."""

from __future__ import annotations

# Nhóm tiêu chí tóm tắt/so sánh theo Keshav 3-pass + checklist áp dụng.
PASS_GROUPS = (
    ("pass1", "Lượt 1 · Định hướng", ("problem",)),
    ("pass2", "Lượt 2 · Kỹ thuật và bằng chứng", ("method", "evaluation", "results")),
    ("apply", "Lượt 3 · Điều kiện áp dụng", ("limitations", "applicability")),
)

READING_MODES = {
    "pass1": "Lượt 1 · Định hướng",
    "pass2": "Lượt 2 · Kỹ thuật",
    "apply": "Áp dụng chuyên môn",
}

SUGGESTIONS_BY_MODE = {
    "pass1": (
        "Bài báo thuộc loại nào và đóng góp chính là gì?",
        "Bài toán và giả định xuất phát điểm được nêu ra sao?",
        "Kết luận tác giả muốn người đọc mang đi điều gì?",
    ),
    "pass2": (
        "Phương pháp gồm những bước chính nào, có thể tái lập không?",
        "Dữ liệu, chỉ số và baseline được thiết lập như thế nào?",
        "Kết quả số nào là mạnh nhất và điều kiện thí nghiệm kèm theo?",
    ),
    "apply": (
        "Những hạn chế nào làm giảm khả năng mang sang hệ thống thực?",
        "Giả định dữ liệu hoặc thiết lập nào có thể gãy khi áp dụng?",
        "Cần điều kiện gì để chuyển phương pháp này sang bài toán của mình?",
    ),
}

CORPUS_SUGGESTIONS_BY_MODE = {
    "pass1": (
        "Các bài cùng giải quyết bài toán nào và khác nhau ở đóng góp nào?",
        "Giả định xuất phát của từng bài khác nhau ra sao?",
        "Kết luận nào có thể mang sang bài toán thực tế chung?",
    ),
    "pass2": (
        "Phương pháp và giả định kỹ thuật của các bài khác nhau ở đâu?",
        "Các bài dùng dữ liệu và giao thức đánh giá nào?",
        "Kết quả nào so được với nhau vì cùng metric và thiết lập?",
    ),
    "apply": (
        "Các tác giả nêu hạn chế nào ảnh hưởng đến khả năng áp dụng?",
        "Bài nào có tài nguyên hoặc mô tả đủ để tái lập thực tế hơn?",
        "Khi mang sang hệ thống thật, bài nào có điều kiện chuyển giao rõ hơn?",
    ),
}

APPLICATION_CHECKLIST = (
    "Giả định đầu vào/đầu ra có khớp ngữ cảnh mình không?",
    "Dữ liệu và chi phí tính toán có khả thi khi triển khai không?",
    "Metric có đo đúng giá trị nghiệp vụ, hay chỉ đẹp trên benchmark?",
    "Baseline và thiết lập đánh giá có công bằng với bài toán mình không?",
    "Hạn chế nào buộc phải xử lý trước khi dùng?",
    "Có đủ chi tiết/code/data để làm lại trong thời gian thực tế không?",
)


def pass_label_for_criterion(key: str) -> str:
    for _, label, keys in PASS_GROUPS:
        if key in keys:
            return label
    return "Đọc bài báo"
