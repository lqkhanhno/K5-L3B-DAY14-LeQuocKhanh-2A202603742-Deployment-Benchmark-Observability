# Benchmark & Observability Report — Day 14

**Họ tên và MSSV** — Lê Quốc Khánh · 2A202603742

**Ngày chạy** — 26/11/2026 (GMT+7)

**Môi trường** — Windows với Ubuntu trên WSL2, Python 3.11.18 cho benchmark develop, Intel Core i5-1035G1 (8 luồng), Docker Desktop chạy Linux với 8 CPU và 8,21 GB RAM. Các thử nghiệm dùng mock LLM.

## 1. SLO của agent

| SLI | SLO | Lý do |
| --- | --- | --- |
| p95 latency `/ask` | ≤ 500 ms | Giữ ít nhất 95% phản hồi thành công trong nửa giây ở tải mục tiêu của test. |
| Error rate `/ask` | ≤ 2% | Giới hạn số lần người dùng gặp lỗi. Error budget tương ứng là 2% số request trong cửa sổ đo. |
| Accuracy trên golden dataset | ≥ 85% | Sàn chất lượng cho CI. Lần sửa KB có tiêu chí nghiệm thu riêng là 100% và không regression. |

Ngưỡng load test develop lấy từ mặc định của `load_test.py`. Các alert trong stack production có ngưỡng và thời lượng riêng.

## 2. Benchmark hiệu năng

### 2.1 Concurrency vs latency

Agent v2 sau khi sửa KB. Mỗi dòng là một lượt 300 request, với `MOCK_SLOW_RATE=0.03` và `MOCK_ERROR_RATE=0.01`. Script tính percentile trên request HTTP 200 và tính error rate trên tổng số request. Kết quả lấy từ [reports/](reports/).

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [1](reports/load_v2_c1.json) | 4,37 | 200,1 | 236,9 | 1.679,2 | 1,00% | PASS |
| [10](reports/load_v2_c10.json) | 38,59 | 202,6 | 282,7 | 1.712,3 | 1,67% | PASS |
| [50](reports/load_v2_c50.json) | 42,87 | 388,3 | 3.493,1 | 5.158,8 | 1,33% | FAIL |
| [100](reports/load_v2_c100.json) | 33,44 | 1.991,4 | 6.637,2 | 8.397,1 | 0,33% | FAIL |

RPS tăng mạnh từ concurrency 1 lên 10, tăng ít ở 50 rồi giảm ở 100. Ở 50 và 100, p50 tăng cùng p95, cho thấy độ trễ lan ra nhiều request, vượt ảnh hưởng của vài mẫu mock chậm đơn lẻ. Client và agent đều chạy trên cùng máy lab, trong khi Docker đang thực hiện các tác vụ setup. Phép đo gộp chi phí của client, event loop và hệ điều hành nên chưa định vị được tài nguyên bão hòa.

### 2.2 Tail latency

Ba lượt riêng, cùng 300 request, concurrency 20, `MOCK_ERROR_RATE=0.01`. Khởi động lại agent giữa các lượt.

| `MOCK_SLOW_RATE` | Avg (ms) | p95 (ms) | p99 (ms) |
| ---: | ---: | ---: | ---: |
| [0](reports/load_v2_slow_0.json) | 207,2 | 275,3 | 317,0 |
| [0,03](reports/load_v2_slow_0.03.json) | 252,4 | 258,6 | 1.699,5 |
| [0,1](reports/load_v2_slow_0.1.json) | 322,9 | 1.689,7 | 1.715,1 |

Ở mức 3%, p99 nhảy từ 317,0 lên 1.699,5 ms, còn p95 vẫn thuộc nhóm request nhanh trong mẫu. Ở mức 10%, nhóm chậm đủ lớn để kéo cả p95 lên 1.689,7 ms dù trung bình chỉ 322,9 ms. Dùng p95 để đặt SLO chính, đồng thời theo dõi p99 để nhận ra các sự cố hiếm hơn.

### 2.3 Instrumentation

Trích `/metrics` ngay sau lần eval v2 đã sửa:

```text
http_requests_total{method="POST",route="/ask",status="200"} 23.0
agent_in_flight_requests 0.0
agent_question_length_chars_bucket{le="50.0"} 16.0
agent_question_length_chars_bucket{le="+Inf"} 23.0
```

Dòng đầu là counter, dòng thứ hai là gauge và hai dòng còn lại là bucket của histogram mới. Bucket 50 cho biết 16 trong 23 câu có độ dài tối đa 50 ký tự. Label `route` dùng route template, gộp URL không khớp vào `unmatched`. Nếu dùng URL thô, mỗi URL lạ có thể tạo thêm time series cho từng tổ hợp method và status, tiêu tốn bộ nhớ khi bị quét.

## 3. Benchmark chất lượng

Tất cả dùng cùng 23 câu và ngưỡng khớp keyword 60%. Tắt lỗi upstream ngẫu nhiên trong các lượt eval để so sánh kiến thức. Báo cáo gốc gồm [v1](reports/eval_v1.json), [v2 trước khi sửa](reports/eval_v2.json) và [v2 đã sửa](reports/eval_v2_fixed.json).

| Chỉ số | v1 | v2 trước khi sửa | v2 sau khi sửa |
| --- | ---: | ---: | ---: |
| Accuracy | 4,35% (1/23) | 91,30% (21/23) | 100% (23/23) |
| Avg tokens/câu | 56,5 | 108,8 | 112,9 |
| p95 (ms) | 193,2 | 243,3 | 245,8 |
| Tổng cost (USD) | 0,000396 | 0,000757 | 0,000784 |
| Cost/câu đúng (USD) | 0,00039615 | 0,00003607 | 0,00003407 |
| Quality gate của lượt chạy | FAIL (80%) | PASS (80%) | PASS (100%, 0 regression) |

| ID v2 sai ban đầu | Keyword còn thiếu | Thay đổi trong knowledge base |
| --- | --- | --- |
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm mục về JWT, chữ ký và thời hạn, kèm cách API key được xoay vòng. |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm mục về Kubernetes HPA với ba nguồn metric và ví dụ RPS hoặc số item trong queue. |

Retrieval đưa tài liệu vào prompt nên v2 dùng nhiều token hơn và có p95 cao hơn trong phép eval. Số câu đúng tăng từ 1 lên 23, làm chi phí trên mỗi câu đúng giảm gần 12 lần. Phép chấm keyword chỉ phản ánh phạm vi 23 câu này.

[Workflow quality gate](.github/workflows/eval.yml) đợi agent v2 trả health 200, rồi chạy `run_eval.py --min-accuracy 0.85`. Script thoát với mã 1 nếu accuracy dưới ngưỡng hoặc xuất hiện regression khi truyền `--baseline`. Chọn check `eval` làm required status check trên branch protection để áp dụng chặn merge.

Chạy thử v1 với `--min-accuracy 0.85 --baseline reports/eval_v2.json` cho **20 câu regression** và **exit code 1**, đúng hành vi cần có khi pipeline gặp bản chất lượng thấp.

## 4. Observability stack

### 4.1 Dashboard và tracing

- [Grafana dưới tải 30 user](screenshots/grafana-dashboard.png)
- [Jaeger — trace chậm](screenshots/jaeger-slow-trace.png)
- [Jaeger — trace lỗi và event exception](screenshots/jaeger-error-trace.png)
- [Prometheus — hai alert cùng firing](screenshots/prometheus-alert-firing.png)

Ảnh Golden Signals ghi **18,7 req/s**, **0,68% lỗi**, **p95 294,13 ms**, **5 in-flight** và **2 instance up**. Ở thời điểm lấy mẫu Prometheus tương ứng, avg là **235,41 ms**. Khoảng cách **58,72 ms** cho thấy phần cuối phân bố chậm hơn trung bình. Đường p99 trong ảnh ở gần 1,8 giây còn chỉ ra một nhóm nhỏ request chậm hơn nhiều.

Trong cửa sổ một phút cùng phép đo, Nginx phân phối khoảng **9,45** và **9,20 req/s** cho hai replica đang chạy. Hai tốc độ gần nhau. Input đạt **1.423,62 token/s**, output **738,20 token/s**. Prompt input gồm system prompt, câu hỏi và ngữ cảnh truy xuất, còn output chỉ gồm câu trả lời. `GET http://localhost:8080/metrics` trả **404** vì Nginx chặn route công khai này. Prometheus scrape trực tiếp từng agent trong mạng Compose.

### 4.2 Thí nghiệm và cảnh báo

`promtool test rules` trả `SUCCESS` với file test đi kèm. A và B được áp dụng cùng lúc, với 30 user, để kiểm tra hai cảnh báo đồng thời. Thời gian A, B và D tính từ lúc bắt đầu áp dụng thay đổi tới lần đầu API Prometheus báo `firing`, kiểm tra mỗi 2 giây. Thời gian C lấy từ thời điểm tạo lại container đến mẫu đầu tiên của series alert `firing`.

| # | Thay đổi | Alert ghi nhận | Thời gian đến `firing` | Panel và quan sát |
| --- | --- | --- | ---: | --- |
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 91,0 s | **Error rate**. Alert ghi nhận 18,69% lúc phát hiện. |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | 141,5 s | **Latency p95**. Alert ghi nhận 1,895 s. |
| C | `LLM_MODEL=mock-llm-large`, 10 user | `LLMCostBurnRateHigh` | 194 s | **Cost burn rate**. Mẫu API trong lúc alert firing là 5,23 USD/giờ. |
| D | `docker pause` một trong ba replica | `AgentInstanceDown` | 40,7 s | **Instances up**. Target vẫn nằm trong DNS nhưng scrape trả `up=0`. Đã unpause sau phép đo. |
| E | `AGENT_VERSION=v1`, 10 user | Không có alert firing | Theo dõi 133,3 s | **Phiên bản đang chạy** ghi hai replica v1. p95 là 198,71 ms và cost burn rate là 0,17 USD/giờ ở mẫu cuối. |

C dùng cửa sổ Prometheus mới để loại ảnh hưởng chi phí của lượt benchmark trước. Alert bắt đầu `pending` lúc 14:43:42,6 và có mẫu `firing` đầu tiên lúc 14:45:43 (GMT+7), sau hai phút duy trì quá ngưỡng. Ở D, Locust ghi nhận **7** lỗi HTTP 504 trên `/ask` khi Nginx chờ replica bị pause. Những lỗi phát sinh ở proxy cần được đo bằng metric của Nginx hoặc phép gọi từ bên ngoài.

Nếu deploy sai phiên bản làm accuracy giảm, chạy synthetic eval định kỳ trên agent live và một tập câu hỏi mẫu có đáp án xác nhận. Đo accuracy và regression theo phiên bản, đồng thời theo dõi tín hiệu phản hồi như tỷ lệ người dùng đánh giá câu trả lời sai.

### 4.3 Debug bằng trace

Trace chậm nhất tìm được trong log còn lưu của các replica baseline:

- `trace_id` — `c6b438b72af0d179deb24eba870ad2c4`
- Tổng thời gian `POST /ask` — **2.996,42 ms**.
- Span con `chat mock-llm-small` — **1.673,59 ms**, chiếm **55,85%** tổng thời gian. Timeline còn cho thấy khoảng chờ trước khi `agent.run` bắt đầu. Retrieval chỉ khoảng **19,1 ms**.

Log JSON tương ứng:

```json
{"ts":"2026-11-26T07:29:15.141586+00:00","level":"INFO","service":"observable-agent","instance":"cf59c1e7ee5f","event":"llm_call","trace_id":"c6b438b72af0d179deb24eba870ad2c4","span_id":"29d0404dde3a2c00","request_id":"636ac1c1514c","model":"mock-llm-small","agent_version":"v2","input_tokens":83,"output_tokens":44,"cost_usd":0.000039,"llm_ms":1673.4}
```

Trace lỗi `b69ece9383300c4720eb75ee24499bf0` có HTTP 503 và event `exception` trong span `chat mock-llm-small`. Event ghi `utils.mock_llm.LLMError` và thông báo 503 từ mock upstream. Log trùng `trace_id`:

```json
{"ts":"2026-11-26T07:27:14.633112+00:00","level":"INFO","service":"observable-agent","instance":"cf59c1e7ee5f","event":"llm_error","trace_id":"b69ece9383300c4720eb75ee24499bf0","span_id":"5cfaf1bd1d83ed4b","request_id":"39f7df99ecdc","error":"Upstream LLM error: 503 Service Unavailable (mock)"}
```

## 5. Benchmark scaling

Locust headless với 100 user, ramp-up 10 user/s, tổng thời lượng 2 phút cho mỗi cấu hình. Đợi Nginx và Prometheus thấy đúng số replica. Dùng dòng `POST /ask` từ hai tệp CSV. Locust tính latency trên các request đã ghi, gồm cả request lỗi.

Lệnh đo sau khi hệ thống đã chạy, thay `scale_1` bằng `scale_3` ở lượt ba replica. Cờ `--no-deps` giữ số replica đã đặt.

```bash
docker compose -p k5-day14-observability run --rm --no-deps locust \
  -f /mnt/locust/locustfile.py --host http://nginx \
  --headless -u 100 -r 10 -t 2m --csv /mnt/results/scale_1
```

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
| ---: | ---: | ---: | ---: | ---: | ---: |
| [1](benchmark-results/scale_1_stats.csv) | 52,13 | 220 | 1.700 | 2.500 | 73/6.233 (1,17%) |
| [3](benchmark-results/scale_3_stats.csv) | 58,43 | 200 | 680 | 1.700 | 64/6.968 (0,92%) |

Scale từ 1 lên 3 giảm p95 **60%** và tăng throughput `/ask` khoảng **12%**. p50 chỉ giảm 20 ms, còn p99 ở 3 replica vẫn 1.700 ms. Phân tán tải giảm thời gian xếp hàng, trong khi các lần mock LLM chậm vẫn còn. Số user và thời gian nghỉ của Locust cố định nên throughput không tăng theo số replica.

## 6. Kết luận

1. Cần xem p95 và p99 cùng nhau. Ở mức chậm 3%, p99 nhận ra vấn đề rõ hơn trung bình và p95.
2. Accuracy với cost/câu đúng giúp định lượng giá trị của retrieval. Eval trên cùng golden dataset bắt được regression mà metric vận hành hạ tầng có thể bỏ qua.
3. Metrics phát hiện khi có sự cố. Trace và log có cùng `trace_id` giúp xác định thời gian nằm ở retrieval, model hay tầng HTTP.

Khi triển khai thật, bổ sung metric và alert ở Nginx cho 502/504, synthetic probe từ bên ngoài, và scheduled eval gắn theo phiên bản. Giữ label có số lượng giá trị hữu hạn. Với lưu lượng lớn, sampling theo tail ưu tiên lỗi và request chậm để giảm lưu trữ mà vẫn giữ các trace có sức chẩn đoán. Mốc `for: 0s` dễ báo do spike ngắn, còn `for: 30m` trì hoãn sự cố kéo dài. Với instance serverless có thể scale về 0 và khó scrape ổn định, cân nhắc platform metrics hoặc ứng dụng xuất OTel metrics đến collector có vòng đời độc lập.
