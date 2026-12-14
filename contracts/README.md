# Smart Contracts (`contracts/`)

Thư mục chứa hợp đồng thông minh Vyper chính thức của hệ thống Super Bells.

| Tệp | Vai trò |
|---|---|
| `PreCommittedDecisionRegistry.vy` | Hợp đồng Vyper `0.4.3` quản lý quyền ghi (`admin`/`writers`), cam kết trước cấu hình (`register_config`), ghi lẻ bản ghi (`register_record`), gom lô cây Merkle (`register_batch`) và các hàm xác minh on-chain (`get_config`, `get_record`, `get_batch`, `verify_record`, `verify_batch_root`). |

- **Triển khai chính thức trên Ethereum Sepolia (`chain_id: 11155111`):** `0x6f6af3B13c1b0A33ac12Ab6E6Dba25737A831B78` (chi tiết ABI và giao dịch xem tại `deployments/sepolia_v2.json`).
