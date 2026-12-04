# Phản tư kỹ thuật

| Nội dung | Ghi nhận |
|---|---|
| Một quyết định kỹ thuật đã đổi sau phép kiểm. Ghi tên phép kiểm và thay đổi. | Quan sát CP0 cho thấy replay seq 42 làm baseline tính O-1042 thành 480.000 VND. Vì vậy CP2 giữ một đại diện cho cùng khóa `(order_id, source_seq)`; nếu cùng khóa có payload khác nhau thì cách ly cả nhóm. Kiểm CP2 đạt 12/12. |
| Một giới hạn còn lại và tình huống ảnh hưởng đến kết quả. | Detector nhận các dạng email, điện thoại và số định danh đã quy định; cách viết bị chèn dấu hoặc biến đổi ngoài mẫu có thể không được phát hiện. Khi có ghi chú tự do mới, cần bổ sung mẫu đã được phê duyệt và đo lại precision/recall. |
| Mức dùng AI theo RULES, công cụ và phần đã dùng nếu có, cùng cách tự kiểm. | Đã dùng Codex để viết và sửa SQL CP1, hàm Python CP1–CP5, workflow CP3 và bản nháp báo cáo/phản tư. Tự kiểm bằng `run.py check CP1`–`CP5`, sau đó `run.py all` và `evaluate.py`; mọi checkpoint đạt, điểm D công khai 85/85. |
