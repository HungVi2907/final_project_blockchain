# Lược đồ Cơ sở Dữ liệu (`db/`)

Thư mục chứa DDL khởi tạo cơ sở dữ liệu off-chain trên **Supabase Postgres**.

| Tệp | Vai trò |
|---|---|
| `schema_supabase.sql` | Script SQL tạo 3 bảng `configs`, `batches`, `decisions` cùng các index tương ứng. Chạy 1 lần trong Supabase SQL Editor; kết nối từ DApp qua chuỗi Session Pooler IPv4 (`DATABASE_URL`). |
