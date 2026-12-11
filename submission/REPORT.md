# Báo cáo Day 25: SRE cho dịch vụ LLM

Họ tên: Nguyễn Đức Khương Lam · MSSV: 2A202604020

Máy đo: Intel Core i5-13400F, 16 CPU logic; Linux WSL2, Python 3.12.3.

SLO giữ nguyên: TTFT p95 ≤ 800 ms, availability ≥ 99% trong 30 ngày.

## Phần A: SLI, SLO và baseline

**A1.** Availability là số request trả 200 chia tổng request. Latency được theo dõi bằng p95 TTFT của request thành công; good rate là tỉ lệ request vừa thành công vừa có TTFT không quá 800 ms trên toàn bộ request. TTFT phản ánh thời gian chờ token đầu, còn TPOT phản ánh tốc độ sinh các token tiếp theo. Tách hai chỉ số giúp phân biệt chờ đợi ở gateway/provider với tốc độ decode.

**A2.** Bản khởi đầu có 137/137 request thành công, good rate 100%. Sắp xếp TTFT của các request thành công và lấy p95 theo quy ước của lab được **165,8 ms**, khớp kết quả tổng hợp; TPOT p95 là **8,17 ms**. [Baseline](../results/baseline.json), [log request](../results/baseline.requests.jsonl), [span](../results/baseline.spans.jsonl).

**A3.** Budget là 1%: 30 × 24 × 60 × 1% = **432 phút**. Với tải đều 300 request/phút, tổng có 12.960.000 request, nên budget là **129.600 request lỗi**. Đây là quy đổi theo tải giả định của đề; availability trong bài được đo theo request.

## Phần B: Resilience dưới chaos

**B1.** Bảng trước/sau theo từng hook:

| Thay đổi | errors: success / p95 / amp | outage: success / p95 / amp | ratelimit: success / p95 / amp |
|---|---|---|---|
| starter (`results/before/chaos.json`) | _(điền)_ | _(điền)_ | _(điền)_ |
| _(điền)_ | _(điền)_ | _(điền)_ | _(điền)_ |

**B2.** Status được retry và lý do: _(điền)_

**B3.** Đánh đổi `retry-after` với TTFT ở `ratelimit`: _(điền)_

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

Sử dụng Codex (OpenAI) hỗ trợ giải thích yêu cầu, rà soát cách tính SLI/SLO và biên tập báo cáo. Kết quả được kiểm chứng bằng chương trình của lab, đối chiếu log request với số tổng hợp và kiểm tra tính toàn vẹn các tệp gốc.
