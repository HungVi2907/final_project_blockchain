# Super Bells — Kiểm toán Giải thích Tín dụng với Cam kết trước trên Blockchain

**Nhóm 07 — Super Bells** (`IS355.R11.CTTT.2`, Khoa Hệ thống Thông tin, Trường ĐH Công nghệ Thông tin – ĐHQG-HCM)

Super Bells nghiên cứu hiện tượng *explanation shopping* dưới hiệu ứng Rashomon (`RQ1`) và độ nhạy tập nền SHAP (`RQ2`) trên 4 bộ dữ liệu tín dụng (**FICO HELOC**, **Statlog German Credit**, **Taiwan Credit Card Default**, **Give Me Some Credit**), đồng thời xây dựng và triển khai DApp kiểm toán cam kết trước (`RQ3`) kết hợp cây Merkle trên **Ethereum Sepolia**.

- **DApp công khai (Streamlit Community Cloud):** https://finalprojectblockchaingit-fp88wdgqkrr5ymgurbw8yg.streamlit.app/
- **Smart Contract (`PreCommittedDecisionRegistry.vy`, Vyper `0.4.3`) trên Sepolia:** [`0x6f6af3B13c1b0A33ac12Ab6E6Dba25737A831B78`](https://sepolia.etherscan.io/address/0x6f6af3B13c1b0A33ac12Ab6E6Dba25737A831B78) (`deployments/sepolia_v2.json`)
- **Báo cáo & Phân công:** [Báo cáo LNCS (`docs/scff27_report/SCFF27_SuperBells_Draft.pdf`)](docs/scff27_report/SCFF27_SuperBells_Draft.pdf) · [Phân công 6 thành viên](docs/scff27_report/TASK_ALLOCATION.md)

---

## 1. Kiến trúc & Tech Stack

| Lớp | Công nghệ sử dụng | Vai trò |
|---|---|---|
| **Smart Contract** | Vyper `0.4.3` (`PreCommittedDecisionRegistry.vy`) | Cam kết trước cấu hình (`register_config`), ghi lẻ (`register_record`), gom lô Merkle (`register_batch`) và xác minh on-chain |
| **Blockchain** | Ethereum Sepolia (`chain_id: 11155111`), Anvil `1.9.0` | Neo hash bất biến trên testnet công khai và benchmark gas `cancun` vs. `amsterdam` (EIP-8037) |
| **ML & XAI** | `XGBoost`, `scikit-learn`, `shap`, `TreeSHAP` | Chấm điểm rủi ro `Bad = 1` và tạo giải thích SHAP chuẩn hóa JSON canonical |
| **Lưu trữ Off-chain** | **Supabase Postgres** (`psycopg`) + fallback **SQLite** | Lưu `configs`, `batches`, `decisions` và `merkle_proof` |
| **Giao diện DApp** | **Streamlit Community Cloud** (`src/credit_audit/app.py`) | 4 tab: Cấu hình cam kết, Chấm điểm & Hồ sơ mới (3 cách nhập 43 đặc trưng), Gom lô Merkle, Kiểm toán công khai |

---

## 2. Cài đặt & Chạy thử cục bộ

Từ bản clone mới (yêu cầu Python `>=3.10,<3.13` và `uv`):

```powershell
uv sync --locked
Copy-Item .env.example .env
uv run streamlit run src/credit_audit/app.py --server.address 127.0.0.1
```

- Khi chưa cấu hình `DATABASE_URL` trong `.env`, DApp tự động dùng SQLite cục bộ (`artifacts/audit_v2.sqlite3`).
- Chấm điểm **XGBoost + TreeSHAP** và **Kiểm toán công khai** mở tự do; các nút ghi lên Sepolia được bảo vệ bởi `OPERATOR_PIN`.

Chạy bộ kiểm thử tự động:

```powershell
uv run python -m pytest -q
```

---

## 3. Triển khai Sepolia & Tái lập Thực nghiệm

- **Khởi tạo bảng Supabase:** chạy [db/schema_supabase.sql](db/schema_supabase.sql) trong Supabase SQL Editor.
- **Tạo ví & deploy contract lên Sepolia:**
  ```powershell
  uv run python scripts/generate_sepolia_wallet.py --write-env
  uv run python scripts/deploy_v2_sepolia.py --preflight
  uv run python scripts/deploy_v2_sepolia.py
  ```
- **Hướng dẫn deploy chi tiết:** xem [docs/DEPLOY_HF_SUPABASE_SEPOLIA.md](docs/DEPLOY_HF_SUPABASE_SEPOLIA.md).
- **Tái lập toàn bộ thực nghiệm (`E1–E8`):** xem lệnh từng giai đoạn tại [results/README.md](results/README.md) và bảng tổng hợp dự đoán 4 dataset tại [final_prediction_results/README.md](final_prediction_results/README.md).

---

## 4. Cấu trúc Thư mục

- [contracts/](contracts/README.md) — Hợp đồng Vyper `PreCommittedDecisionRegistry.vy`.
- [src/credit_audit/](src/credit_audit/README.md) — Mã nguồn DApp (`app.py`, `scoring.py`, `precommit.py`, `chain.py`, `storage.py`, `records.py`).
- [deployments/](deployments/README.md) — Manifest Sepolia công khai và dữ liệu HELOC runtime.
- [db/](db/README.md) — Lược đồ Postgres cho Supabase.
- [scripts/](scripts/README.md) — Scripts triển khai, benchmark, thực nghiệm `E1–E8` và runner Modal (`modal_run_e8.py`).
- [results/](results/README.md) — Toàn bộ kết quả thực nghiệm đã khóa (`E1–E8`).
- [final_prediction_results/](final_prediction_results/README.md) — Benchmark dự đoán chốt cho 4 bộ dữ liệu × 3 họ mô hình.
- [docs/scff27_report/](docs/scff27_report/README.md) — Mã nguồn LaTeX, hình vẽ và PDF báo cáo cuối kỳ.
