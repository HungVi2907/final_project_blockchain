# Kết quả kiểm toán blockchain ngày 10/12/2026

Gói này bổ sung dữ liệu từng lượt cho T1‑02, T5‑01, T5‑02 và T6. Luồng tích hợp dùng mô hình Logistic Regression HELOC đã chốt, fold K05N01/5. Dự đoán và giải thích nằm trong bản ghi ngoài chuỗi, còn registry lưu ID và hai mã băm. [Kế hoạch kiểm thử tuần 4](../../../tmp/pdfs/week5/week4.txt)

## T1‑02 · B0, B1 và B2 trên Anvil

Năm nhóm, mỗi nhóm 40 vị trí test lấy không hoàn lại trong nhóm, tạo **200 cam kết** cho **184 hồ sơ phân biệt** và **1.200 lượt xác minh**. Mỗi nhánh có 200 lượt bản gốc và 200 lượt bản sửa. Kịch bản chỉnh xác suất rồi tính lại mã băm cục bộ của B1. Cam kết gốc của B2 giữ nguyên.

| Nhánh | Phát hiện bản sửa | Cảnh báo sai trên bản gốc | Bao phủ xác minh |
| --- | ---: | ---: | ---: |
| B0 · SQLite | 0/200 | 0/200 | 400/400 |
| B1 · SQLite và hash cùng kho | 0/200 | 0/200 | 400/400 |
| B2 · SQLite và cam kết Anvil | 200/200 | 0/200 | 400/400 |

Mức tăng phát hiện B2 so với mỗi đối chứng là **100 điểm phần trăm** tại cả năm seed. Khoảng t ghép cặp 95% theo nhóm là [100, 100] điểm phần trăm do độ lệch chuẩn của năm chênh lệch bằng 0. Khoảng này có độ rộng bằng 0 trong phép thử đã định. Mọi nhóm lấy mẫu từ cùng một fold và chia sẻ một số hồ sơ, nên phạm vi kết luận là kịch bản sửa đổi và tập hồ sơ đã đo. [Bảng tổng hợp và kết quả từng seed](T1-02/summary.json)

Mỗi thư mục seed trong `T1-02/` có `trials.csv`, `registrations.csv` và `summary.json`. Để tính lại bảng ghép cặp từ năm thư mục, dùng runner sau từ thư mục gốc.

```bash
uv run --locked python scripts/heloc_e3.py aggregate \
  --input docs/references/blockchain_evidence_2026-12-10/T1-02 \
  --output artifacts/t1-02-aggregate-rerun.json
```

## T5‑01 · Gas theo quy mô registry trên Anvil

Đã đo **90 giao dịch** với cùng Vyper 0.4.3 trên Anvil. Mỗi ô có 10 giao dịch và snapshot được phục hồi giữa các lượt.

| Quy mô registry | Đăng ký | Cấp quyền | Thu hồi quyền |
| ---: | ---: | ---: | ---: |
| 1 | 93.507 | 47.303 | 25.381 |
| 10 | 93.501 | 47.303 | 25.381 |
| 100 | 93.507 | 47.303 | 25.381 |

Các số trong bảng là gas trung vị, tính từ biên nhận. Cả ba mức đăng ký nằm trong khoảng 90.000–105.000 gas. Phép đo lưu calldata 100 byte cho đăng ký, 36 byte cho cấp và thu hồi quyền, kèm trạng thái slot, mã giao dịch, gas và phí thực trả trên Anvil. Hai lượt đo cho cùng các thống kê gas. [Biên nhận đo Anvil](T5-01_anvil.json)

Mẫu đo gồm 90 biên nhận thành công. Ngoài mẫu có 3 lần triển khai, 222 giao dịch chuẩn bị quần thể và 18 giao dịch xoay tài khoản ở quy mô 1 để thu hồi các quyền đang hoạt động. Runner đọc trạng thái trước và sau từng lần ghi, rồi đọc calldata của giao dịch trước khi phục hồi snapshot.

## T5‑02 · Hai đợt đo trên Sepolia

Đợt một ngày 27/11 và đợt hai ngày 10/12 có **45 giao dịch mỗi đợt**, 15 cho mỗi thao tác. Hai đợt dùng cùng registry, hai ví testnet, RPC PublicNode, giới hạn phí và phí ưu tiên 1 gwei. Cả **90/90** giao dịch trong mẫu đo có biên nhận trong 120 giây.

| Thao tác | Trung vị đợt 1 (s) | Trung vị đợt 2 (s) | Trung vị gộp (s) | p95 gộp (s) | Gas trung vị |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cấp quyền | 5,24 | 5,75 | 5,69 | 13,52 | 129.223 |
| Đăng ký | 7,72 | 7,61 | 7,61 | 19,81 | 351.367 |
| Thu hồi quyền | 5,75 | 5,70 | 5,73 | 17,95 | 25.025 |

T5‑02 đạt ngưỡng thời gian đăng ký đã định. Gas đăng ký Sepolia cao khoảng 3,35 lần mức trần 105.000 dùng để lập kế hoạch. Tổng phí của 90 giao dịch trong mẫu là **0,015168294 ETH Sepolia**. Thời gian được tính từ khi gửi giao dịch đến biên nhận đầu tiên. [Tổng hợp hai đợt và tiêu chí đạt](T5-02/summary.json)

Lượt thử đầu của đợt hai dừng ở lần cấp quyền tiếp theo do hết gas. RPC ước tính 21.469 gas tại block writer còn quyền và 130.319 gas tại block writer đã bị thu hồi quyền. Runner được sửa để ước tính tại block của biên nhận trước. Nhật ký lượt thử dừng lưu riêng, gồm ba biên nhận thành công và một giao dịch revert. Phần đo hợp lệ khởi động lại với các điều kiện cũ, rồi tạm dừng sau 19 biên nhận khi một RPC backend chưa đọc được block vừa xác nhận. Tôi đối soát cả 19 biên nhận, kiểm tra nonce và trạng thái quyền, rồi tiếp tục đến đủ 45 lượt. Mốc block đầu của đợt hai được tái dựng từ block ngay trước biên nhận đo đầu tiên. [Đợt 1](T5-02/window-1/summary.json) · [Đợt 2](T5-02/window-2/summary.json) · [Nhật ký lượt thử dừng](T5-02/window-2-interrupted/transactions.jsonl) · [Trạng thái RPC khi dừng](T5-02/window-2/interruption.json)

Biên nhận được đọc lại qua RPC Tenderly trên cùng chain ID 11155111 và đối chiếu với nhật ký PublicNode về mã giao dịch, registry, block, trạng thái, gas và phí. [45 biên nhận đợt một](T5-02/window-1/receipts.jsonl) · [45 biên nhận đợt hai](T5-02/window-2/receipts.jsonl) · [4 biên nhận lượt thử dừng](T5-02/window-2-interrupted/receipts.jsonl)

## T6 · Kiểm thử đầu-cuối trên Sepolia

Đã triển khai **6 registry riêng** cho 6 vị trí test HELOC từ 0 đến 5. Mỗi lượt ghi nhận ba giao dịch thành công, gồm triển khai, cấp quyền và đăng ký. Cả **6/6 bản gốc** trả `VERIFIED`. Trong ba lượt kiểm tra đối chứng, **3/3 bản sửa** trả `MISMATCH` và **3/3 bản sao SQLite thiếu hồ sơ** trả `NOT_FOUND`. Các bản sao dùng cùng Decision ID với bản gốc và giữ nguyên hai cam kết trên chuỗi.

Dashboard được kiểm tra bằng trình duyệt trên cả sáu registry. Với bản gốc và bản sửa, mã giao dịch và gas hiển thị khớp biên nhận. Ca `NOT_FOUND` trên dashboard dùng tệp có ID chưa đăng ký, còn phép thử thiếu bản ghi SQLite dùng ID gốc trong runner. Hai luồng có bằng chứng riêng. [Bảng sáu lượt và mã giao dịch](T6/runs.csv)

Mỗi thư mục thử nghiệm trong `T6/` chứa manifest, biên nhận đăng ký, nhật ký ba giao dịch, kết quả verifier và kết quả dashboard. Gas đăng ký nằm trong khoảng **351.355–351.367**. Tổng phí của 18 giao dịch là **0,020255106 ETH Sepolia**. Ảnh dashboard cùng bản ghi JSON và SQLite được lưu cục bộ trong `artifacts/blockchain_evidence_2026-12-10/t6-sepolia/`. [Ví dụ manifest](T6/changed-1/deployment.json) · [Ví dụ biên nhận](T6/changed-1/receipt.json) · [Ví dụ ba trạng thái trên dashboard](T6/changed-1/dashboard_checks.json)
