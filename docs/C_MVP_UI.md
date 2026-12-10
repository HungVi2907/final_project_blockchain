# Super Bells · MVP kiểm toán trên Anvil

Dashboard xem ba hồ sơ FICO HELOC schema v2 người B đã bàn giao, đăng ký hai hash lên Anvil và xác minh theo Decision ID.

## Tạo hồ sơ XGBoost huấn luyện lại

Luồng này dùng `artifacts/heloc_standard_v1/` từ gói `SuperBells_HELOC_XAI_v1_Retrained.zip`. Tạo môi trường riêng đúng phiên bản trong gói (Python 3.10):

```powershell
uv venv tmp/xai_retrained_env --python 3.10
uv pip install --python tmp/xai_retrained_env/Scripts/python.exe -r artifacts/heloc_standard_v1/requirements.txt
```

Mở Anvil và triển khai registry như bên dưới. Trên dashboard chọn **FICO HELOC · Tạo hồ sơ XGBoost mới**, nhập `source_position` trong tập test, rồi bấm **Tạo dự đoán và giải thích**. Nút chạy mô hình XGBoost và TreeSHAP trong môi trường riêng, kiểm tra checksum và tính cộng được, tạo bản ghi schema v2. Sau đó bấm **Đăng ký trên Anvil**, sang tab **Xác minh** kiểm tra bản gốc và bản sao đã sửa.

Có thể đặt `HELOC_XGB_BUNDLE` trỏ đến thư mục gói đã giải nén và `HELOC_XGB_PYTHON` trỏ tới Python của môi trường đã cài phiên bản trong gói. Mỗi lần tạo sinh Decision ID mới. TreeSHAP dùng thống kê đường đi của cây làm nền, giải thích log-odds lớp Bad. Đây là luồng chọn hồ sơ đã xử lý từ tập test; chưa phải nhập hồ sơ tín dụng tùy ý.

Muốn xem các pilot XGBoost đã đăng ký trước đó, đặt `CREDIT_AUDIT_PILOT_DIR=artifacts/heloc_retrained_audit`. Các registry pilot chỉ xác minh trực tuyến khi đúng phiên Anvil của chúng còn hoạt động.

## Bàn giao Person C

Phạm vi bàn giao gồm S10 đăng ký cam kết, S11 xác minh và hiển thị, cùng bằng chứng tích hợp T1-02, T3, T4, T5 và T6 của kế hoạch Tuần 4. Mã dùng gói A có checksum cho T1-02 và T6, cùng ba fixture gói B cho demo. Báo cáo và tệp dữ liệu của A/B được nhận qua các gói bàn giao tương ứng.

| Hạng mục | Điều kiện nghiệm thu và bằng chứng |
| --- | --- |
| S10/S11 và T4 | Hồ sơ HELOC có hai cam kết và biên nhận. Bản gốc `VERIFIED`, bản sửa `MISMATCH`, bản thiếu `NOT_FOUND`. Bộ test còn bao phủ `PENDING`, biên nhận bị revert, RPC lỗi và bản ghi mới của writer được cấp quyền. `VERIFIED` xác nhận sự khớp giữa bản ghi và cam kết. |
| T1-02 | Chạy 5 nhóm × 40 trên Anvil bằng `scripts/heloc_e3.py`; các tệp `summary.json`, `trials.csv` và `registrations.csv` ở từng seed chứa số phát hiện, cảnh báo sai, độ bao phủ, hiệu số ghép cặp và thời gian xác minh. |
| T3 và kiểm tra tĩnh | Lưu JUnit Ape, kết quả đối chiếu với Web3.py, báo cáo ABI/AST/opcode và kết quả phân tích bytecode. Ghi rõ công cụ và giới hạn trong báo cáo nhóm. |
| T5 | Anvil cần đủ 90 giao dịch T5-01. Sepolia cần hai cửa sổ T5-02 cách nhau ít nhất sáu giờ, kèm journal và thống kê tách theo từng cửa sổ. |
| T6 | Lưu 3 lượt sạch và 3 lượt sửa/thiếu cho mỗi mạng được dùng. Với mỗi lượt Sepolia, lưu cả biên nhận và đối chiếu UI trên đúng registry. Khi demo ngoại tuyến, dùng luồng mô phỏng hoặc triển khai lại trên Anvil. |

Gói bàn giao ghi kết quả cục bộ ở `evidence/`. Biên nhận Anvil mô tả phiên chuỗi tại thời điểm chạy. Để xác minh tương tác lại, khởi động một node mới rồi đăng ký lại fixture theo hướng dẫn bên dưới. Với T6-02, `NOT_FOUND` của bản sao SQLite thiếu dữ liệu và `NOT_FOUND` khi tải tệp có ID chưa từng neo là hai phép kiểm tra riêng.

## Chạy demo

1. Cài môi trường tại thư mục gốc bằng `uv sync --locked`. Trên Windows có thể chạy các lệnh trong WSL.
2. Giải nén gói bàn giao HELOC của B sao cho ba thư mục `position-0`, `position-1` và `position-2` nằm trong `artifacts/role_b_heloc/handoff/`. Mỗi thư mục cần `audit.sqlite3`, `decision_record.json` và `taiwan_smoke_summary.json` từ cùng lượt chạy.
3. Mở Anvil trong terminal riêng. Ví dụ từ PowerShell khi Anvil nằm trong PATH của Ubuntu:

   ```powershell
   wsl.exe -d Ubuntu -- bash -lc 'anvil --host 127.0.0.1 --port 8545 --chain-id 31337 --silent'
   ```

   Nếu đang ở trong Ubuntu, chạy `~/.local/bin/anvil`. Nếu Anvil đã có trong PATH của terminal hiện tại, dùng:

   ```bash
   anvil --host 127.0.0.1 --port 8545 --chain-id 31337 --silent
   ```

4. Từ thư mục gốc, mở terminal thứ hai để triển khai contract và chạy dashboard. Nếu PowerShell cũng không nhận `uv`, chạy `wsl.exe -d Ubuntu` từ thư mục repo rồi dùng `~/.local/bin/uv` thay cho `uv`.

   ```bash
   uv run python scripts/deploy_anvil.py
   uv run streamlit run src/credit_audit/app.py --server.address 127.0.0.1
   ```

5. Chọn một trong ba nguồn **FICO HELOC · Hồ sơ 0–2**. Trong tab **Hồ sơ**, xem P(Bad) và SHAP rồi bấm **Đăng ký trên Anvil**. Trong tab **Xác minh**, dùng Decision ID có sẵn và bấm **Xác minh bản ghi**. Khi giao dịch đủ số xác nhận và cả hai hash đều khớp, dashboard hiển thị `VERIFIED` cùng biên nhận.
6. Bấm **Thử trên bản sao đã sửa** để đổi xác suất và tính lại canonical bytes trong một bản sao trong bộ nhớ. Kết quả `MISMATCH` cho thấy hash bản ghi sai lệch và hash phiên bản mô hình vẫn khớp. Bấm **Xác minh bản ghi** để kiểm tra lại bản ghi gốc.

Dashboard đọc gói B ở chế độ chỉ đọc. Metadata giao dịch nằm trong `artifacts/role_c_mvp/audit.sqlite3`; manifest nằm cùng thư mục. Khi bắt đầu lại với Anvil mới, đổi tên thư mục `artifacts/role_c_mvp` cũ rồi chạy lại script triển khai.

Nếu dùng thư mục demo hoặc cổng khác, truyền `--output <thư-mục-demo>/deployment.json` và `--rpc <URL>` cho script triển khai. Đặt `ROLE_C_MVP_DIR` và `RPC_URL` tương ứng khi chạy Streamlit. `ROLE_B_HELOC_DIR` trỏ đến thư mục chứa ba nguồn HELOC khi dùng đường dẫn khác.

## Kiểm toán từ tệp JSON

1. Từ một hồ sơ đã đăng ký trên Anvil, mở **Hồ sơ** → **Bản ghi và hai hash off-chain** → **Tải JSON canonical**.
2. Trong **Nguồn hồ sơ**, chọn **Nạp JSON để kiểm toán** và chọn tệp nhận được. Luồng này nhận bản ghi JSON chuẩn hóa v1 hoặc v2, tối đa 1 MB.
3. Mở tab **Xác minh** và bấm **Xác minh bản ghi**. Dashboard lấy Decision ID từ tệp, tìm giao dịch đăng ký trên registry Anvil đang dùng và đối chiếu hai cam kết. Kết quả có biên nhận, số xác nhận và từng cặp hash khi tìm được giao dịch hợp lệ.

Kiểm toán từ tệp dùng dữ liệu trong bộ nhớ và đọc registry. Dùng cùng triển khai Anvil mà bên tạo hồ sơ đã đăng ký. Nếu Decision ID chưa có cam kết trên registry đó, dashboard hiển thị `NOT_FOUND`.

## Kết quả nghiên cứu

Dashboard đọc bản tổng hợp đo ngày 25/11/2026 từ [HELOC_RESEARCH_SUMMARY.json](references/HELOC_RESEARCH_SUMMARY.json). Bản tổng hợp lấy AUC pilot từ `artifacts/role_a_heloc_verification.json`, AUC trung bình bảy seed từ `artifacts/heloc_training_t1/summary.json` và E3 từ `artifacts/heloc_e3/summary.json`. Thời gian đến biên nhận và gas được đo cho đăng ký B2 trên Anvil.

## Nguồn hồ sơ khác

- **Gói bàn giao B · dữ liệu giả lập** dùng `artifacts/role_b_smoke/`. Có thể đặt `ROLE_B_FIXTURE_DIR` để chọn thư mục riêng chứa `audit.sqlite3`, `decision_record.json`, `model.json` và `taiwan_smoke_summary.json`.
- **Mô phỏng ngoại tuyến** chạy phép đối chiếu trên hồ sơ minh họa trong bộ nhớ. Kết quả có tiền tố **Mô phỏng** và chạy được khi thiếu gói B hoặc Anvil.
- **Lượt pilot** đọc `summary.json` và `audit.sqlite3` của từng lượt. Mặc định dashboard tìm các thư mục con trong `artifacts/heloc_pilot/`. Có thể đặt `CREDIT_AUDIT_PILOT_DIR` đến một lượt hoặc thư mục chứa các lượt. Dashboard chỉ đọc registry của lượt đã chọn và xác minh qua Anvil khi bấm nút. Phần kết quả đã lưu tiếp tục đọc được khi Anvil dừng.

## Kiểm thử

Chạy `uv run python -m pytest -q` với Anvil trên PATH hoặc đặt `ANVIL_BIN` trỏ tới executable. Test tự dùng một Anvil riêng. Có thể chạy smoke CLI với `scripts/anvil_smoke.py --artifact-dir <bản-sao-gói-B>`.

UI kiểm tra trường hợp Decision ID sai định dạng, bản ghi không tồn tại, giao dịch chờ xác nhận, bản gốc khớp, bản sao sai lệch và Anvil mất kết nối.

## Kiểm thử chính thức hợp đồng và đo gas

Từ WSL hoặc Linux, chạy Ape với Anvil trên PATH. `APE_FOUNDRY_HOST=auto` chọn một node Anvil riêng cho bộ kiểm thử. Ba phép thử sinh dữ liệu dùng seed 2338 và 200 đầu vào cho mỗi hàm ghi.

```bash
mkdir -p artifacts/role_c_formal
APE_FOUNDRY_HOST=auto uv run --locked --with ape-foundry==0.8.14 ape test --network ethereum:local:foundry contract_tests -q -s --junitxml artifacts/role_c_formal/ape.xml
uv run --locked python -m pytest -q tests/test_e2e.py --junitxml artifacts/role_c_formal/t4.xml
uv run --locked python scripts/review_registry.py --output artifacts/role_c_formal/static-review.json
```

Phân tích tĩnh dùng ABI, AST và opcode do Vyper 0.4.3 xuất, kiểm tra bảy điều kiện về bề mặt hợp đồng và thứ tự guard. Slither 0.11.6 dừng tại bộ đọc source map. Khi chuyển source map sang dạng chuỗi để kiểm tra tiếp, bộ đọc AST vẫn không tương thích với Vyper 0.4.3 và chưa xuất kết quả detector.

Lượt chạy ngày 27/11/2026 qua 4 bài Ape, gồm 600 đầu vào sinh tự động, và 7/7 kiểm tra tĩnh trong phạm vi trên. Bộ kiểm thử Python và dashboard qua 22 bài. Log, JUnit XML và JSON kiểm tra tĩnh được lưu ở `artifacts/role_c_formal/`.

Lượt bàn giao ngày 09/12/2026 bổ sung kiểm thử đối chiếu hai lượt triển khai Ape và Web3.py. ABI, runtime bytecode sau triển khai, dữ liệu sự kiện và kết quả xác minh đều khớp. Bộ test đạt 5 bài Ape và 23 bài pytest.

Mythril 0.24.8 phân tích runtime bytecode Vyper 0.4.3 với độ sâu hai giao dịch và giới hạn 60 giây. Nó báo một cảnh báo nhảy động tại bộ phân luồng do trình biên dịch sinh. Phép kiểm tra thứ tám trong `review_registry.py` xác nhận vị trí nhảy đọc từ bảng cố định trong bytecode, chỉ chọn một trong tám mục của bảng và mọi mục đều trỏ đến opcode `JUMPDEST` hợp lệ. Nhóm có thể nộp kèm kết quả này để đối chiếu yêu cầu Slither với giảng viên. [Mythril](https://github.com/ConsenSysDiligence/mythril/releases/tag/v0.24.8) · [Vấn đề tương thích Vyper của Slither](https://github.com/crytic/slither/issues/2796)

```bash
uv run --locked python scripts/review_registry.py --output artifacts/role_c_formal/static-review-new.json
runtime="$(uv run --locked vyper -f bytecode_runtime contracts/DecisionRegistry.vy)"
docker run --rm --network none mythril/myth:0.24.8 analyze \
  --bin-runtime -c "$runtime" -t 2 --execution-timeout 60 -o json
```

Cho T5-01, khởi chạy Anvil riêng trên cổng 18545 và chọn tệp kết quả mới. Runner đo 10 giao dịch cho mỗi cặp thao tác và quy mô. Số writer đang hoạt động loại trừ admin. Giao dịch chuẩn bị nằm ngoài mẫu đo.

```bash
uv run --locked python scripts/anvil_gas.py --rpc http://127.0.0.1:18545 --output artifacts/role_c_formal/t5-01-anvil.json
```

Lượt đo trên Anvil ngày 27/11/2026 hoàn tất 90/90 giao dịch. Số liệu bên dưới là gas dùng từ receipt, với 10 mẫu trong mỗi ô. Cả ba trung vị đăng ký đều đạt khoảng 90.000–105.000 gas của T5-01.

| Quy mô registry | Đăng ký | Cấp quyền | Thu hồi quyền |
| ---: | ---: | ---: | ---: |
| 1 | 93.507 | 47.303 | 25.381 |
| 10 | 93.501 | 47.303 | 25.381 |
| 100 | 93.507 | 47.303 | 25.381 |

Chi tiết từng giao dịch và giá trị nhỏ nhất, lớn nhất của mỗi nhóm nằm ở `artifacts/role_c_formal/t5-01-anvil.json`.

## Đo độ trễ trên Sepolia

T5-02 đã hoàn tất hai cửa sổ đo trên Sepolia, với 90/90 biên nhận đúng hạn. Các số độ trễ trong tab nghiên cứu của dashboard là kết quả từ Anvil. [Nhật ký và kết quả Sepolia](references/blockchain_evidence_2026-12-10/README.md)

T5-02 dùng hai tài khoản testnet riêng cho admin và writer. Chạy preflight bằng RPC HTTPS và hai địa chỉ công khai để xem số dư, điều kiện phí và ngân sách tách theo ví cho cả T5-02 lẫn T6. Preflight lấy gas triển khai từ RPC đang cấu hình, cộng 10% đệm cho giao dịch triển khai và báo thêm ngân sách dự phòng 20%. Chi phí thực được ghi theo biên nhận.

```bash
uv run --locked python scripts/sepolia_latency.py --preflight \
  --admin-address "$SEPOLIA_ADMIN_ADDRESS" --writer-address "$SEPOLIA_WRITER_ADDRESS" \
  --output artifacts/sepolia-preflight-new.json --max-fee-gwei 10 --priority-fee-gwei 1
```

Sau khi preflight báo `ready: true`, đặt `SEPOLIA_ADMIN_KEY` và `SEPOLIA_WRITER_KEY` trong môi trường ký giao dịch và giữ nguyên `SEPOLIA_RPC_URL`. Dùng cùng nhà cung cấp, tài khoản và mức phí trong hai cửa sổ. Các cờ phí dưới đây là ví dụ. Phép đo đạt khi ít nhất 27/30 lượt đăng ký có biên nhận trong 120 giây và median đăng ký không quá 30 giây. Chạy thử luồng ký trên Anvil cục bộ đã đi qua 90 giao dịch và xác nhận runner từ chối cửa sổ 2 khi chưa đủ thời gian.

```bash
uv run python scripts/sepolia_latency.py --output artifacts/sepolia_t5 --window 1 --max-fee-gwei 10 --priority-fee-gwei 1
# Chạy cửa sổ 2 từ ít nhất sáu giờ sau khi cửa sổ 1 kết thúc.
uv run python scripts/sepolia_latency.py --output artifacts/sepolia_t5 --window 2 --max-fee-gwei 10 --priority-fee-gwei 1
```

Runner kiểm tra chain ID 11155111 và số dư theo trần phí trước khi gửi giao dịch. Mỗi cửa sổ đo 15 lượt cấp quyền, đăng ký và thu hồi quyền với mã băm thử nghiệm. `transactions.jsonl` lưu mã giao dịch, thời điểm gửi, thời điểm nhận biên nhận, gas, phí và trạng thái lỗi. Nếu quá 120 giây, runner ghi timeout và chỉ tiếp tục khi giao dịch đó đã xác nhận thành công trong thời gian chờ bổ sung. Nếu runner dừng, kiểm tra mã giao dịch đã lưu trước khi bắt đầu lượt mới. Bảng tổng hợp ghi số timeout và để trống p95 nếu các giá trị quan sát được chưa đủ để xác định phân vị.

## Kiểm toán HELOC trên Sepolia qua dashboard

T6 dùng LR và fold đã chốt trong kế hoạch Tuần 4. Chuẩn bị checkout tác giả, gói A `artifacts/SuperBells_HELOC_XAI/` và môi trường Python 3.10 của quy trình tái lập HELOC. Script kiểm checksum của dữ liệu trong `source/` và mô hình trong `models/` của gói A trước khi chấm điểm. Đặt `HELOC_PYTHON` trỏ đến executable của môi trường đó. Tài khoản ký giao dịch dùng cùng biến môi trường như T5-02.

Từ WSL hoặc Linux có thể dựng môi trường tái lập riêng bằng các lệnh sau.

```bash
uv venv --python 3.10 artifacts/role_c_formal/author-env
HELOC_PYTHON=artifacts/role_c_formal/author-env/bin/python
uv pip install --python "$HELOC_PYTHON" -r artifacts/SuperBells_HELOC_XAI/requirements.txt \
  imbalanced-learn==0.13.0 h5py pyscipopt matplotlib==3.10.9 prettytable tqdm tabulate rich ipython lime
```

Lặp lệnh sau với `--trial 1`, `--trial 2` và `--trial 3` cho mỗi case `clean` và `changed`. Dùng một thư mục đầu ra khác nhau cho mỗi lượt. Lượt `clean` chọn vị trí test 0–2 và lượt `changed` chọn vị trí 3–5. Muốn diễn tập cục bộ, truyền `--anvil-rpc http://127.0.0.1:18545` để dùng Anvil.

```bash
uv run --locked python scripts/heloc_t6.py --sepolia --case changed --trial 1 \
  --author-python "$HELOC_PYTHON" --output artifacts/t6_sepolia/changed-1
```

Mỗi lượt có hợp đồng và SQLite riêng. Script xuất `decision_record.json`, `deployment.json`, `receipt.json`, `transactions.jsonl` và `summary.json`. Lượt `changed` còn tạo hai bản sao SQLite cho ca sửa xác suất và ca thiếu bản ghi. Bản sao giữ nguyên cam kết gốc trên chuỗi. Dùng `changed.json` để demo sửa trên web và `unregistered.json` để demo một Decision ID chưa có cam kết qua luồng tải tệp.

Ngày 27/11/2026, sáu lượt diễn tập Anvil dùng sáu hợp đồng mới và sáu vị trí HELOC khác nhau. Ba lượt `clean` trả `VERIFIED`. Cả ba lượt `changed` trả `VERIFIED` trên bản gốc, `MISMATCH` trên bản sao sửa và `NOT_FOUND` trên bản sao thiếu hồ sơ. Luồng tải tệp Anvil qua trình duyệt được kiểm tra lần lượt với ba trạng thái ở 375, 768 và 1440 px, dùng bàn phím cho nút xác minh. Kết quả và biên nhận của từng lượt nằm trong `artifacts/role_c_formal/t6-anvil/`.

Ngày 10/12/2026, sáu lượt T6 chính thức trên Sepolia đã ghi biên nhận thành công. Bản sao SQLite thiếu hồ sơ được kiểm tra bằng đúng Decision ID gốc. Dashboard kiểm tra thêm tệp dùng ID chưa được đăng ký. [Kết quả T6 trên Sepolia](references/blockchain_evidence_2026-12-10/README.md)

Đặt `SEPOLIA_AUDIT_MANIFEST` và `SEPOLIA_AUDIT_RPC_URL` trong môi trường của Streamlit. Chọn **Nạp JSON để kiểm toán · Sepolia**, tải tệp của lượt tương ứng và mở tab **Xác minh**. Dashboard chỉ cần RPC và manifest có hash giao dịch đăng ký. Đối chiếu Decision ID, mã giao dịch và gas với `receipt.json` của lượt đó.

```bash
SEPOLIA_AUDIT_MANIFEST=artifacts/t6_sepolia/changed-1/deployment.json \
SEPOLIA_AUDIT_RPC_URL="$SEPOLIA_RPC_URL" \
uv run --locked streamlit run src/credit_audit/app.py --server.address 127.0.0.1
```
