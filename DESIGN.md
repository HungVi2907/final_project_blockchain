# Super Bells — Thiết kế dashboard kiểm toán tín dụng

## 1. Định hướng

Giao diện tiếng Việt cho người trình diễn và người xem đồ án IS355. Người xem cần nhận ra hồ sơ đang xem, hiểu mô hình dự đoán gì và kiểm tra bản ghi có khớp với cam kết trên chuỗi hay không. Dùng nền bạc hà pha xanh ngọc, bề mặt dữ liệu tông ngà và teal đậm cho hành động chính. Dành điểm nhấn cho xác suất dự đoán hoặc kết quả xác minh đang được xem.

## 2. Màu và token

| Vai trò | Màu | Cách dùng |
| --- | --- | --- |
| Nền ứng dụng | `#E4F3EC` | Nền bạc hà với chuyển sắc về `#CBF1F5` ở góc trên |
| Bề mặt dữ liệu | `#F8FBF4` | Khung giải thích, bảng và trường nhập |
| Nền tiêu đề bảng | `#E1EFE9` | Hàng tiêu đề bảng, rãnh biểu đồ và khối mã |
| Văn bản | `#15372F` | Tiêu đề, nhãn và nội dung chính |
| Văn bản phụ | `#3D5A50` | Mô tả và metadata |
| Đường viền | `#B1CEC2` / `#65867B` | Tách bề mặt và nhận diện trường nhập |
| Hành động chính | `#007669` | Nút chính với chữ trắng |
| Focus và tab đang chọn | `#00675C` | Viền bàn phím, chỉ báo điều hướng và liên kết |
| Xác suất rủi ro | `#005B4A` trên `#D5EFDF` | Số liệu chính trên nền bạc hà |
| Đóng góp SHAP | `#00816E` / `#3F6EA3` | Hướng tăng / giảm đầu ra, kèm dấu và giá trị |

Trạng thái đã xác minh dùng xanh lá `#267A52` trên nền `#E0F3E6`. Sai lệch hoặc giao dịch thất bại dùng đỏ san hô `#A7364F` trên nền `#FBE9EC`. Trạng thái chờ dùng hổ phách `#87570A` trên nền `#FFF1D1`. Trạng thái chưa thể xác minh hoặc không tìm thấy dùng bề mặt dữ liệu và viền trung tính. Luôn có nhãn chữ, ký hiệu và thông tin tiếp theo. Đồng bộ màu nền, chữ và hành động chính giữa `.streamlit/config.toml` và các biến `--audit-*` trong `src/credit_audit/audit.css`.

## 3. Kiểu chữ và số liệu

- Dùng sans-serif mặc định của Streamlit với đầy đủ dấu tiếng Việt. Dùng chữ đơn cách cho mã định danh, hash và mã trạng thái kỹ thuật.
- Văn bản chính khoảng `1rem`, nhãn phụ khoảng `0.875rem`. Tiêu đề dùng cỡ chữ co giãn. Dùng chữ số tabular cho xác suất, SHAP và số liệu đối chiếu.
- Hiển thị `P(Bad)` dưới dạng phần trăm với nhãn mô tả đúng dữ liệu. Đóng góp SHAP có dấu và ghi rõ đơn vị, ví dụ log-odds trong mô hình LR HELOC.

## 4. Thành phần và luồng thao tác (Pre-Commitment & Merkle Batching)

- **Đầu trang & Thanh bên** — Hiển thị Super Bells, mạng kết nối (`Ethereum Sepolia`, `Anvil Local`, hoặc `Chưa deploy`), địa chỉ `PreCommittedDecisionRegistry`, trạng thái DB (`Supabase Postgres` hoặc `SQLite Local`) và mục mở khóa `OPERATOR_PIN` cho các thao tác ghi on-chain.
- **Cấu hình cam kết (`Pre-commit`)** — Hiển thị `config_id`, `config_hash` ($h_{\text{cfg}}$), `model_sha256`, `background_sha256`, `explainer_id`, `shap_seed`, `top_k` và trạng thái đã neo trên chuỗi.
- **Chấm điểm & Hồ sơ mới** — Hỗ trợ 3 cách nhập 43 đặc trưng FICO HELOC (chọn mẫu test chỉnh sửa, form thủ công gom nhóm, tải CSV/JSON). Hiển thị `P(Bad)`, quyết định, Top-4 lý do và biểu đồ TreeSHAP top-10. Cho phép ghi lẻ (`register_record`) hoặc đưa vào hàng đợi Merkle (`BATCH_PENDING`) khi đã mở khóa PIN, và tải gói kiểm toán JSON.
- **Gom lô Merkle (`Merkle Batch`)** — Chọn các hồ sơ `BATCH_PENDING`, dựng cây Merkle SHA-256 (`0x00`/`0x01`), gửi 1 giao dịch `register_batch`, lưu `merkle_proof` vào DB và cho tải gói kiểm toán Merkle JSON.
- **Kiểm toán công khai (`Verify`)** — Mở tự do (không cần PIN). Nạp gói kiểm toán JSON hoặc tra cứu `Decision ID` trong DB, đối chiếu với `get_config` và `verify_record` / `verify_batch_root` + `verify_merkle_proof`, hiển thị `VERIFIED` / `MISMATCH` / `NOT_FOUND` cùng biên nhận giao dịch.

## 5. Bố cục và bề mặt

Giới hạn vùng nội dung rộng khoảng `76rem`. Trên màn hình rộng, bố trí xác suất cạnh giải thích và đặt chi tiết bản ghi gần hành động kiểm toán. Tách khu vực bằng khoảng cách, độ sáng bề mặt và đường viền mảnh. Ưu tiên bán kính `8–14px` tùy thành phần. Dùng lưới mờ ở đầu trang để tạo nhận diện cho khu vực tiêu đề.

## 6. Màn hình hẹp và khả năng tiếp cận

- Ở khoảng `720px` trở xuống, ưu tiên một cột, giữ thứ tự đọc và cho phép ID/hash xuống dòng hoặc cuộn trong chính vùng mã. Kiểm tra ở khoảng `375px`, `768px` và `1440px`.
- Dùng nhãn thực cho trường nhập, thứ tự tab theo luồng thao tác và focus dễ thấy. Kiểm tra tỷ lệ tương phản tối thiểu 4,5:1 cho chữ thường. Dùng chữ, dấu hoặc hình dạng cùng với màu cho trạng thái và biểu đồ.
- Ưu tiên vùng bấm thoải mái trên thiết bị cảm ứng. Tôn trọng `prefers-reduced-motion` khi thêm chuyển động.

## 7. Ngôn ngữ và phạm vi nghiên cứu

Ghi rõ nguồn hồ sơ và nhãn giả lập khi có. Mô tả SHAP là đóng góp vào đầu ra mô hình. Mô tả `VERIFIED` là bản ghi khớp với cam kết trên chuỗi theo điều kiện xác minh hiện hành. Mọi giao diện thuộc phạm vi nguyên mẫu nghiên cứu. Giữ dữ liệu cá nhân ngoài giao diện demo và blockchain. Dùng số liệu và trạng thái thực từ luồng đang chạy.

## 8. Tham chiếu thiết kế

Palette xanh ngọc sáng của Color Hunt là điểm xuất phát. Super Bells dùng `#CBF1F5` ở nền và `#A6E3E9` ở đầu trang, rồi bổ sung sắc bạc hà và các màu đậm cho chữ, nút và biểu đồ. [Palette Color Hunt](https://colorhunt.co/palette/e3fdfdcbf1f5a6e3e971c9ce)

Cách dùng độ sáng bề mặt và đường viền mảnh lấy cảm hứng từ hệ phân cấp thị giác của Linear. [Linear](https://linear.app/now/behind-the-latest-design-refresh)

Tài liệu Coinbase từ VoltAgent cung cấp tham chiếu cho cách nhấn một hành động chính và trình bày thông tin tài chính. [Bản tham chiếu trong repo](docs/design-references/coinbase/DESIGN.md) · [Bản nguồn đã ghim](https://github.com/VoltAgent/awesome-design-md/blob/fcc70284932276d085f01ef9f83edde90b1258cb/design-md/coinbase/DESIGN.md) · [Giấy phép MIT](docs/design-references/coinbase/LICENSE)
