# Mã nguồn lõi DApp (`src/credit_audit/`)

Gói Python `credit_audit` cài đặt toàn bộ logic chấm điểm, mật mã cam kết trước, cây Merkle, giao tiếp Web3, lưu trữ DB và giao diện Streamlit.

| Tệp | Vai trò |
|---|---|
| `app.py` | Giao diện Streamlit 4 tab (*Cấu hình cam kết*, *Chấm điểm & Hồ sơ mới*, *Gom lô Merkle*, *Kiểm toán công khai*), đọc biến môi trường / `st.secrets` và bảo vệ nút ghi bằng `OPERATOR_PIN`. |
| `audit.css` | Bảng màu bạc hà/teal, bố cục responsive và định kiểu biểu đồ SHAP theo `DESIGN.md`. |
| `scoring.py` | Nạp trực tiếp `XGB.joblib` và `deployments/heloc_v2/`, kiểm tra SHA-256, chạy dự đoán + native TreeSHAP và tạo `V2ConfigSpec`. |
| `records.py` | Chuẩn hóa JSON canonical (`fixed8`, sắp xếp key, UTF-8 NFC) và tính hash bản ghi. |
| `precommit.py` | Tính `config_hash` ($h_{\text{cfg}}$), dựng cây Merkle SHA-256 phân tách miền (`0x00` lá, `0x01` nút trong), tạo và kiểm tra Merkle proof. |
| `chain.py` | Biên dịch `PreCommittedDecisionRegistry.vy`, ký giao dịch EIP-1559 trên Sepolia/Anvil và xác minh bản ghi lẻ / lô Merkle on-chain. |
| `storage.py` | Lớp lưu trữ kép `AuditStore` cho **Supabase Postgres** (`psycopg`, `prepare_threshold=None`) và fallback **SQLite** cục bộ với 3 bảng `configs`, `batches`, `decisions`. |
| `data.py` | Tải và chuẩn hóa bộ dữ liệu Taiwan Credit (`taiwan_uci350`) cho pipeline và benchmark. |
| `ml.py` | Tiện ích huấn luyện và tính SHAP tuyến tính cho nguyên mẫu kiểm thử cục bộ. |
