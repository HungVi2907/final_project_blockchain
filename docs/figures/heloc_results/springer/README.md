# Hình kết quả theo mẫu Springer LNCS

Từ thư mục gốc dự án, dùng môi trường Python có Matplotlib 3.10.9 để chạy `python scripts/build_springer_figures.py`. Script đọc bảng chỉ số huấn luyện, các ví dụ SHAP, kết quả Anvil và nhật ký tổng hợp của cửa sổ Sepolia thứ nhất trong `artifacts/`.

Các tệp `Fig1` đến `Fig4` có bản PDF vector để nhúng vào LaTeX và bản PNG 1.200 dpi. Bộ hình dùng bề rộng 122 mm của lớp `llncs` v2.25. Chú thích và số thứ tự hình nằm dưới hình trong `figures_lncs.tex`.

Để biên dịch lại bản xem trước, tải **LaTeX2e Proceedings Template** từ [trang dành cho tác giả LNCS của Springer Nature](https://link.springer.com/series/558/information-for-authors-and-editors), đưa `llncs.cls` v2.25 vào đường dẫn tìm kiếm của LaTeX hoặc đặt cạnh tệp `.tex`. Trong thư mục này, chạy `xelatex figures_lncs.tex` hai lần để cập nhật tham chiếu hình. Bản tiếng Việt dùng Times New Roman qua `fontspec`.
