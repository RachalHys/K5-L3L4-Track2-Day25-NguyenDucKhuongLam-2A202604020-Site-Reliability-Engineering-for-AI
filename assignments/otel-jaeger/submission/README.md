# Assignment Day 25 · OpenTelemetry và Jaeger

Nguyễn Đức Khương Lam · MSSV 2A202604020

## Chạy và kiểm tra

Từ thư mục bài nộp:

```bash
docker compose up -d --build
```

Agent: http://localhost:8000/health · Jaeger: http://localhost:16686 · Prometheus: http://localhost:9090.

Sau khi agent sẵn sàng, chạy bộ kiểm tra từ thư mục cha:

```bash
cd ..
python3 check_assignment.py
```

Dừng hệ thống bằng `docker compose down` trong thư mục bài nộp. Trace lưu trong bộ nhớ Jaeger, nên cần gửi lại request sau khi tạo lại container.

## Cách hoạt động

```text
Request:    Client → Agent → Weather tool (HTTP) → Agent → Mock LLM
Telemetry:  Agent + Weather tool → OTel Collector → Jaeger (trace)
                                          └→ span metrics ← Prometheus ← Jaeger Monitor
```

Agent và tool dùng cùng một chương trình nhỏ, chọn vai trò qua biến môi trường. Context W3C được nhận và truyền bằng propagator của OpenTelemetry. Tên service, endpoint xuất trace và sampler parent-based lấy từ các biến `OTEL_*` trong Compose. Câu hỏi không được ghi vào trace; span LLM chỉ có thông tin model và số token mô phỏng.

| Trường hợp | Phản hồi | Quan sát |
|---|---:|---|
| Bình thường | 200 | Một trace có cả agent, tool và bước gọi LLM |
| Tool lỗi | 503 | Đúng ba lần gọi; retry có exponential backoff, full jitter và trần 400 ms |
| Tool chậm | 504 | Client timeout sau 600 ms, span ghi lỗi và exception |
| LLM lỗi | 502 | Span LLM có trạng thái ERROR và exception |

Chỉ retry lỗi 5xx. Collector sinh các chỉ số số lượt gọi và thời gian xử lý từ span; Prometheus thu thập mỗi 5 giây để Jaeger hiển thị ba biểu đồ Monitor.

## Kết quả

Bộ kiểm tra đạt **67/67 điểm tự động** và **10/10 điểm gợi ý**. Các mục chấm tay được minh chứng bằng cấu hình, cách truyền context và ba ảnh bên dưới.

Trace bình thường gồm hai service trong cùng một cây gọi:

![Trace bình thường](screenshots/trace-normal.png)

Trace tool lỗi cho thấy ba lần gọi, các span có dấu lỗi:

![Trace lỗi](screenshots/trace-error.png)

Monitor có latency, error rate và request rate; tỉ lệ lỗi lớn hơn 0 sau khi gửi các tình huống lỗi:

![Jaeger Monitor](screenshots/monitor.png)

## Ghi chú dùng AI

Sử dụng Codex (OpenAI) hỗ trợ triển khai tracing, cấu hình pipeline và rà soát cách trình bày. Việc kiểm chứng gồm bộ kiểm tra của đề, đối chiếu trace giữa hai service, kiểm tra các phản hồi lỗi và xem số liệu trực tiếp trên Jaeger/Prometheus.
