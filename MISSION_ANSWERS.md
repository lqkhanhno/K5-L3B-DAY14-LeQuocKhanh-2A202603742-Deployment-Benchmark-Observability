# Day 14 — Mission Answers

## Part 1 — Localhost vs Production

### Exercise 1.1 — Anti-patterns

1. `OPENAI_API_KEY` và `DATABASE_URL` chứa thông tin xác thực trực tiếp trong source. Nếu dùng giá trị thật, bất kỳ ai đọc được lịch sử Git đều có thể lấy chúng.
2. `DEBUG = True` và `MAX_TOKENS = 500` cố định trong code khiến việc cấu hình theo môi trường phải sửa source.
3. `print()` ghi cả câu hỏi, câu trả lời và giá trị API key. Nội dung nhạy cảm có thể đi vào hệ thống lưu log chung.
4. App chỉ lắng nghe `localhost:8000`. Container và cloud cần bind lên interface phù hợp và nhận cổng từ biến `PORT`.
5. Code bật `reload=True` kể cả khi chạy làm service. Tiến trình reloader phù hợp với phát triển local.
6. App chỉ có `/` và `/ask`. Load balancer thiếu tín hiệu riêng để nhận biết tiến trình còn sống hay đã sẵn sàng phục vụ.
7. App thiếu phần quản lý vòng đời và dọn kết nối khi tắt. Uvicorn vẫn có cơ chế shutdown mặc định.

Ví dụ trực tiếp ở [app develop](01-localhost-vs-production/develop/app.py#L15-L35) và [config production](01-localhost-vs-production/production/config.py#L20-L38). Bản develop đặt key cạnh code và in key ở handler. Bản production lấy key qua `os.getenv` và log độ dài câu hỏi trong [handler production](01-localhost-vs-production/production/app.py#L118-L131).

### Exercise 1.2–1.3 — Chạy và so sánh

`POST http://localhost:8000/ask?question=Hello` trên bản develop trả `HTTP/1.1 200 OK`. Body thu được:

```json
{"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

Bản production chạy với `ENVIRONMENT=staging`: `GET /health` → 200 (body xác nhận `environment=staging`), `GET /ready` → 200 (`{"ready":true}`), `POST /ask` với JSON `{"question":"Hello"}` → 200.

| Hạng mục | Develop | Production | Ý nghĩa |
| --- | --- | --- | --- |
| Config | Key, port và debug nằm trong source | `Settings` đọc biến môi trường | Cùng một artifact chạy được trên nhiều môi trường. |
| Health check | Có trang `/` | `/health` và `/ready` | Orchestrator kiểm tra tiến trình, còn load balancer chỉ định tuyến tới instance sẵn sàng. |
| Logging | `print()` gồm key và nội dung câu hỏi | Logging có mức độ và trường sự kiện | Dễ lọc theo sự kiện, giảm dữ liệu nhạy cảm trong log. Bản mẫu dùng format chuỗi nên có thể tạo JSON lỗi khi chèn message chứa dấu nháy. Part 6 dùng `json.dumps` để escape đúng. |
| Shutdown | Vòng đời mặc định của Uvicorn | Uvicorn và FastAPI lifespan | Có chỗ đóng kết nối sau khi các request đang chạy hoàn tất. |
| Network | `localhost:8000`, bật reload | `0.0.0.0`, cổng và reload theo config | Container có thể nhận kết nối từ bên ngoài. |

## Part 2 — Docker

### Exercise 2.1–2.3 — Dockerfile và kết quả build

1. Base image develop là `python:3.11`.
2. Working directory là `/app`.
3. Copy `requirements.txt` trước khi copy source để Docker reuse layer cài thư viện khi chỉ sửa mã ứng dụng.
4. `ENTRYPOINT` đặt chương trình chính. `CMD` cung cấp lệnh mặc định hoặc đối số mặc định cho `ENTRYPOINT` và có thể bị thay từ `docker run`.

Stage `builder` của bản advanced cài compiler, thư viện build và dependencies Python. Stage `runtime` bắt đầu từ `python:3.11-slim` mới, copy packages đã cài và source cần chạy, rồi chạy với user `appuser`. Các lớp compiler của builder và phần lớn công cụ hệ điều hành của base image đầy đủ được loại khỏi image cuối.

| Image | `docker image inspect .Size` (bytes) | MB thập phân |
| --- | ---: | ---: |
| `my-agent:develop` | 1.667.792.229 | 1.667,79 |
| `my-agent:advanced` | 239.815.454 | 239,82 |

Tính từ byte gốc, kích thước giảm **85,62%**. Lệnh `docker image ls my-agent` hiển thị lần lượt `1.67GB` và `240MB`.

Container develop được map lên cổng host 18002. `POST /ask?question=What%20is%20Docker%3F` trả `HTTP/1.1 200 OK` với câu trả lời về container đóng gói ứng dụng.

### Exercise 2.4 — Compose qua Nginx

```mermaid
flowchart LR
    client[Client] -->|HTTP 80| proxy[Nginx]
    proxy -->|agent:8000| agent[FastAPI agent]
    agent -. REDIS_URL .-> redis[Redis 6379]
    agent -. QDRANT_URL .-> qdrant[Qdrant 6333]
```

Bốn service dùng mạng Compose nội bộ. Agent đợi Redis và Qdrant healthy trước khi khởi động. Hai đường nét đứt thể hiện cấu hình kết nối. `/ask` mẫu gọi mock LLM, nên bài test này không thực hiện truy vấn vector hay đọc session.

| Lệnh qua Nginx | Kết quả quan sát |
| --- | --- |
| `GET http://127.0.0.1/health` | `200 OK`, `Server: nginx`, body có `"status":"ok"`. |
| `POST http://127.0.0.1/ask` với JSON `{"question":"Explain microservices"}` | `200 OK`, `Server: nginx`, có `answer` từ mock LLM. |

Thứ tự layer cũng áp dụng cho ví dụ Go. Nếu chỉ sửa `main.go`, Dockerfile deps-first giữ cache `go mod download`, còn source-first phải chạy lại layer đó. Multi-stage giữ binary đã build trong image runtime. `.dockerignore` bỏ môi trường ảo, cache, Git và file secret để giảm build context. Dữ liệu runtime có thể mount read-only bằng `-v ./data:/app/data:ro`. Dùng `docker compose logs` để lấy lỗi khởi động và `docker compose exec` để kiểm tra file hay kết nối trong container.

## Part 3 — Cloud Deployment

Agent Part 6 đã chạy trên [Render](https://day14-agent-m5u5.onrender.com). Bốn kiểm tra cloud CP6 thu được **200 / 200 / 401 / 200** theo thứ tự `/health`, `/ready`, `/ask` thiếu key và `/ask` có key đúng. Xem lệnh, cấu hình và ảnh trong [DEPLOYMENT.md](DEPLOYMENT.md).

### Exercise 3.1–3.2 — Railway và Render

| Điểm khác | `06-lab-complete/railway.toml` | `06-lab-complete/render.yaml` |
| --- | --- | --- |
| Phạm vi | Thiết lập build/deploy của service agent | Blueprint khai báo cả web service và Key Value |
| Build | Builder `DOCKERFILE` | Runtime `docker`, build từ `06-lab-complete` |
| Tín hiệu khởi động | `healthcheckPath = "/health"` | `healthCheckPath: /health` |
| Config và secrets | Gán biến vào service và tham chiếu Redis trong project | Sinh `AGENT_API_KEY` và lấy `REDIS_URL` từ `connectionString` của Key Value |
| Public URL | Tạo domain cho service agent sau khi upload | Web service có endpoint HTTPS theo cấu hình của Render |

Hai nền tảng cấp `PORT` khi chạy. Dockerfile truyền cổng đó vào Uvicorn. Cloud Run phù hợp khi cần CI/CD và tích hợp Secret Manager trong GCP. Khi chọn nền tảng cần đối chiếu giới hạn gói, truy cập mạng, cold start, quan sát vận hành và chi phí Redis. [Railway CLI](https://docs.railway.com/cli/up) · [Render Blueprint](https://render.com/docs/blueprint-spec)

### Exercise 3.3 — Cloud Run

1. `cloudbuild.yaml` cài dependencies và chạy pytest.
2. Docker build image, gắn hai tag `$COMMIT_SHA` và `latest`, rồi đẩy vào registry.
3. Bước deploy chạy `gcloud run deploy` với image gắn commit, cấu hình CPU/RAM, thời gian chờ, số replica và secret từ Secret Manager.
4. `service.yaml` mô tả một cách cấu hình service dạng khai báo, gồm cổng 8000, concurrency 80, liveness `/health` và startup probe `/ready`.
5. Bước test mẫu cần shell dừng khi pytest báo lỗi (`set -e` hoặc dùng `&&`). Dòng `echo` cuối có thể che exit code thất bại nếu dùng nguyên mẫu để triển khai.

## Part 4 — API Gateway

### Exercise 4.1 — API key

`verify_api_key` trong [bản develop](04-api-gateway/develop/app.py#L34-L53) đọc `X-API-Key` qua FastAPI Security. Thiếu hoặc sai key nhận 401. Có thể xoay key ở biến `AGENT_API_KEY`, redeploy service rồi cập nhật các client. Khi cần xoay key không gián đoạn, hỗ trợ hai key trong khoảng chuyển tiếp ngắn rồi thu hồi key cũ.

Trích từ hai lần chạy `curl -i`:

```http
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```

```http
HTTP/1.1 200 OK
content-type: application/json

{"question":"Hello","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

### Exercise 4.2–4.3 — JWT và rate limit

`POST /auth/token` xác thực tài khoản mẫu `student` và cấp JWT HS256 có `sub`, `role`, `iat` và `exp`. Client gửi `Authorization: Bearer <đã che>`. Server xác thực chữ ký, hạn token và role trước khi chọn limiter.

Bản mẫu lưu timestamp trong deque theo người dùng và loại request cũ ngoài cửa sổ trượt 60 giây. Student có 10 request/phút, admin có 100 request/phút. Admin đi qua limiter dành cho role admin đã xác thực. Miễn quota hoàn toàn sẽ cần một nhánh policy riêng dành cho role đó.

```http
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer
content-type: application/json

{"detail":"Authentication required. Include: Authorization: Bearer <token>"}
```

```http
HTTP/1.1 200 OK
content-type: application/json

{"question":"Explain JWT","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","usage":{"requests_remaining":9,"budget_remaining_usd":1.6e-05}}
```

```http
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
retry-after: 59
content-type: application/json

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

Request 1–10 nhận 200, request 11–20 nhận 429. API key phù hợp với client nội bộ đơn giản. JWT hữu ích khi cần thông tin người dùng, role và thời hạn. OAuth 2.0 dùng khi cần cấp quyền truy cập cho ứng dụng khác. Chọn quota theo chi phí tối đa mỗi request, burst hợp lệ và năng lực xử lý. Khi nghi ngờ lộ key, đối chiếu tăng trưởng traffic/chi phí theo định danh key, thu hồi và xoay key ngay.

### Exercise 4.4 — Cost guard

Với hạn mức **10 USD/tháng/user**, dùng Redis key `budget:<user_id>:<YYYY-MM UTC>`, lưu số tiền theo đơn vị nguyên, và đặt hạn tới đầu tháng sau. Trước khi gọi model, thao tác Lua đọc tổng và giữ chỗ chi phí tối đa trong cùng một lệnh. Nếu tổng cộng khoản giữ chỗ vượt hạn mức, trả 402. Sau lời gọi model, tính chi phí từ token input và output rồi hoàn phần giữ chỗ dư. Cách này giữ hạn mức nhất quán khi nhiều instance xử lý đồng thời. Part 6 dùng cùng nguyên tắc với ngân sách toàn dịch vụ theo ngày UTC.

Rate limit giới hạn lượng request trong một cửa sổ. Cost guard giới hạn tiền, kể cả khi chỉ có vài request nhưng prompt hoặc output dài.

## Part 5 — Scaling & Reliability

### Exercise 5.1–5.3 — Probe, SIGTERM và state

- `/health` cho biết process còn phản hồi. `/ready` cho biết instance có thể nhận request mới, gồm cả việc truy cập dependency Redis ở Part 6. Khi Redis mất kết nối, bỏ instance khỏi luồng traffic qua readiness 503 và tiếp tục giữ liveness 200.
- Bản develop trả 200 ở cả hai probe. Gửi SIGTERM khi `POST /ask?question=Long+task` đang chạy cho kết quả dưới đây.
- Mỗi replica có RAM riêng. Session gắn với RAM sẽ mất lượt trao đổi khi Nginx gửi request kế tiếp sang replica khác. Part 5 lưu history theo `session_id` trong Redis để cả cụm đọc cùng trạng thái. Part 6 cũng lưu rate limit và ngân sách trong Redis.

```text
INFO:     Shutting down
INFO:     127.0.0.1:57986 - "POST /ask?question=Long+task HTTP/1.1" 200 OK
INFO:     Waiting for application shutdown.
2026-11-26 14:23:36,938 INFO ✅ Shutdown complete
INFO:     Application shutdown complete.
```

Mã thoát của tiến trình mẫu là 0. Uvicorn đợi request hiện tại, sau đó gọi lifespan để dọn tài nguyên.

### Exercise 5.4–5.5 — Load balancing và session

Đã chạy Compose project `k5-day14-scaling` với 3 replica. Stack observability đang dùng cổng 8080 nên bài test này map Nginx vào cổng host 18080 qua một tệp Compose override tạm. Chạy logic gốc của `test_stateless.py` với URL tương ứng và bật UTF-8 cho terminal Windows.

```text
Request 1: [instance-1b0720]
Request 2: [instance-9355b9]
Request 3: [instance-1b0720]
Request 4: [instance-afad9b]
Request 5: [instance-9355b9]
Total requests: 5
Instances used: {'instance-9355b9', 'instance-1b0720', 'instance-afad9b'}
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

Nginx phân phối 5 lượt gọi qua 3 replica. Khi đọc history của cùng session, Redis trả đủ 5 câu hỏi và 5 câu trả lời. Sau khi kiểm tra, đã dừng Compose project.

## Part 6 — Production readiness

```bash
cd 06-lab-complete
python check_production_ready.py
```

Chạy script gốc trong WSL2, Python 3.11.18, Docker Engine 29.9.3 và Redis tạm do script khởi động. Trên Windows, kiểm tra `docker info` và `docker compose version` trong Ubuntu trước khi chạy script. Ảnh Docker đạt 273 MB theo đơn vị hiển thị của script. Request đang chạy còn trả 200 khi gửi SIGTERM. `docker stop` kết thúc với exit code 0 sau 0,8 giây.

```text
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
```

## AI log

| Yêu cầu gửi cho AI | Hỗ trợ nhận được | Cách sửa và kiểm tra đã thực hiện |
| --- | --- | --- |
| Đọc các tệp Markdown và hoàn thành Day 14 | Đối chiếu tài liệu K5 với code, xây agent với Redis, lập báo cáo và giải thích các câu hỏi. | Codex triển khai từ scaffold, đối chiếu từng hành vi với script chấm gốc và chạy request thật cho các phần thực hành. |
| Hoàn thành benchmark và observability | Đo hiệu năng, eval, bổ sung hai câu trả lời còn thiếu và cấu hình quality gate. | Codex lưu JSON/CSV từ các lệnh gốc và kiểm tra với golden dataset nguyên bản. Báo cáo ghi rõ các điều kiện đo. |
| Triển khai agent lên cloud | Chuẩn bị config, thử Railway rồi triển khai Render. | Người nộp đăng nhập hai nền tảng và cung cấp ảnh dashboard Render. Codex xác thực Blueprint, tạo service Render, chạy bốn request public và ghi kết quả thật vào `DEPLOYMENT.md`. |
| Hướng dẫn chạy lại và rà hồ sơ cá nhân | Giải thích cách đọc kết quả Swagger, chẩn đoán lỗi Docker trong WSL và đối chiếu các tệp nộp với checklist. | Người nộp tự gọi `POST /ask` trên Swagger và xác nhận HTTP 200. Codex sửa script hỗ trợ chạy cục bộ và chạy lại bài chấm gốc trong WSL2. |

Phần mã, nội dung trả lời và các phép đo trong lần chạy này có hỗ trợ của Codex. Bảng trên ghi lại các bước thực sự đã thực hiện.
