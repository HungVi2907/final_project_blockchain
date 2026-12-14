# Tài nguyên Triển khai (`deployments/`)

Thư mục chứa manifest mạng công khai và tập dữ liệu runtime gọn nhẹ được theo dõi trên Git để phục vụ Streamlit Community Cloud và Docker.

| Đường dẫn | Vai trò |
|---|---|
| `sepolia_v2.json` | Manifest triển khai công khai `PreCommittedDecisionRegistry.vy` trên Ethereum Sepolia (`0x6f6af3B13c1b0A33ac12Ab6E6Dba25737A831B78`, ABI, `runtime_bytecode_sha256`, `initial_config_id`, `initial_config_hash` và tx hash). Không chứa private key. |
| `heloc_v2/xai_background.csv` | Tập nền SHAP cố định 100 dòng của FICO HELOC (SHA-256 `05c8f531...`). |
| `heloc_v2/test.csv` | Tập kiểm tra FICO HELOC 1.168 dòng (SHA-256 `eb4bb0db...`) dùng làm khung chọn mẫu trên giao diện DApp. |
