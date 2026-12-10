# Độ nhạy SHAP trên HELOC — T2‑01

Lần chạy ngày 10/12/2026 dùng mô hình Logistic Regression HELOC đã chốt, tập test K05N01 fold 5 và 40 hồ sơ đầu tiên của tập test. Với mỗi seed từ 2338 đến 2342, lấy 200 vị trí không hoàn lại từ tập train, rồi dùng các tiền tố 25, 50, 100 và 200 vị trí làm mẫu nền lồng nhau. SHAP được tính trên log-odds của lớp `Bad`. Các đặc trưng được xếp theo độ lớn tuyệt đối của đóng góp và dùng thứ tự tên để xử lý đồng hạng. [Giao thức tuần 4](../../../tmp/pdfs/week5/week4.txt#L423)

## Kết quả

| Số dòng trong mẫu nền | Lượt giải thích | Trung vị trùng top 5 so với 200 dòng | Khoảng quan sát |
| ---: | ---: | ---: | ---: |
| 25 | 200 | 1,00 | 0,60–1,00 |
| 50 | 200 | 1,00 | 0,60–1,00 |
| 100 | 200 | 1,00 | 0,80–1,00 |
| 200 | 200 | 1,00 | 1,00–1,00 |

**H3 đạt cả hai tiêu chí.** Trung vị độ trùng top 5 giữa 100 và 200 dòng là 1,00, đạt ngưỡng ≥ 0,60. Sai số cộng lớn nhất trước khi làm tròn là 1,78 × 10⁻¹⁵ trên 800 lượt, dưới ngưỡng 10⁻⁶. Sai số lớn nhất khi đối chiếu xác suất `P(Bad)` là 2,22 × 10⁻¹⁶. Hai kết quả chính khớp số liệu đã báo cáo trước đây. [Báo cáo SHAP ban đầu](../../ROLE_B_HELOC_REPORT.md#kết-quả-thực-đo)

## Tệp bằng chứng

- [800 lượt giải thích](background_sensitivity.csv) lưu seed, kích thước mẫu nền, vị trí test, top 5, độ trùng và sai số từng lượt.
- [20 cấu hình](background_sensitivity_summary.csv) lưu thống kê theo seed và kích thước mẫu nền.
- [Vị trí mẫu nền](background_positions.json) lưu 200 vị trí train cho từng seed. Mỗi kích thước dùng phần đầu của danh sách tương ứng.
- [Tổng hợp và nguồn đầu vào](summary.json) lưu kết quả H3, thứ tự đặc trưng, phiên bản môi trường và SHA‑256 của dữ liệu, mô hình và script.

Runner còn xuất `shap_contributions.csv` trong thư mục kết quả cục bộ, gồm **43 đóng góp cho mỗi lượt trong số 800 lượt**. Hai lần chạy trong cùng môi trường cho nội dung giống nhau ở cả năm tệp đầu ra.

## Chạy lại

Giải nén gói mô hình HELOC tại `artifacts/SuperBells_HELOC_XAI/`. Dùng Python 3.10 với các phiên bản trong `requirements.txt` của gói, gồm scikit-learn 1.5.2. Đặt `HELOC_PYTHON` trỏ tới Python đã chuẩn bị và chọn một thư mục đầu ra mới.

```bash
"$HELOC_PYTHON" scripts/heloc_shap_sensitivity.py --output artifacts/heloc_shap_t2_rerun
```
