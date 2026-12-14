# Hướng dẫn Deploy Super Bells v2 lên Sepolia + Supabase + Hugging Face Spaces

## Bước 1 — Tạo bảng trên Supabase Postgres
1. Mở **Supabase Dashboard** → **SQL Editor**.
2. Dán toàn bộ nội dung tệp [db/schema_supabase.sql](../db/schema_supabase.sql) và bấm **Run** để tạo 3 bảng `configs`, `batches`, `decisions`.
3. Vào **Connect** (nút trên thanh công cụ) → chọn mục **Session pooler** (hỗ trợ IPv4 cho Hugging Face Spaces) và sao chép chuỗi `DATABASE_URL` dạng:
   ```text
   postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
   ```

## Bước 2 — Tạo ví Sepolia, nhận ETH testnet & Deploy Contract v2
1. Tạo ví mới (lưu thẳng vào `.env` cục bộ, **không commit**):
   ```powershell
   uv run python scripts/generate_sepolia_wallet.py --write-env
   ```
2. Sao chép địa chỉ ví in ra và nhận ~`0.05 ETH Sepolia` miễn phí từ faucet:
   - https://cloud.google.com/application/web3/faucet/ethereum/sepolia
   - https://www.alchemy.com/faucets/ethereum-sepolia
3. Kiểm tra preflight và deploy `PreCommittedDecisionRegistry.vy` + neo cấu hình XGBoost HELOC đầu tiên:
   ```powershell
   uv run python scripts/deploy_v2_sepolia.py --preflight
   uv run python scripts/deploy_v2_sepolia.py --output deployments/sepolia_v2.json
   ```
4. Commit tệp công khai `deployments/sepolia_v2.json` lên Git (tệp này chỉ chứa địa chỉ contract, ABI và tx hash — không chứa private key).

## Bước 3 — Deploy DApp lên Hugging Face Spaces (Miễn phí)
1. Tạo Space mới trên Hugging Face: chọn **SDK: Docker**, phần cứng **CPU Basic (Free: 2 vCPU, 16 GB RAM)**.
2. Trong Space → **Settings → Variables and secrets → New secret**, thêm 4 biến:
   - `DATABASE_URL`: chuỗi Session Pooler IPv4 của Supabase ở Bước 1.
   - `SEPOLIA_RPC_URL`: `https://ethereum-sepolia-rpc.publicnode.com` (hoặc URL Alchemy/Infura Sepolia).
   - `SEPOLIA_WRITER_KEY`: Private Key của ví writer đã cấp quyền trên Sepolia.
   - `OPERATOR_PIN`: Mã PIN tự chọn để bảo vệ các nút ghi on-chain trên giao diện công khai.
3. Đẩy code repo lên Hugging Face Space (hoặc kết nối GitHub repo). Space sẽ tự build `Dockerfile` và chạy tại cổng `7860`.
