# Báo cáo Day 25: SRE cho dịch vụ LLM

Họ tên: Nguyễn Đức Khương Lam · MSSV: 2A202604020

Máy đo: Intel Core i5-13400F, 16 CPU logic; Linux WSL2, Python 3.12.3.

SLO giữ nguyên: TTFT p95 ≤ 800 ms, availability ≥ 99% trong 30 ngày.

## Phần A: SLI, SLO và baseline

**A1.** Availability là số request trả 200 chia tổng request. Latency được theo dõi bằng p95 TTFT của request thành công; good rate là tỉ lệ request vừa thành công vừa có TTFT không quá 800 ms trên toàn bộ request. TTFT phản ánh thời gian chờ token đầu, còn TPOT phản ánh tốc độ sinh các token tiếp theo. Tách hai chỉ số giúp phân biệt chờ đợi ở gateway/provider với tốc độ decode.

**A2.** Bản khởi đầu có 137/137 request thành công, good rate 100%. Sắp xếp TTFT của các request thành công và lấy p95 theo quy ước của lab được **165,8 ms**, khớp kết quả tổng hợp; TPOT p95 là **8,17 ms**. [Baseline](../results/baseline.json), [log request](../results/baseline.requests.jsonl), [span](../results/baseline.spans.jsonl).

**A3.** Budget là 1%: 30 × 24 × 60 × 1% = **432 phút**. Với tải đều 300 request/phút, tổng có 12.960.000 request, nên budget là **129.600 request lỗi**. Đây là quy đổi theo tải giả định của đề; availability trong bài được đo theo request.

## Phần B: Resilience dưới chaos

**B1.** Mỗi ô ghi **thành công (%) / p95 TTFT (ms) / amplification**; dấu — nghĩa là không có request thành công.

| Thay đổi tích lũy | errors | outage | ratelimit |
|---|---|---|---|
| [Khởi đầu](../results/before/chaos.json) | 76.8 / 153.2 / 1.000 | 0.0 / — / 1.000 | 85.2 / 171.4 / 1.000 |
| [Retry](../results/steps/retry/chaos.json) | 98.6 / 153.1 / 1.275 | 0.0 / — / 3.000 | 85.2 / 167.9 / 1.321 |
| [Backoff có jitter](../results/steps/backoff/chaos.json) | 100.0 / 206.2 / 1.290 | 0.0 / — / 3.000 | 92.6 / 2119.7 / 1.321 |
| [Circuit breaker](../results/steps/breaker/chaos.json) | 100.0 / 206.0 / 1.290 | 0.0 / — / 0.261 | 86.4 / 1152.4 / 1.086 |
| [Fallback](../results/steps/fallback/chaos.json) | 100.0 / 207.2 / 1.290 | 100.0 / 139.4 / 1.261 | 88.9 / 2091.6 / 1.272 |

Retry được giới hạn ở 3 lần gọi mỗi model. Backoff bắt đầu ở 50 ms, tăng theo hàm mũ và lấy full jitter, trần 200 ms để dành phần lớn budget cho xử lý. Breaker mở sau 5 lỗi liên tiếp, chờ 2 giây rồi cho một probe; khóa bảo vệ trạng thái giữa các thread. Breaker giảm việc gọi model đã sập, còn fallback mới khôi phục được thành công. Ở outage, toàn bộ request thành công dùng model nhỏ hơn: giữ dịch vụ nhưng chấp nhận giảm chất lượng câu trả lời.

**B2.** Retry 429, 502, 503 và 504 vì đây là rate limit hoặc lỗi upstream có thể hồi phục. Với 429, thời gian đợi ít nhất bằng `retry-after`. Không retry 400, 401, 403 hay 404 vì gửi lại cùng request không sửa được nội dung, xác thực, quyền hoặc tài nguyên sai. Request không hợp lệ cần được sửa trước khi gửi lại.

**B3.** Trong phép đo riêng cho backoff, ratelimit tăng success từ **85,2% lên 92,6%**, nhưng p95 TTFT tăng từ **167,9 lên 2.119,7 ms**; good rate giảm từ **85,2% xuống 81,5%**. Chờ đúng `retry-after` giúp hoàn tất thêm request nhưng không giữ được TTFT 800 ms. Bài làm chọn tôn trọng thời gian provider yêu cầu và hạn chế tải vào bằng admission control; không rút ngắn thời gian đợi để đổi lấy retry dồn dập. [Retry tức thời](../results/steps/retry/chaos.json), [backoff](../results/steps/backoff/chaos.json).

## Phần C: Công bằng giữa tenant và load shedding

**C1.** Cách chọn `tenant_rate_per_s`, `tenant_burst`: _(điền)_

**C2.** 503 sớm so với xếp hàng, số `shop`/`noisy` trước và sau: _(điền)_

**C3.** Token bucket khi có nhiều replica và bản production: _(điền)_

## Phần D: Capacity, đầu gối, Little's law

**D1.** Đầu gối trước và sau, goodput theo offered: _(điền)_

**D2.** Kiểm Little's law: _(điền)_

**D3.** Số replica cho 60 req/s và giả định: _(điền)_

## Phần E: Cảnh báo, runbook, postmortem

**E1.** Ngưỡng và % budget mỗi rule: _(điền)_

**E2.** Runbook cảnh báo page nhanh: _(điền)_

**E3.** Postmortem sự cố `fast_burn` (≤ 1 trang): _(điền)_

## Ghi chú dùng AI

Sử dụng Codex (OpenAI) hỗ trợ giải thích yêu cầu, xây dựng và rà soát policy, phân tích số đo và biên tập báo cáo. Kết quả được kiểm chứng bằng chương trình của lab, đối chiếu log request với số tổng hợp và kiểm tra tính toàn vẹn các tệp gốc.
