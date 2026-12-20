# InsightFlow Intelligence

Ứng dụng BI có AI Copilot: hỏi bằng tiếng Việt hoặc tiếng Anh, Copilot lập kế hoạch dashboard, sinh SQL, chạy trên PostgreSQL rồi vẽ KPI, biểu đồ và bảng. Dữ liệu mẫu là danh mục chương trình TV (định dạng TMDB TV Shows).

[![CI](https://github.com/Tynab/insight-flow-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/Tynab/insight-flow-intelligence/actions/workflows/ci.yml)

## Tính năng

- **Dashboard tổng quan:** 4 KPI (tổng số chương trình, điểm trung bình, tổng lượt vote, số chương trình đang sản xuất) và 4 visual (thể loại, phát hành theo năm, chương trình nổi bật, quốc gia sản xuất).
- **AI Copilot:** mỗi câu hỏi tạo một dashboard mới gồm 3 đến 6 visual, kèm một đoạn nhận định dựa trên đúng số liệu vừa truy vấn.
- **Chế độ demo:** không có `OPENAI_API_KEY` thì Copilot dùng bộ lập kế hoạch có sẵn theo từ khoá (thể loại, quốc gia, năm), không gọi ra ngoài.
- **Kéo thả và đổi kích thước** từng visual, xem SQL đã chạy, xoá visual, quay về dashboard ban đầu.
- **SQL an toàn:** mọi câu SQL do AI viết đều phải qua bộ kiểm tra trước khi chạy (xem [Bảo mật truy vấn](#bảo-mật-truy-vấn)).

## Cấu trúc thư mục

```
insight-flow-intelligence/
├── insight-flow-intelligence-be/   # Backend FastAPI + PostgreSQL + OpenAI
│   ├── app/                        # API, Copilot, kiểm tra SQL, nạp dữ liệu
│   ├── sample-data/                # Bộ dữ liệu mẫu hư cấu và script sinh dữ liệu
│   └── tests/                      # pytest (unit + tích hợp PostgreSQL)
├── insight-flow-intelligence-fe/   # Frontend Next.js 16 + React 19 + ECharts
│   ├── app/  components/  lib/
│   └── tests/                      # Vitest
├── docker-compose.yml              # Chạy cả hệ thống
└── .github/workflows/ci.yml        # CI
```

## Chạy nhanh bằng Docker Compose

Cần Docker có Compose v2.

```bash
cp .env.example .env      # đặt POSTGRES_PASSWORD, điền OPENAI_API_KEY nếu muốn dùng OpenAI
docker compose up --build
```

Mật khẩu database chỉ nằm trong `.env` (không commit), nên phải tạo file này trước khi chạy.

- Giao diện: http://localhost:3000
- API và tài liệu Swagger: http://localhost:8000/docs
- Trạng thái: http://localhost:8000/health

Lần chạy đầu, backend tự tạo bảng và nạp dữ liệu từ thư mục CSV. Mặc định là bộ dữ liệu mẫu hư cấu (60 chương trình) trong `insight-flow-intelligence-be/sample-data/tvshows`. Để dùng dữ liệu thật, đặt `TVSHOWS_DATA_DIR` trong `.env` trỏ tới thư mục có đủ 11 file CSV dưới đây, rồi xoá volume cũ để nạp lại:

```bash
docker compose down --volumes && docker compose up --build
```

| File | Cột |
| --- | --- |
| `shows.csv` | show_id, name, number_of_seasons, number_of_episodes, adult, in_production, original_name, popularity, eposide_run_time, type_id, status_id |
| `show_votes.csv` | vote_count, vote_average, show_id |
| `air_dates.csv` | is_first, show_id, date |
| `genre_types.csv`, `genres.csv` | genre_type_id, genre_name / show_id, genre_type_id |
| `created_by_types.csv`, `created_by.csv` | created_by_type_id, created_by_name / show_id, created_by_type_id |
| `production_company_types.csv`, `production_companies.csv` | production_company_type_id, production_company_name / show_id, production_company_type_id |
| `production_country_types.csv`, `production_countries.csv` | production_country_type_id, production_country_name / show_id, production_country_type_id |

Tên cột `eposide_run_time` giữ nguyên lỗi chính tả của bộ dữ liệu gốc.

## Chạy từng phần khi phát triển

### Backend (Python 3.13)

```bash
cd insight-flow-intelligence-be
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # sửa thông tin PostgreSQL của bạn
uvicorn app.main:app --reload
```

### Frontend (Node.js 22)

```bash
cd insight-flow-intelligence-fe
npm ci
cp .env.example .env.local  # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

## Cấu hình

Backend đọc biến môi trường (hoặc file `.env`):

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `DATABASE_URL` | trống | Chuỗi kết nối PostgreSQL. Để trống thì dùng các biến `POSTGRES_*` bên dưới |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `localhost`, `5432`, `insightflow`, trống, `insightflow` | Thông tin kết nối khi không đặt `DATABASE_URL` (Docker Compose dùng cách này) |
| `DATA_DIR` | `/data/tvshows` | Thư mục chứa 11 file CSV |
| `OPENAI_API_KEY` | trống | Có khoá thì dùng OpenAI, trống thì chạy chế độ demo |
| `OPENAI_MODEL` | `gpt-5.6-sol` | Model dùng để lập kế hoạch và viết nhận định |
| `OPENAI_TIMEOUT_SECONDS` | `60` | Thời gian chờ tối đa mỗi lần gọi OpenAI |
| `FRONTEND_ORIGIN` | `http://localhost:3000` | Origin được phép gọi API (có thể nhiều, cách nhau bằng dấu phẩy) |
| `QUERY_TIMEOUT_MS` | `15000` | Giới hạn thời gian mỗi truy vấn |
| `MAX_QUERY_ROWS` | `500` | Số dòng tối đa mỗi truy vấn trả về |
| `MAX_ROW_BYTES` | `65536` | Kích thước tối đa của một dòng kết quả (tính theo JSON) |
| `QUERY_ROLE` | `insightflow_reader` | Role chỉ đọc dùng để chạy truy vấn, tự tạo nếu tài khoản có quyền tạo role. Để trống thì tắt |
| `DB_POOL_MAX_SIZE` | `10` | Số kết nối tối đa trong connection pool |
| `COPILOT_TIMEOUT_SECONDS` | `90` | Tổng thời gian cho một câu hỏi Copilot: lập kế hoạch, truy vấn và viết nhận định |
| `COPILOT_RATE_LIMIT_PER_MINUTE` | `10` | Số câu hỏi Copilot mỗi phút cho một địa chỉ IP (`0` là không giới hạn) |

Frontend chỉ cần `NEXT_PUBLIC_API_URL`. Biến này được gắn vào lúc build, nên đổi địa chỉ API thì cần build lại.

## API

| Method | Đường dẫn | Mô tả |
| --- | --- | --- |
| GET | `/health` | Trạng thái API, database và dữ liệu (`503` nếu database không kết nối được) |
| GET | `/api/meta` | Tên ứng dụng, model, chế độ Copilot (`openai` hoặc `demo`) |
| GET | `/api/dashboard/overview` | Dashboard tổng quan |
| POST | `/api/copilot/query` | `{"prompt": "..."}`, trả về dashboard mới. `422` khi không tạo được visual nào, `429` khi hỏi quá nhiều, `502` khi OpenAI không phản hồi hoặc hết thời gian |

## Bảo mật truy vấn

SQL do mô hình AI viết được coi là dữ liệu không tin cậy, nên có nhiều lớp chặn:

1. **Kiểm tra cú pháp** (`app/sql_guard.py`, dùng sqlglot): chỉ nhận đúng một câu `SELECT` hoặc `WITH ... SELECT`. Tên bảng được phân giải theo từng phạm vi như PostgreSQL, nên một CTE đặt trùng tên bảng hệ thống không che được bảng thật. Chỉ đọc được 11 bảng phân tích trong schema `public`. Chặn `INSERT/UPDATE/DELETE/DDL`, `SELECT INTO`, `FOR UPDATE/SHARE`, các hàm hệ thống như `pg_read_file`, `pg_sleep`, `set_config`, `lo_import`, `dblink`, các hàm có thể sinh dữ liệu khổng lồ như `repeat`, `lpad`, `generate_series`, và mọi hàm lạ không nằm trong danh sách cho phép.
2. **Role chỉ đọc:** truy vấn chạy bằng role `QUERY_ROLE`, role này chỉ có quyền `SELECT` trên 11 bảng. Dù một câu SQL lọt qua bước 1, nó cũng không đọc được bảng hệ thống, file hay mật khẩu.
3. **Giao dịch chỉ đọc và giới hạn tài nguyên:** transaction `READ ONLY`, `statement_timeout`, tối đa `MAX_QUERY_ROWS` dòng, mỗi dòng tối đa `MAX_ROW_BYTES`. Mọi giá trị được đổi sang JSON ngay trong database, nên một cột lạ (ví dụ `bytea`) không làm hỏng cả câu trả lời.
4. **Không lộ dữ liệu qua lỗi:** lỗi database chỉ được báo theo loại (cột không tồn tại, lỗi chuyển kiểu, quá thời gian...), không gửi nguyên văn về trình duyệt.
5. **Giới hạn gọi và thời gian:** mỗi IP chỉ được `COPILOT_RATE_LIMIT_PER_MINUTE` câu hỏi mỗi phút, mỗi câu hỏi có tổng thời gian `COPILOT_TIMEOUT_SECONDS`, các visual được truy vấn song song.

Docker Compose mặc định chỉ mở cổng cho chính máy đang chạy (`BIND_ADDRESS=127.0.0.1`).

## Kiểm thử

```bash
# Backend: test tích hợp cần một database PostgreSQL trống, sẽ bị xoá bảng và nạp lại
cd insight-flow-intelligence-be
TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/insightflow_test pytest
ruff check . && ruff format --check .

# Frontend
cd insight-flow-intelligence-fe
npm run lint && npm run typecheck && npm test && npm run build
```

Không đặt `TEST_DATABASE_URL` thì các test cần database được bỏ qua.

CI trên GitHub Actions chạy: lint và test backend với PostgreSQL thật, lint, kiểm tra kiểu, test và build frontend, `npm audit`, rồi dựng cả hệ thống bằng Docker Compose và gọi thử các API.

## Giới hạn hiện tại

- Chưa có đăng nhập hay phân quyền. Nếu mở ra mạng (`BIND_ADDRESS=0.0.0.0`) khi đang có `OPENAI_API_KEY`, nên đặt sau reverse proxy có xác thực, vì ai gọi được API cũng dùng được khoá đó.
- Giới hạn số lần gọi nằm trong bộ nhớ của từng tiến trình API. Chạy nhiều worker hoặc nhiều máy thì cần thêm giới hạn chung ở reverse proxy.
- Các nút Share, Notifications, Settings và các mục Explore, Datasets, Metrics ở thanh bên mới là giao diện, chưa có chức năng.
- Thay đổi bố cục dashboard chỉ lưu trong trình duyệt đến khi tải lại trang.
