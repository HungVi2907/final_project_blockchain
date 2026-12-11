# Kết quả đánh giá mô hình ngày 10/12/2026

Gói này lưu số liệu của lần chạy mới theo T1-01 và T7-01 trong [kế hoạch tuần 4](../../../tmp/pdfs/week5/week4.txt#L403). Hai phép thử dùng dữ liệu được chuẩn bị từ mã Cheon et al. tại commit `4c68c73b34eef7c5e38847274048cb3ab66d702c`. Nhãn dương để tính ROC-AUC là `Bad`.

## T1-01 · HELOC theo từng seed

Đã chạy 21 lượt, gồm LR, RF và XGBoost với 7 seed từ 2338 đến 2344. Cả 21 lượt giữ nguyên K05N01 fold 5, gồm 4.674 hồ sơ train và 1.168 hồ sơ test. ROC-AUC được tính bằng xác suất `P(Bad)`; pipeline LR nhận đầu vào trước chuẩn hóa. Số liệu trung bình và khoảng tin cậy khớp kết quả tổng hợp trong [nhật ký tái lập](../CHEON_2025_REPLICATION_LOG.md#t1-01-trên-bảy-seed-huấn-luyện-heloc--25112026).

| Mô hình | ROC-AUC trung bình | SD giữa seed | CI 95% giữa seed | ROC-AUC công bố |
| --- | ---: | ---: | ---: | ---: |
| Logistic Regression | 0,7882 | 0,0000 | 0,7882–0,7882 | 0,788 |
| Random Forest | 0,7871 | 0,0014 | 0,7859–0,7884 | 0,790 |
| XGBoost | 0,7893 | 0,0008 | 0,7886–0,7901 | 0,785 |

CI dùng phân phối Student t trên bảy seed với cùng tập test. Cả ba CI nằm trong biên ±0,02 so với ROC-AUC công bố. Xem [CSV từng lượt](T1-01_heloc_runs.csv) và [JSON tổng hợp](T1-01_heloc_summary.json).

## T7-01 · Kiểm tra độ vững trên German Credit

Đã chạy 15 lượt Logistic Regression trên 1.000 hồ sơ với 36 đặc trưng của tác giả, gồm 5 fold phân tầng cho mỗi seed 2338–2340. Mỗi fold có 800 hồ sơ train và 200 hồ sơ test, trong đó 60 hồ sơ test mang nhãn `Bad`. Scaler được fit trên train của từng fold. Mẫu nền SHAP gồm 100 dòng lấy không hoàn lại từ train của fold đó. Nhóm chọn ba seed đầu của dãy seed tái lập và kiểm tra SHAP trên toàn bộ tập test của từng fold.

- **ROC-AUC trung bình 0,7715**, nằm trong khoảng dự kiến 0,70–0,82. SD mô tả giữa 15 fold là 0,0342 và khoảng quan sát là 0,7157–0,8346. Khoảng dự kiến áp dụng cho giá trị trung bình.
- **3.000 lượt giải thích SHAP** đạt ngưỡng sai số cộng ≤ 1 × 10⁻⁶. Sai số lớn nhất là **1,78 × 10⁻¹⁵** trên log-odds của lớp `Bad`.
- Các seed chia lại cùng 1.000 hồ sơ, nên mỗi hồ sơ xuất hiện trong test ba lần và các tập train chồng lặp. SD ở đây mô tả độ phân tán giữa các lượt.

Mốc đối chiếu riêng trên K05N01 fold 5, gồm 200 hồ sơ test, là **0,760238** khi chấm lại mô hình LR đã lưu bằng đầu vào trước chuẩn hóa. Mốc Table 11 là **0,760**. Giá trị **0,7675** trong bảng lần chạy ban đầu tái hiện được khi chuẩn hóa đầu vào rồi đưa vào pipeline có scaler, tức chuẩn hóa hai lần. Tệp mô hình được đối chiếu theo SHA-256 ghi trong [bảng lần chạy ban đầu](../CHEON_2025_REPLICATION_COMPARISON.csv).

Xem [CSV từng fold](T7-01_german_runs.csv) và [JSON tổng hợp](T7-01_german_summary.json).

## Chạy lại

Chuẩn bị checkout tác giả, dữ liệu `fico` và `german`, cùng môi trường Python 3.10 theo [nhật ký tái lập](../CHEON_2025_REPLICATION_LOG.md). Dùng scikit-learn 1.5.2 và XGBoost 2.1.4. Runner German Credit kiểm tra SHA-256 của thứ tự đặc trưng, các giá trị và nhãn dựa trên dữ liệu vừa tái tạo từ mã tác giả. Giải nén gói HELOC của nhóm để có `artifacts/SuperBells_HELOC_XAI/manifest.json`. Trỏ `HELOC_PYTHON` đến Python của môi trường đã chuẩn bị, rồi chạy từ thư mục gốc với hai thư mục đầu ra mới.

```bash
"$HELOC_PYTHON" scripts/heloc_training.py --output artifacts/heloc_training_t1_rerun
"$HELOC_PYTHON" scripts/german_credit_robustness.py --output artifacts/german_credit_t7_rerun
```

Runner HELOC lưu một JSON cho mỗi cặp mô hình–seed và một bản tổng hợp. CSV ở đây được xuất từ 21 JSON đó. Runner German Credit lưu CSV theo fold, JSON tổng hợp và `partitions.json` chứa vị trí test và mẫu nền để kiểm tra việc tách dữ liệu.
