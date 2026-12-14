# Ghi chú Smart Contract Sepolia cho Báo cáo

## 1. Địa chỉ Sepolia khuyên dùng cho báo cáo (`changed-1`)

- **Network:** Ethereum Sepolia (`chain_id: 11155111`)
- **Contract (`DecisionRegistry.vy`):** `0x744c58be88BA4f842E30D40C280486480a0990Bb`
- **Decision ID gốc:** `e5117da3d4343247cbfc4dd66fc56166cf15cb8ce635a6f63cc64a6062d4288e`
- **`record_hash` (on-chain):** `b89f8c381a10583fc92aef3aa92eaa540fd1c1e521cb6b5b37491dc8f6ce9312`
- **`model_version_hash` (on-chain):** `6d76899c5f889a63d6363e755e070ad5ab884d78c74e6f8bdfafc2811b2cafde`

### 3 giao dịch on-chain (`transactions.jsonl`)
| Thao tác | Tx Hash | Block | Gas sử dụng | Độ trễ |
| --- | --- | ---: | ---: | ---: |
| `deploy` | `0x2942fac2500b514cc37c39f6eaa14c563e6bbdbc536a6ebc77ee8c2a8880f2d7` | `12307772` | `2,895,265` | `13.88s` |
| `grant_writer` | `0xc2a47d195cd691d8f7d41b0c76ae092524d6b1146966b9dba82627b67190a70f` | `12307773` | `129,223` | `7.75s` |
| `register_record` | `0x179f31ecc8cdd32d1e897f8c73f2d9ff24a0d89dd36646e0c6e57387948cbc24` | `12307774` | `351,367` | `8.94s` |

### 3 trạng thái kiểm toán đã kiểm chứng (kèm ảnh dashboard & SQLite)
- `decision_record.json` → `VERIFIED`
- `changed.json` → `MISMATCH`
- `unregistered.json` (và `missing.sqlite3`) → `NOT_FOUND`

### Thư mục bằng chứng
- `artifacts/blockchain_evidence_2026-12-10/t6-sepolia/changed-1/`
- Bản tham chiếu: `docs/references/blockchain_evidence_2026-12-10/T6/changed-1/`

---

## 2. Danh sách đủ 6 địa chỉ T6 Sepolia (tham chiếu nhanh)

- `changed-1`: `0x744c58be88BA4f842E30D40C280486480a0990Bb` (đủ 3 trạng thái)
- `changed-2`: `0x3d68f5E792C74FA1E7CCdE88242136c4F13aC548` (đủ 3 trạng thái)
- `changed-3`: `0x9c0531779c6277626Df6742438B6242aE8E62997` (đủ 3 trạng thái + `dashboard-diagnostic.png`)
- `clean-1`: `0x4C92Ce106D2137504fA364057e74F7bD57F65A5B` (chỉ `VERIFIED`)
- `clean-2`: `0x7aB8A5D53C7db28edF963aFc69904dBb59C85895` (chỉ `VERIFIED`)
- `clean-3`: `0xf5ed623D4582B7aF9BEe71AaDd38Ac519ED21454` (chỉ `VERIFIED`)

---

## 3. Phạm vi kiểm chứng khi đưa địa chỉ này vào báo cáo

- **Kiểm chứng được từ địa chỉ Sepolia:**
  - Contract thật trên Sepolia và runtime bytecode khớp với `DecisionRegistry.vy`.
  - Phân quyền (`admin` / `writers`), 3 giao dịch (`deploy`, `grant_writer`, `register_record`), event `RecordRegistered`, cùng thông tin gas/block/confirmations.
  - Khi kèm `decision_record.json` / dashboard: kiểm chứng được tính toàn vẹn và đầy đủ cấu trúc bản ghi XAI (43 đặc trưng SHAP, các trạng thái `VERIFIED` / `MISMATCH` / `NOT_FOUND`).
- **Không kiểm chứng chỉ từ địa chỉ contract:**
  - Độ chính xác của mô hình ML, tính đúng toán học của SHAP và các thí nghiệm Rashomon / nhiều dataset (các phần này được chứng minh riêng bằng kết quả thực nghiệm offline).

---

## 4. Cách cấu hình Dashboard để demo kiểm toán Sepolia

Đặt 2 biến môi trường sau trong `.env`:

```env
SEPOLIA_AUDIT_MANIFEST=artifacts/blockchain_evidence_2026-12-10/t6-sepolia/changed-1/deployment.json
SEPOLIA_AUDIT_RPC_URL=<https-sepolia-rpc>
```

Sau đó mở dashboard ở chế độ **Nạp JSON để kiểm toán · Sepolia** và nạp lần lượt `decision_record.json`, `changed.json`, `unregistered.json` để minh họa đủ 3 trạng thái.
