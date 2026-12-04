# Báo cáo công bố orders

Trả lời năm câu R7 bằng kết quả của chính lần chạy đã nộp. Mỗi câu 3–6 câu văn, toàn báo cáo tối đa 2 trang. Nêu số đo hoặc ID, đường dẫn và cơ chế tạo kết quả.

Giữ các tiêu đề và viết câu trả lời ngay dưới dòng nguồn số liệu.

## R1 · Chất lượng và đối soát

Trên dữ liệu tích hợp, từng chiều có bao nhiêu đơn vị lỗi và action nào được áp dụng? Rule nào dùng `WARN` thay cho `HOLD`, và điều gì xảy ra nếu đổi mức? Vì sao Gold so theo nhóm? Dẫn chênh lệch O-1042.

Nguồn số liệu: `results/quality.json` (khóa `integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`).

Trên dữ liệu tích hợp, Q01 lỗi 32/4.054 đơn vị và `HOLD`; Q02 lỗi 8/2.000 và `HOLD`; Q03 lỗi 9/4.252 và Q04 lỗi 27/4.252, cả hai `QUARANTINE`. Q05 lỗi 162/4.090 và dùng `WARN`; Q06 có 60/4.252 lần nhận trễ nhưng tỷ lệ đạt 0,9859 vượt ngưỡng 0,95 nên action là `PASS` ([results/quality.json](../results/quality.json)). Nếu nâng Q05 lên `HOLD`, replay lặp có thể chặn cả lô thay vì cảnh báo để xử lý theo khóa nguồn. Gold so theo cutoff, ngày, vùng và tiền tệ vì lệch trái dấu ở các nhóm khác nhau có thể triệt tiêu trong tổng lô; ca hold cho thấy O-1042 lệch 240.000 VND ở cấp đơn và nhóm lệch 460.000 so với 700.000 VND, nên con trỏ giữ `gold-prev` ([results/gate.json](../results/gate.json)).

## R2 · Nguồn đối chứng

Chỉ ra một đơn cụ thể bị Q01 bắt nhưng qua Q04. Vì sao validity chưa đủ để bảo đảm accuracy và hệ thật cần nguồn đối chứng gì?

Nguồn số liệu: `results/quarantine.jsonl` (dòng `rule_id` = `Q01`), `data/integration/order_events.jsonl` (đọc dòng theo `raw_ref`), `data/integration/payments_ledger.csv`.

Ở dòng `order_events.jsonl#L817`, Q01 cách ly O-00141/2 vì sự kiện có amount 261.500 VND trong khi ledger ghi 261.000 VND; trạng thái `paid` và số tiền nguyên dương nên hàng này qua Q04 ([quarantine](../results/quarantine.jsonl), [event line 817](../data/integration/order_events.jsonl#L817), [payment ledger](../data/integration/payments_ledger.csv)). Q04 chỉ kiểm kiểu và miền giá trị, nên một số nguyên không âm vẫn có thể sai về nghiệp vụ. Q01 phát hiện điều đó bằng đối chiếu cùng `(order_id, source_seq)` với payment ledger. Hệ thống thật cần ledger thanh toán hoặc settlement đáng tin cậy, có khóa giao dịch và cutoff rõ ràng, thay vì chỉ dựa vào dữ liệu do producer đơn hàng gửi.

## R3 · Hợp đồng và RACI

Giải thích ba kết quả bằng reason trong JUnit. Đề xuất version, thời gian giữ song song hai cột và người duyệt khi đổi `status` sang `order_status`. Ghi một dòng RACI từ ownership, có đúng một A. Nếu làm S2, đối chiếu với datacontract-cli.

Nguồn số liệu: `results/ci/results.xml`, `results/ci/summary.json`, `contracts/ownership.yaml`.

Candidate đổi tên `status` thành `order_status` ở 1.5.0 bị `BLOCK / BREAKING_REQUIRES_MAJOR`; candidate 2.0.0 thiếu phê duyệt bị `BLOCK / MISSING_CONSUMER_APPROVAL`; bản major có phê duyệt, migration và fixture đạt `PASS / MIGRATION_VERIFIED` (JUnit ghi hai ca BLOCK có chủ đích; xem [summary](../results/ci/summary.json) và [JUnit](../results/ci/results.xml)). Đề xuất dùng 2.0.0 và giữ hai cột cùng được cập nhật trong 30 ngày trước khi bỏ `status`, sau khi consumer xác nhận chuyển đổi. RACI là `orders_owner: A`, `orders_steward: R`, `platform_custodian: R`, `privacy_officer: C`; ba consumer bắt buộc trong ownership registry cần phê duyệt đúng candidate digest.

## R4 · Lineage và độ phủ

Nêu run ID thật của `normalize_orders` và đường tới `serving.orders_agent/order_status`. Coverage 2/3 cho phép kết luận gì về view và cần sự kiện nào để xác nhận?

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`, `results/lineage/full/impact.json`.

Run `normalize_orders` là `7924f02e-8cad-5692-bb04-7b3993fccb16`; đường tới view là `source.orders/status → bronze.order_events/after.status → silver.orders/status → serving.orders_agent/order_status` ([events](../results/lineage/deck/events.jsonl)). Deck có coverage 2/3: hai cạnh sau đã quan sát, nhưng thiếu sự kiện nối nguồn tới Bronze nên tác động từ `source.orders/status` tới view mới là `POSSIBLE_IMPACT`. Khi ingest event được thêm ở ca full, coverage thành 3/3 và tác động được xác nhận ([deck impact](../results/lineage/deck/impact.json), [full impact](../results/lineage/full/impact.json)).

## R5 · Quyền đọc và lưu giữ

Đối chiếu một allow và một deny theo request ID. Nêu một ca detector báo nhầm hoặc bỏ sót, hoặc ghi rõ kết quả quan sát nếu không có lỗi. Nhãn hợp đồng bảo vệ gì khi detector bỏ sót? Dựa trên Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP, trường nào cần bảo vệ, view đáp ứng đến đâu và đề xuất giữ quarantine bao lâu? Dẫn điều khoản theo [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

Nguồn số liệu: `results/audit.jsonl`, `results/access.json`, `results/pii.json` (`errors`), `docs/LEGAL_NOTES.md`.

`req-01` được allow cho vùng NORTH; `req-03` bị deny vì yêu cầu SOUTH không khớp vùng trong principal, và cả sáu request deny đều tạo 0 lượt SQL ([results/audit.jsonl](../results/audit.jsonl), [results/access.json](../results/access.json)). Detector ghi nhận 78 TP, 0 FP, 0 FN, precision/recall 1,00 và không có lỗi trong corpus công khai ([results/pii.json](../results/pii.json)); đây là kết quả trên corpus này, không bảo đảm nhận ra cách viết bị biến đổi. Nhãn `restricted` cho họ tên, email, điện thoại, số định danh; `internal` cho customer_id và segment; `public` cho region giúp kiểm soát cả khi detector bỏ sót. View chỉ đưa projection cần cho agent, che email, dùng ghi chú đã thay span PII và lọc theo vùng của principal. Đề xuất quarantine tối đa 30 ngày để đối soát/phát lại rồi xóa khi hết mục đích, trừ legal hold được phê duyệt; đề xuất này cần được chủ thể dữ liệu và Legal xác nhận theo nguyên tắc thời hạn phù hợp ở Điều 3(2–4), Điều 14(1,3) Luật 91/2025/QH15 và yêu cầu chính sách lưu/xóa ở Điều 9(2)(b–c) Nghị định 356/2025/NĐ-CP ([LEGAL_NOTES](../docs/LEGAL_NOTES.md), [Luật 91](https://vanban.chinhphu.vn/?docid=214590&pageid=27160), [Nghị định 356](https://vanban.chinhphu.vn/?docid=216387&pageid=27160)).
