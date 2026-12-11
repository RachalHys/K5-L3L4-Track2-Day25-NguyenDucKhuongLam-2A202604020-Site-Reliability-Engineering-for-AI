# Báo cáo Day 25: SRE cho dịch vụ LLM

Họ tên: Nguyễn Đức Khương Lam · MSSV: 2A202604020

Máy đo: Intel Core i5-13400F, 16 CPU logic; Linux WSL2, Python 3.12.3.

SLO giữ nguyên: TTFT p95 ≤ 800 ms, availability ≥ 99% trong 30 ngày.

## Phần A: SLI, SLO và baseline

**A1.** Availability là số request trả 200 chia tổng request. Latency được theo dõi bằng p95 TTFT của request thành công; good rate là tỉ lệ request vừa thành công vừa có TTFT không quá 800 ms trên toàn bộ request. TTFT phản ánh thời gian chờ token đầu, còn TPOT phản ánh tốc độ sinh các token tiếp theo. Tách hai chỉ số giúp phân biệt chờ đợi ở gateway/provider với tốc độ decode.

**A2.** Baseline với policy cuối có 137/137 request thành công, good rate 100%. Sắp xếp TTFT của các request thành công và lấy p95 theo quy ước của lab được **167,5 ms**, khớp kết quả tổng hợp; TPOT p95 là **8,18 ms**. [Baseline](../results/baseline.json), [log request](../results/baseline.requests.jsonl), [span](../results/baseline.spans.jsonl).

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
| [Policy cuối](../results/chaos.json) | 100.0 / 206.3 / 1.290 | 100.0 / 141.3 / 1.261 | 88.9 / 2090.6 / 1.272 |

Retry được giới hạn ở 3 lần gọi mỗi model. Backoff bắt đầu ở 50 ms, tăng theo hàm mũ và lấy full jitter, trần 200 ms để dành phần lớn budget cho xử lý. Breaker mở sau 5 lỗi liên tiếp, chờ 2 giây rồi cho một probe; khóa bảo vệ trạng thái giữa các thread. Breaker giảm việc gọi model đã sập, còn fallback mới khôi phục được thành công. Ở outage, toàn bộ request thành công dùng model nhỏ hơn: giữ dịch vụ nhưng chấp nhận giảm chất lượng câu trả lời.

**B2.** Retry 429, 502, 503 và 504 vì đây là rate limit hoặc lỗi upstream có thể hồi phục. Với 429, thời gian đợi ít nhất bằng `retry-after`. Không retry 400, 401, 403 hay 404 vì gửi lại cùng request không sửa được nội dung, xác thực, quyền hoặc tài nguyên sai. Request không hợp lệ cần được sửa trước khi gửi lại.

**B3.** Trong phép đo riêng cho backoff, ratelimit tăng success từ **85,2% lên 92,6%**, nhưng p95 TTFT tăng từ **167,9 lên 2.119,7 ms**; good rate giảm từ **85,2% xuống 81,5%**. Chờ đúng `retry-after` giúp hoàn tất thêm request nhưng không giữ được TTFT 800 ms. Bài làm chọn tôn trọng thời gian provider yêu cầu và hạn chế tải vào bằng admission control; không rút ngắn thời gian đợi để đổi lấy retry dồn dập. [Retry tức thời](../results/steps/retry/chaos.json), [backoff](../results/steps/backoff/chaos.json).

## Phần C: Công bằng giữa tenant và load shedding

**C1.** Baseline tải nhẹ có thời gian lưu trung bình khoảng 0,378 s, tương ứng 6 / 0,378 ≈ **15,9 request/s**. Chọn **10 request/s mỗi tenant**, burst **12 request** (khoảng 1,2 giây tải và bằng giới hạn in-flight) để tải bình thường 8 request/s còn khoảng dự phòng, đồng thời hạn chế tenant ồn chiếm tải. Thử 7 request/s bảo vệ được shop trong fairness, nhưng baseline chỉ còn **78,1% thành công**, nên không giữ cấu hình này. [Thử bucket](../results/steps/bucket/fairness.json), [baseline khi giới hạn quá thấp](../results/steps/admission-initial/baseline.json).

Giới hạn **12 in-flight**, tương ứng hai nhóm 6 slot, để chặn trước khi hàng đợi kéo dài. Bucket có khóa, nạp lại theo thời gian monotonic và chỉ trừ token khi cho qua; shedding dùng số in-flight do gateway cung cấp.

**C2.** So sánh good rate và p95 TTFT (ms):

| Cấu hình | Shop good | Shop p95 | Noisy good | Noisy p95 |
|---|---:|---:|---:|---:|
| Khởi đầu | 11.1% | 9441.3 | 6.6% | 9404.4 |
| Bucket và shedding | 97.2% | 408.0 | 34.8% | 444.2 |

Từ chối sớm bằng 429 ở bucket hoặc 503 khi đầy giúp dành slot cho request có thể đạt SLO. Bản khởi đầu nhận quá nhiều việc, dù trả 200 vẫn phải chờ nhiều giây. Sau thay đổi, shop vượt mức good rate 90% của đề. [Trước](../results/before/fairness.json), [sau](../results/fairness.json).

**C3.** Với ba replica, ba bucket trong RAM có thể cho cùng tenant dùng gần ba lần giới hạn và mất trạng thái khi restart. Bản production cần trạng thái chung, chẳng hạn Redis với Lua để nạp và trừ nguyên tử. Với LLM, cần tính theo token đầu vào/đầu ra thay vì coi mọi request có cùng chi phí.

## Phần D: Capacity, đầu gối, Little's law

**D1.** Theo mốc đầu tiên good rate dưới 99% của harness, bản trước là **20 request/s**, bản sau là **16 request/s**. Shedding khiến mốc này đến sớm hơn vì có từ chối sớm, nhưng giữ goodput khi quá tải:

| Offered (req/s) | Goodput trước | Goodput sau |
|---:|---:|---:|
| 4 | 3.5 | 3.5 |
| 8 | 6.33 | 6.33 |
| 12 | 11.83 | 11.83 |
| 16 | 17.5 | 17.0 |
| 20 | 9.83 | 16.5 |
| 24 | 10.5 | 17.0 |
| 28 | 3.33 | 17.33 |

Ở 28 request/s, p95 TTFT giảm từ **4.796,3 xuống 494,1 ms**; goodput **17,33 request/s**, bằng **100%** mức cao nhất, vượt yêu cầu 80%. Khi quá capacity, bài làm chấp nhận từ chối một phần để các request còn lại đúng hạn. [Ramp trước](../results/before/ramp.csv), [ramp sau](../results/ramp.csv), [tổng hợp](../results/ramp_meta.json).

**D2.** Thời gian lưu trung bình ở [baseline tải nhẹ](../results/before/baseline.requests.jsonl) là **W ≈ 0,378 s**. Với 6 slot, λ tối đa ≈ 6 / 0,378 = **15,9 request/s**; kiểm Little tại 16 request/s cho L ≈ 16 × 0,378 = **6,05**, sát 6 slot. Max goodput đo được là **17,33 request/s**. Bậc tải chỉ kéo dài 6 giây và đếm cả request hoàn tất sau lúc ngừng phát tải, nên số này cao hơn ước lượng thông lượng ổn định.

**D3.** Công suất lý thuyết cần ít nhất làm tròn lên (60 / 15,9) = **4 provider**. Chọn **5 cặp gateway/provider** để có khoảng dự phòng: mỗi cặp nhận 12 request/s, L ≈ 12 × 0,378 = **4,54**, dưới 6 slot và dưới giới hạn 12 in-flight của gateway. Giả định chia tải đều, cùng độ dài 32 token đầu ra, provider hoạt động bình thường; quota provider và giới hạn tenant phải được cấp tương ứng với tải 60 request/s.

## Phần E: Cảnh báo, runbook, postmortem

**E1.** Burn rate bằng tỉ lệ lỗi trong cửa sổ chia budget 1%. Rule chỉ bắn khi burn ở **cả hai cửa sổ đều lớn hơn ngưỡng**.

| Rule | Dài / ngắn | Burn | Budget trong cửa sổ dài |
|---|---|---:|---:|
| Page nhanh | 60 / 5 phút | 14,4 | 14,4 × 60 / 43.200 = 2% |
| Page chậm | 360 / 30 phút | 6 | 6 × 360 / 43.200 = 5% |
| Ticket | 4.320 / 360 phút | 1 | 1 × 4.320 / 43.200 = 10% |

Cửa sổ dài giảm nhiễu, cửa sổ ngắn xác nhận lỗi còn diễn ra. Đây là quy đổi theo thời gian; budget sự cố trong replay tính theo số request vì lưu lượng ngày/đêm khác nhau. [Luật cảnh báo](alerts.json).

| Sự cố | Kết quả | Phát hiện sau |
|---|---|---:|
| Fast burn | Page | 34 phút |
| Slow burn | Page | 273 phút |
| Chronic | Ticket | 2200 phút |
| Blip | Không cảnh báo | — |

Không có noise page; chronic chỉ tạo ticket và blip không đánh thức người trực. [Kết quả replay](../results/alerts.json).

**E2. Runbook cho page nhanh.**

1. Xác nhận rule page-fast và thời điểm bắt đầu. Xem success rate, good rate, p95 TTFT, amplification và fallback share theo model/tenant. Lọc log bằng `correlation_id`, `tenant`, `status`, `reason`, `model`, `attempts`, `ttft_ms` để phân biệt lỗi provider, tenant rate limit và shedding.
2. Nếu model chính trả nhiều 503/504, kiểm tra breaker và fallback đang hoạt động; bật fallback nếu chưa bật. Theo dõi chất lượng câu trả lời cùng tỉ lệ dùng model nhỏ, không tăng số retry đồng loạt.
3. Nếu gặp 429, giữ `retry-after`, giảm tải gửi tới provider. Nếu tenant ồn chiếm tải hoặc TTFT tăng, siết bucket tenant đó và giữ admission control để giảm hàng đợi.
4. Escalate cho SRE lead và bên phụ trách provider ngay nếu cả hai model đều lỗi; hoặc sau 10 phút giảm thiểu mà good rate chưa hồi phục. Ghi thời điểm, tenant/model bị ảnh hưởng và các thay đổi đã làm.
5. Đóng sự cố khi không còn page, cả hai cửa sổ burn đã hạ dưới ngưỡng và availability ≥ 99%, p95 TTFT ≤ 800 ms ổn định ít nhất 15 phút. Khôi phục giới hạn từng bước và theo dõi lại.

**E3. Postmortem — fast_burn.**

**Tóm tắt và tác động.** Replay có một giờ lỗi ở mức 25%, tiêu **4,66% budget 30 ngày** sau khi trừ lỗi nền. Page được phát sau **34 phút**. Tác động là khách hàng gặp request lỗi trong thời gian này; đây là số liệu replay, không phải một sự cố production.

| Mốc tương đối | Diễn biến |
|---|---|
| T+0 | Tỉ lệ lỗi tăng lên 25%. |
| T+34 phút | Page nhanh được phát. |
| T+60 phút | Replay kết thúc sự cố, tỉ lệ lỗi trở về mức nền. |

**Nguyên nhân giả định.** Provider chính suy giảm, làm lỗi upstream tăng. Cần đối chiếu log theo model và status để kiểm tra giả thuyết; replay chỉ mô tả tỉ lệ lỗi. Không quy trách nhiệm cho cá nhân.

**Điều làm tốt và cần cải thiện.** Cảnh báo bắt được sự cố nhanh và chậm, đồng thời loại được blip. Cần theo dõi budget theo request, phân biệt lỗi provider với tải tenant và kiểm tra fallback định kỳ.

| Việc tiếp theo | Phụ trách | Thời hạn đề xuất |
|---|---|---|
| Bổ sung dashboard theo tenant/model, attempts và budget | Nhóm SRE | 3 ngày |
| Kiểm tra định kỳ breaker, fallback và chất lượng model nhỏ | Nhóm backend | 1 tuần |

## Ghi chú dùng AI

Sử dụng Codex (OpenAI) hỗ trợ làm rõ yêu cầu, xây dựng và rà soát policy cùng luật cảnh báo, phân tích số đo và biên tập báo cáo. Việc kiểm chứng gồm chạy harness của lab, đối chiếu log với số tổng hợp, kiểm tra trạng thái breaker/bucket và các tiêu chí rubric. Các kết quả được giữ nguyên từ lần chạy thực tế.
