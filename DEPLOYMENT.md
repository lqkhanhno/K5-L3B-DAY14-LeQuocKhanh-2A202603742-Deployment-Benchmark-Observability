# Deployment Information — Day 14

## Triển khai cloud

**URL công khai** — [day14-agent-m5u5.onrender.com](https://day14-agent-m5u5.onrender.com)

**Nền tảng** — Render, Oregon. Web service `day14-agent` và Key Value `day14-redis` đều dùng gói Free. Render CLI xác thực Blueprint hợp lệ và tạo hai service theo cấu hình đó. Web service build Dockerfile trong `06-lab-complete/` từ commit `6307253` trên `main`. Key Value dùng Valkey 8 tương thích Redis và chỉ kết nối từ mạng riêng. Trạng thái deploy đã xác nhận là `live`. [Dashboard agent](https://dashboard.render.com/web/srv-dc3u6l6c6qcc73bukn60) · [Dashboard Key Value](https://dashboard.render.com/keyvalue/red-dc3u63d9el5s739lsf30)

Lần thử Railway tạo project và service Redis nhưng bị chặn triển khai với thông báo `Your workspace has been restricted`. Render là nền tảng được dùng để xác minh CP6.

## Cấu hình

| Biến | Cách đặt |
| --- | --- |
| `PORT` | Nền tảng cấp. Dockerfile dùng 8000 khi biến vắng mặt. |
| `ENVIRONMENT` | `production`. |
| `AGENT_API_KEY` | Khóa ngẫu nhiên được gán qua biến môi trường của web service. Khi tạo bằng Blueprint, Render sinh khóa qua `generateValue: true`. |
| `REDIS_URL` | Connection string nội bộ của `day14-redis`. |
| `RATE_LIMIT_PER_MINUTE` | `10` request/60 giây/API key. |
| `DAILY_BUDGET_USD` | `1` USD/ngày UTC, tính trên mock LLM. |

Blueprint mẫu khai báo web service Docker và Key Value. Khi tạo qua dashboard, chọn branch `main` và Blueprint Path `06-lab-complete/render.yaml`. [Render Blueprints](https://render.com/docs/infrastructure-as-code)

## Kiểm thử CP6

Đọc key ở dashboard vào biến `AGENT_API_KEY` trong terminal đang dùng và giữ giá trị khỏi Git, log và ảnh chụp.

```bash
BASE=https://day14-agent-m5u5.onrender.com
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' -d '{"question":"Hello"}'
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" \
  -d '{"question":"Hello"}'
```

| Trường hợp | Mã dự kiến | Mã đo từ URL công khai |
| --- | ---: | ---: |
| `GET /health` | 200 | 200 |
| `GET /ready` | 200 | 200 |
| `POST /ask` thiếu key | 401 | 401 |
| `POST /ask` có key đúng | 200 | 200 |

Đã kiểm từ URL công khai lúc **14:45:01 GMT+7 ngày 26/11/2026**. Các phép kiểm tương ứng qua Docker Compose local cũng trả **200 / 200 / 401 / 200**. Local trả **422** với key đúng và câu hỏi rỗng.

### Tự kiểm bằng Swagger

Trong [Swagger của agent](https://day14-agent-m5u5.onrender.com/docs), dùng **Try it out** rồi **Execute** để gọi `GET /health`, `GET /ready` và `POST /ask`. Với `/ask`, gửi JSON `{"question":"What is Docker?"}`. Lần gọi chưa xác thực trả 401. Bấm **Authorize** rồi nhập API key lấy từ **Environment** của service để kiểm tra lần gọi có xác thực.

Người nộp đã tự gọi `POST /ask` có xác thực qua Swagger và nhận **HTTP 200** cùng hai trường `question` và `answer`.

## Ảnh xác minh cloud

- [Dashboard Render](screenshots/dashboard.png) — `day14-agent` Deployed và `day14-redis` Available.
- [Service đang chạy](screenshots/running.png) — Swagger gọi `/health` trên domain công khai và nhận 200.
- [Kết quả kiểm thử](screenshots/test.png) — bốn mã HTTP ghi trực tiếp từ các lệnh curl trên URL công khai, trình bày lại thành bảng.
- [Swagger trả 200](screenshots/test-swagger-200.png) — kết quả tự kiểm tra `POST /ask` với câu hỏi về Docker.
