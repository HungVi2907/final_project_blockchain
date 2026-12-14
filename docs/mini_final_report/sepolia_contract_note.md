# Ghi chú Smart Contract Sepolia cho Báo cáo

## 1. Địa chỉ Sepolia chính thức cho DApp & Báo cáo (`PreCommittedDecisionRegistry.vy`)

- **Network:** Ethereum Sepolia (`chain_id: 11155111`)
- **Contract (`PreCommittedDecisionRegistry.vy`, Vyper `0.4.3`):** `0x6f6af3B13c1b0A33ac12Ab6E6Dba25737A831B78`
- **Etherscan:** https://sepolia.etherscan.io/address/0x6f6af3B13c1b0A33ac12Ab6E6Dba25737A831B78
- **Runtime Bytecode SHA-256:** `f1aa4b994af2f0dd0c00a586cdaf5ba772206188027bd9c23ea47086c6561eb6`
- **Manifest trong repo:** `deployments/sepolia_v2.json`

### Cấu hình mô hình & XAI đã cam kết trước (`register_config`)
- **Mô hình:** FICO HELOC `XGBoost` (`heloc-standard-v1-xgb-2338`, `XGB.joblib` SHA-256 `301e7b873bedf8e4f932f72a04d2c2f40bfbdb9ae5347b8dfc7d1d26297bc5fd`)
- **Explainer:** `xgboost_native_treeshap_tree_path_dependent` · `shap_seed = 2338` · `top_k = 4`
- **Tập nền SHAP:** `deployments/heloc_v2/xai_background.csv` (100 dòng, SHA-256 `05c8f531a2522929557f257bc0f9a8022c91ecbf3431bdbc75124baab2ad813f`)
- **`config_id` (on-chain):** `f0b119a55bbd3e6c05ab1223a17079f39eb225a5dbb5f1a4ce4b1d0581df5c84`
- **`config_hash` ($h_{\text{cfg}}$, on-chain):** `616394ae8b40857f724f136e2686daf6a21f194a32ca3d88f7abaf160b1cf1cd`

### Các giao dịch khởi tạo trên Sepolia
| Thao tác | Tx Hash | Block | Gas sử dụng |
| --- | --- | ---: | ---: |
| `deploy` | `0xe889aac5da2817ccc2670e9f4617d2293e15c99309d40525c5944ddf7e7d8ecc` | `12336765` | `6,025,894` |
| `register_config` | `0x42e0b19b6dd6c828641a2895df24c3364d4148410d6f90423c6ec65bff164f27` | `12336766` | — |

---

## 2. Phạm vi kiểm chứng từ địa chỉ Sepolia mới

- **Kiểm chứng được trực tiếp on-chain:**
  - Contract thật trên Sepolia và runtime bytecode khớp với `contracts/PreCommittedDecisionRegistry.vy`.
  - Cam kết trước cấu hình (`get_config(config_id)` trả về đúng `config_hash` và `exists = True`).
  - Các bản ghi đơn lẻ (`register_record` / `verify_record`) và lô cây Merkle (`register_batch` / `verify_batch_root`), cùng thông tin gas/block/confirmations.
  - Khi dùng trên DApp (Streamlit Community Cloud + Supabase Postgres): kiểm chứng đầy đủ 3 trạng thái `VERIFIED` / `MISMATCH` / `NOT_FOUND` cho cả ghi lẻ lẫn Merkle proof.
- **Không kiểm chứng chỉ từ địa chỉ contract:**
  - Độ chính xác của mô hình ML, tính đúng toán học của TreeSHAP và các thí nghiệm Rashomon / nhiều dataset (được chứng minh bằng bộ kết quả thực nghiệm trong `results/`).

---

## 3. Cấu hình DApp (Streamlit Community Cloud + Supabase + Sepolia)

- **Main file:** `src/credit_audit/app.py` (đọc manifest mặc định `deployments/sepolia_v2.json`).
- **Secrets (trên Streamlit Cloud hoặc `.env` cục bộ):**
  ```toml
  DATABASE_URL = "postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres"
  SEPOLIA_RPC_URL = "https://ethereum-sepolia-rpc.publicnode.com"
  SEPOLIA_WRITER_KEY = "<sepolia-writer-private-key>"
  OPERATOR_PIN = "<operator-pin>"
  ```

---

## 4. Phụ lục lịch sử: Địa chỉ thực nghiệm đối chiếu ban đầu (`DecisionRegistry.vy` — `T5-02` / `T6`)

Các địa chỉ dưới đây thuộc hợp đồng bản đầu `DecisionRegistry.vy` (không có `register_config` và Merkle batching), chỉ dùng để đối chiếu số liệu gas lịch sử (`351,367 gas` cho `register_record` trong `T5-02` / `T6`, lưu tại `artifacts/blockchain_evidence_2026-12-10/t6-sepolia/` và `docs/references/blockchain_evidence_2026-12-10/T6/`):

- `changed-1` (khuyên dùng nếu trích dẫn lại `T6`): `0x744c58be88BA4f842E30D40C280486480a0990Bb` (`deploy` `0x2942fac2500b514cc37c39f6eaa14c563e6bbdbc536a6ebc77ee8c2a8880f2d7`, `register_record` `0x179f31ecc8cdd32d1e897f8c73f2d9ff24a0d89dd36646e0c6e57387948cbc24`, gas `351,367`)
- `changed-2`: `0x3d68f5E792C74FA1E7CCdE88242136c4F13aC548`
- `changed-3`: `0x9c0531779c6277626Df6742438B6242aE8E62997`
- `clean-1`: `0x4C92Ce106D2137504fA364057e74F7bD57F65A5B`
- `clean-2`: `0x7aB8A5D53C7db28edF963aFc69904dBb59C85895`
- `clean-3`: `0xf5ed623D4582B7aF9BEe71AaDd38Ac519ED21454`
