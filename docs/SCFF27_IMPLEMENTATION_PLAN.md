q# Kế hoạch Triển khai Nâng cấp Đồ án hướng tới Bài báo SCFF27 (4 Giai đoạn)

- **Ngày lập kế hoạch**: `11/12/2026`
- **Nhóm thực hiện**: Group 07 — Super Bells (`IS355.R11.CTTT.2`, Khoa HTTT, UIT – ĐHQG-HCM)
- **Tài liệu căn cứ**:
  - Góp ý Tuần 6 của Giảng viên: `docs/weekly_report/week_6/SuperBells_tom_tat_de_tai.pdf`, `SuperBells_SCFF27_gop_y.pdf`, `SuperBells_khao_sat_du_lieu.pdf`
  - Bản thảo hiện tại: `docs/07_SuperBells_IS355_Mini_Final_Report.pdf` (`docs/07_SuperBells_IS355_Mini_Final_Report_LaTeX.zip`)
  - Kết quả dự đoán đã khóa: `final_prediction_results/`

---

## 1. Định hướng Chuyển trục Nghiên cứu

### 1.1. Tên bài & Định vị mục tiêu
- **Tên bài dự kiến**: *Which Reason Do You Get? Measuring and Pre-Committing Credit-Denial Explanations under the Rashomon Effect*
- **Định dạng & Nơi nộp**: Hội nghị **SCFF27** (Springer LNNS, ~10 trang; Track 3 — Tài chính số có trách nhiệm, kết hợp Track 2 — Blockchain kiểm toán).
- **Trục tư tưởng cốt lõi**:
  - **Không** viết bài theo hướng giới thiệu một hệ thống lưu vết hậu kiểm đơn thuần; kết quả `200/200 vs. 0/200` (`T1-02`) đúng theo định nghĩa thiết kế nên được rút gọn thành **1 câu kiểm tra tính đúng đắn (sanity check)**.
  - **Phát hiện trung tâm**: Trên FICO HELOC, ba họ mô hình `LR`, `RF`, `XGBoost` có hiệu năng `AP` và `ROC-AUC` không phân biệt được về mặt thống kê — tạo thành một **tập Rashomon thực nghiệm**. Khi nhiều mô hình "tốt ngang nhau", bên cho vay có thể chọn mô hình hoặc tập nền SHAP tạo ra bộ lý do từ chối "dễ nghe" nhất (*explanation shopping* / *fairwashing*).
  - **Đóng góp của Blockchain**: Blockchain không làm giải thích đúng hay công bằng hơn, nhưng việc **cam kết trước (pre-commit)** bộ `(mô hình, tập nền SHAP, cấu hình giải thích, seed, k)` lên chuỗi **trước khi chấm hồ sơ** sẽ khóa khả năng chọn giải thích hậu nghiệm theo từng người vay.

### 1.2. Ba Câu hỏi Nghiên cứu (RQ1–RQ3)
- **RQ1 (Bất đồng giữa các mô hình trong tập Rashomon)**: Trên `1.168` hồ sơ kiểm tra HELOC, bao nhiêu phần trăm người bị từ chối nhận được `top-k` lý do từ chối khác nhau ($k = 4$, tương ứng thông báo *adverse action* chuẩn) khi đổi giữa các mô hình tốt ngang nhau trong tập Rashomon?
- **RQ2 (Độ nhạy và thao túng theo tập nền / lần chạy SHAP)**: Khi giữ nguyên mô hình, việc đổi tập nền SHAP hoặc chạy lại SHAP làm `top-k` lý do thay đổi bao nhiêu, và người lập mô hình có thể chọn tập nền có chủ đích để đẩy một đặc trưng nhạy cảm / không thay đổi được ra khỏi `top-k` đến mức nào?
- **RQ3 (Hiệu quả & chi phí của Cam kết trước trên chuỗi)**: Giao thức cam kết trước trên chuỗi loại bỏ được bao nhiêu khả năng chọn giải thích ở `RQ1–RQ2`, với chi phí gas trên mỗi hồ sơ là bao nhiêu khi ghi lẻ và khi gom lô bằng cây Merkle dưới hardfork `cancun` và `amsterdam` (Glamsterdam / EIP-8037)?

### 1.3. Quy tắc Phạm vi & Diễn đạt Bắt buộc
1. **Tạm dừng toàn bộ phần chỉnh sửa giao diện Streamlit** (`src/credit_audit/app.py`, `audit.css`) để tập trung 100% cho dữ liệu, thực nghiệm `E1–E7` và bản thảo LNNS.
2. **Chiến lược bộ dữ liệu**:
   - **`S1` (Bắt buộc — dùng cho RQ1, RQ2, RQ3)**: **FICO HELOC** bản xử lý của Cheon et al. (`n = 5.842, d = 43`; split chuẩn `3.739 train / 935 val / 1.168 test` trong `final_prediction_results/datasets/fico_heloc_standard_v1/`).
   - **`S2` (Tùy chọn cho `E7` nếu kịp — kiểm tra tổng quát hóa RQ1)**: Chỉ chọn **1 tập tín dụng thứ hai** mà bài Cheon et al. cũng sử dụng (**German Credit** `german_uci144` / bản Cheon `n = 1.000`, hoặc **Give Me Some Credit** bản xử lý sạch của Cheon `n = 120.268`).
   - **Không đưa vào bài báo**: `Home Credit (S3)` (bỏ hẳn) và `Taiwan UCI 350` (chỉ giữ làm tư liệu kỹ thuật nội bộ trong `final_prediction_results/`).
3. **Quy tắc diễn đạt trong bài báo**:
   - Viết *"selected by validation AP; test performance statistically indistinguishable"* (không viết `XGBoost` tốt hơn `LR`).
   - Viết *"explanations differ across equally accurate models"* (không viết *"SHAP is wrong"*).
   - Chỉ so **thứ hạng và tập `top-k` lý do từ chối** giữa các explainer (`LinearSHAP` vs. `TreeSHAP`), không so sánh trực tiếp biên độ giá trị SHAP tuyệt đối giữa các không gian đầu ra khác nhau.
   - Nêu rõ cam kết trước chỉ chặn việc chọn cấu hình *sau khi thấy hồ sơ*, không chặn được việc chọn mô hình *trước khi cam kết*, và không gọi là *"đảm bảo giải thích trung thực"*.
   - Mọi con số trong bài báo phải truy ngược được về tệp trong `results/` và mã commit tương ứng.

---

## 2. Lộ trình 4 Giai đoạn Triển khai Chi tiết

### Giai đoạn A — Chuẩn hóa Dữ liệu thô, Tập Rashomon & Khảo sát Tài liệu
- **Thời hạn mục tiêu**: Tuần `14–20/12/2026` → Chốt mốc **G1 (`27/12/2026`)**
- **Thực nghiệm bao phủ**: `E1`, `E2` + chạy thử sớm `RQ1`

#### Task A1 (`E1`): Khôi phục / Chuẩn hóa `results/raw/`, `config.yaml` & Hướng dẫn Tái lập
- **Đầu vào**: `docs/references/*_2026-12-10/`, `artifacts/heloc_standard_v1/`, `final_prediction_results/`.
- **Công việc**:
  1. Tạo `config.yaml` ở thư mục gốc khóa toàn bộ tham số ngẫu nhiên và cấu hình thực nghiệm (`split_seed: 2338`, danh sách `model_seeds`, `shap_seed`, `top_k: 4`, `rashomon_epsilons: [0.005, 0.01, 0.02]`, đường dẫn dữ liệu + SHA-256).
  2. Tổ chức thư mục `results/raw/` chứa đầy đủ dữ liệu từng lượt chạy (per-run / per-episode) của `T1-01`, `T1-02`, `T2-01` và lượt retrain HELOC chuẩn kèm `manifest.json` ghi rõ SHA-256 và git commit.
  3. Viết `results/README.md` hướng dẫn câu lệnh cụ thể để tái tạo từng bảng kết quả từ đầu.
- **Đầu ra**: `config.yaml`, `results/raw/`, `results/README.md`.
- **Tiêu chí hoàn thành**: Chạy lại từ câu lệnh trong `results/README.md` khớp 100% bảng đối chiếu tổng hợp.

#### Task A2: Lập Data Card cho FICO HELOC (`S1`)
- **Đầu vào**: `artifacts/SuperBells_HELOC_XAI/`, `final_prediction_results/datasets/fico_heloc_standard_v1/`, bài gốc Cheon et al. (ICLR 2025) & `fico_helper.csv`.
- **Công việc**:
  1. Soạn `data/cards/heloc.md` mô tả nguồn FICO HELOC, quy trình xử lý `n = 5.842, d = 43` của Cheon et al. (cách xử lý các giá trị đặc biệt `-7, -8, -9`), phép chia `3.739 / 935 / 1.168`.
  2. Lập bảng phân loại toàn bộ **43 đặc trưng** thành nhóm **người vay thay đổi được (actionable / mutable)** và nhóm **không thay đổi được / nhạy cảm (immutable / historical)** theo định nghĩa của Cheon et al. (`fico_helper.csv`) — làm đầu vào trực tiếp cho `RQ2`.
  3. Thống kê số lượng hồ sơ bị từ chối ở mỗi mô hình (`XGB: 750`, `LR: 820`, `RF: 933` trên `1.168` hồ sơ test) và tỷ lệ giao nhau.
- **Đầu ra**: `data/cards/heloc.md`, `data/cards/heloc_features.csv`.

#### Task A3 (`E2`): Xây dựng Tập Rashomon Thực nghiệm trên HELOC
- **Đầu vào**: Tập chia cố định `3.739 train / 935 val / 1.168 test` của HELOC, `config.yaml`.
- **Công việc**:
  1. Viết `scripts/build_rashomon_set.py` huấn luyện một tập ứng viên đa dạng thuộc 3 họ mô hình (`LR`, `RF`, `XGBoost`) qua nhiều tổ hợp siêu tham số và nhiều `random_state` (ví dụ 60–100 mô hình ứng viên; khóa ngưỡng phân loại từng mô hình theo `Validation F1`).
  2. Xác định `best_val_ap = max(val_ap)` trên tập kiểm định (`935` hồ sơ).
  3. Đánh dấu các mô hình thuộc tập Rashomon $R(\varepsilon) = \{m : \text{Val AP}(m) \ge \text{best\_val\_ap} - \varepsilon\}$ với $\varepsilon \in \{0.005, 0.01, 0.02\}$.
  4. Lưu toàn bộ mô hình đạt chuẩn, dự đoán trên tập test (`1.168` hồ sơ) và bảng tổng hợp.
- **Đầu ra**: `results/rashomon_set.csv`, `results/rashomon_summary.json`, `artifacts/rashomon_models/`.
- **Tiêu chí hoàn thành**: Báo cáo rõ số lượng mô hình thuộc từng họ (`LR`, `RF`, `XGBoost`) theo từng mức $\varepsilon$, kèm phân bố `Val/Test AP` và `Val/Test ROC-AUC`.

#### Task A4: Chạy Pilot `RQ1` sớm (Tuần `14–20/12`) trên 3 Mô hình Chốt
- **Đầu vào**: 3 mô hình `LR.joblib`, `RF.joblib`, `XGB.joblib` trong `final_prediction_results/datasets/fico_heloc_standard_v1/models/` và tập nền cố định `xai_background.csv`.
- **Công việc**:
  1. Tính đóng góp SHAP hướng `Bad` cho toàn bộ `1.168` hồ sơ test trên cả 3 mô hình (`LinearSHAP` cho LR; `TreeSHAP` interventional với cùng tập nền `xai_background.csv` cho RF và XGBoost).
  2. Trích xuất **`top-4` lý do dẫn đến từ chối** (4 đặc trưng có đóng góp SHAP dương lớn nhất đẩy rủi ro `Bad` tăng lên; ghi chú rõ quy ước xếp hạng và xử lý đồng hạng) cho mọi hồ sơ bị từ chối ở ít nhất 1 trong 3 mô hình.
  3. Đếm nhanh tỷ lệ % người nhận bộ `top-4` khác nhau và độ chồng lấn Jaccard giữa `(LR, RF, XGB)` để kiểm chứng sớm tín hiệu nghiên cứu.
- **Đầu ra**: `results/pilot_rq1_3models.json`, `results/pilot_rq1_disagreement.csv`.

#### Task A5: Giao thức Tra cứu Tài liệu Hệ thống & Khôi phục `references.bib`
- **Đầu vào**: Hai chuỗi truy vấn chuẩn trong mục 6 của `SuperBells_khao_sat_du_lieu.pdf`.
- **Công việc**:
  1. Thực hiện tra cứu trên Scopus / IEEE Xplore / ACM DL / arXiv / Google Scholar, ghi đầy đủ nhật ký vào `docs/lit_search.csv` (nguồn, câu truy vấn, ngày tra, số kết quả, số bài sàng lọc, bài gần nhất và điểm khác biệt).
  2. Cập nhật `references.bib` bổ sung đầy đủ ~19 tài liệu nền tảng (Cheon et al. ICLR 2025, Breiman 2001, Fisher et al. 2019, Marx et al. ICML 2020, Black et al. FAccT 2022, Hwang et al. arXiv:2601.12654, Li et al. AISTATS 2026, Krishna et al. 2022 — kiểm tra bản xuất bản chính thức, Laberge et al. ICLR 2023, Slack et al. AIES 2020, Aïvodji et al. ICML 2019, Lundberg & Lee 2017, Lundberg et al. 2020, Chen & Guestrin 2016, ProvChain 2017, Merkle 1988, Sachan & Fickett 2025, Glamsterdam EIP-8037 2026, CFPB Circular 2022-03, EU AI Act 2024/1689).
- **Đầu ra**: `docs/lit_search.csv`, `docs/references/references_scff27.bib`.

---

### Giai đoạn B — Thực nghiệm Cốt lõi: Bất đồng Giải thích (`RQ1`) & Độ nhạy / Thao túng Tập nền (`RQ2`)
- **Thời hạn mục tiêu**: Chốt và đóng băng trước **G2 (`31/01/2027` — trước Tết `06/02/2027`)**
- **Thực nghiệm bao phủ**: `E3`, `E4`

#### Task B1 (`E3` — `RQ1`): Đo lường Bất đồng Lý do Từ chối trên Tập Rashomon (`1.168` hồ sơ HELOC)
- **Đầu vào**: Tập mô hình Rashomon $R(\varepsilon)$ từ `Task A3`, tập nền SHAP cố định trong `config.yaml`.
- **Công việc**:
  1. Viết `scripts/run_rq1_disagreement.py` tính SHAP (cùng tập nền cố định) cho toàn bộ mô hình trong $R(\varepsilon)$ trên `1.168` hồ sơ kiểm tra.
  2. Với mỗi mức $\varepsilon \in \{0.005, 0.01, 0.02\}$ và $k = 4$ (kiểm tra thêm độ bền với $k \in \{3, 4, 5\}$):
     - Đo **Predictive Ambiguity** (Marx et al., 2020): tỷ lệ hồ sơ trong `1.168` mẫu nhận quyết định duyệt/từ chối khác nhau giữa ít nhất 2 mô hình trong $R(\varepsilon)$.
     - Trên tập người bị từ chối (ở mô hình tham chiếu và ở ít nhất 1 mô hình trong $R(\varepsilon)$), đo:
       1. Tỷ lệ % người có tập `top-4` lý do khác nhau giữa ít nhất 2 mô hình (bất đồng tập hợp & bất đồng thứ tự).
       2. Độ chồng lấn **Jaccard** trung bình $\frac{|S_a \cap S_b|}{|S_a \cup S_b|}$ và độ trùng `top-k overlap` $\frac{|S_a \cap S_b|}{k}$ (tính cả trong cùng họ mô hình và khác họ mô hình `LR vs RF vs XGB`).
       3. Tương quan thứ hạng trung bình (Spearman / Kendall $\tau$) theo Krishna et al. (2022).
       4. **Khả năng "chọn giải thích" theo từng người**: số lượng lý do từ chối phân biệt tối đa $|\bigcup_{m \in R(\varepsilon)} S_m(x)|$ mà cùng một người vay $x$ có thể nhận được, và xác suất một đặc trưng bất tiện có thể bị loại khỏi `top-4` chỉ bằng cách đổi sang một mô hình hợp lệ khác trong $R(\varepsilon)$.
  3. Tính khoảng tin cậy 95% (bootstrap theo hồ sơ) cho tất cả các chỉ số.
- **Đầu ra**: `results/e3_rq1_summary.json`, `results/e3_rq1_per_applicant.csv`, `results/e3_rq1_pairwise.csv`, biểu đồ phân bố bất đồng theo người vay.

#### Task B2 (`E4` — `RQ2`): Độ nhạy theo Tập nền / Seed SHAP & Mô phỏng Chọn Tập nền Có chủ đích
- **Đầu vào**: Mô hình `XGBoost` được chọn theo `Validation AP`, phân loại đặc trưng `data/cards/heloc_features.csv`.
- **Công việc**:
  1. **Phần B2.1 — Biến thiên tự nhiên theo lần chạy & loại tập nền**:
     - Giữ cố định mô hình `XGBoost`; chạy interventional TreeSHAP (và so sánh thêm permutation/sampling SHAP theo Hwang et al., 2026) qua nhiều `shap_seed` và các chiến lược chọn tập nền từ tập train:
       - Mẫu ngẫu nhiên kích thước `{25, 50, 100, 200}` qua 10 seed
       - Tâm cụm `$k$-means` (`k = 50, 100`)
       - Chỉ gồm toàn bộ hồ sơ được duyệt (`Good-only background`)
       - Chỉ gồm toàn bộ hồ sơ bị từ chối (`Bad-only background`)
     - Đo tỷ lệ hồ sơ bị từ chối đổi `top-4` lý do, Jaccard overlap, và tỷ lệ lý do thuộc nhóm *immutable* (liên hệ phát hiện `77.3%` của Cheon et al.).
  2. **Phần B2.2 — Chọn tập nền có chủ đích để ẩn đặc trưng (Biased Background Attack theo Laberge et al., ICLR 2023)**:
     - Chọn các đặc trưng mục tiêu cần kiểm tra (ví dụ đặc trưng không thay đổi được / lịch sử nhạy cảm thường xuất hiện nhất trong `top-4`).
     - Mô phỏng người lập mô hình trọng số hóa / lấy mẫu tập nền có chủ đích từ dữ liệu train thật (không tạo điểm giả ngoài phân phối) dưới ràng buộc độ lệch phân phối tối đa (đo bằng khoảng cách Tổng biến thiên / Wasserstein / MMD so với tập train chuẩn) để đẩy đặc trưng mục tiêu ra khỏi `top-4`.
     - Báo cáo **tỷ lệ đẩy thành công (%)** theo mức lệch phân phối cho phép.
- **Đầu ra**: `results/e4_rq2_background_sensitivity.csv`, `results/e4_rq2_biased_background.csv`, `results/e4_rq2_summary.json`, hình biểu diễn độ nhạy & đường cong đánh đổi thao túng–độ lệch phân phối.

---

### Giai đoạn C — Giao thức Cam kết trước trên Chuỗi, Merkle Batching & Gas dưới Hardfork Amsterdam (`RQ3`)
- **Thời hạn mục tiêu**: Chốt mốc **G3 (`21/02/2027`)**
- **Thực nghiệm bao phủ**: `E5`, `E6` (+ `E7` nếu kịp tiến độ)

#### Task C1 (`E5` — `RQ3`): Nâng cấp Giao thức Pre-commitment & Gom lô Cây Merkle
- **Đầu vào**: `src/credit_audit/records.py`, `contracts/DecisionRegistry.vy`, kết quả `E3` & `E4`.
- **Công việc**:
  1. **Chuẩn hóa Cam kết Cấu hình Trước đợt chấm (`Pre-commitment Hash`)**:
     $$h_{\text{cfg}} = \mathrm{SHA256}\big(\mathrm{canonical}(\text{model\_sha256} \parallel \text{background\_sha256} \parallel \text{explainer\_config} \parallel \text{seed} \parallel k)\big)$$
     Neo $h_{\text{cfg}}$ lên chuỗi **trước khi chấm bất kỳ hồ sơ nào của đợt đánh giá**.
  2. **Chuẩn hóa Bản ghi Quyết định & Cây Merkle theo lô**:
     - Mỗi hồ sơ $i$ có lá Merkle $l_i = \mathrm{SHA256}(\texttt{0x00} \parallel \text{decision\_id}_i \parallel h_{r,i} \parallel h_{\text{cfg}})$ (dùng domain separation `0x00` cho lá và `0x01` cho nút trong để chống tấn công second-preimage).
     - Mở rộng hợp đồng Vyper (hoặc tạo `PreCommittedDecisionRegistry.vy` kế thừa kiểm thử cũ) với:
       - `register_config(config_id, config_hash)` (append-only, khóa cấu hình trước đợt chấm)
       - `register_record(decision_id, record_hash, config_id)` (ghi lẻ)
       - `register_batch(batch_id, merkle_root, batch_size, config_id)` (gom lô `{1, 16, 128, 1024}`)
       - Hàm xác minh nhánh Merkle (`Merkle proof verification` off-chain + view helper).
  3. **Định lượng Hiệu quả Bảo mật theo Mô hình Đe dọa (`RQ3`)**:
     - Phân tích và tính số liệu cụ thể từ `E3–E4` cho 3 kịch bản:
       1. *Chọn mô hình / tập nền riêng sau khi thấy từng hồ sơ (per-applicant post-hoc shopping)* → **Bị chặn 100%** sau khi neo $h_{\text{cfg}}$.
       2. *Chọn 1 cấu hình cố định cho toàn bộ đợt chấm trước khi neo (global pre-commitment selection)* → Không bị chặn bởi blockchain, nhưng mất hoàn toàn bậc tự do chọn theo từng người; định lượng chính xác mức giảm số lượng bộ lý do có thể gán cho mỗi hồ sơ (từ $M$ bộ khả dĩ xuống 1 bộ cố định cho cả đợt, và tỷ lệ thành công đẩy đặc trưng giảm bao nhiêu khi bị buộc dùng chung 1 tập nền cho toàn bộ `1.168` người).
       3. *Sửa bản ghi quyết định/giải thích sau khi đã chấm* → **Bị phát hiện 100%** qua đối chiếu $h_{r,i}$ / Merkle proof (kết nối với sanity check `200/200` của Tuần 5).
- **Đầu ra**: Hợp đồng Vyper hỗ trợ pre-commitment + Merkle batching, module Python Merkle proof + unit tests, `results/e5_rq3_threat_reduction.csv`, `results/e5_rq3_summary.json`.

#### Task C2 (`E6`): Đối chiếu Gas dưới Hardfork `cancun` vs. `amsterdam` (Glamsterdam / EIP-8037)
- **Đầu vào**: Hợp đồng Vyper, Anvil (Foundry hỗ trợ `--hardfork amsterdam`), dữ liệu Sepolia `351,367 gas` đã thu thập.
- **Công việc**:
  1. Kiểm tra/cập nhật phiên bản `anvil` hỗ trợ cờ `--hardfork amsterdam` (luật EIP-8037 định giá lại thao tác tạo state, kích hoạt trên Sepolia từ `06/10/2026`).
  2. Chạy đo gas tự động cho `register_config`, `register_record` (ghi lẻ) và `register_batch` với kích thước lô `{1, 16, 128, 1024}` dưới **cả hai hardfork `cancun` và `amsterdam`**.
  3. Tính **gas bình quân trên mỗi hồ sơ (`gas / decision`)** ở từng kích thước lô và đối chiếu trực tiếp với con số thực nghiệm `351,367 gas` trên Sepolia.
- **Đầu ra**: `results/e6_gas_cancun_vs_amsterdam.csv`, `results/e6_gas_summary.json`.

#### Task C3 (`E7` — *Tùy chọn nếu kịp tiến độ trước `21/02/2027`*): Kiểm tra Tổng quát hóa `RQ1` trên Tập `S2`
- **Đầu vào**: Chọn **1 tập `S2`** thuộc bài gốc Cheon et al. (`german_uci144` / bản Cheon German Credit `n = 1.000`, hoặc `Give Me Some Credit` bản xử lý sạch của Cheon `n = 120.268`).
- **Công việc**: Lặp lại gọn quy trình `E2 + E3` (`RQ1`: bất đồng `top-4` lý do giữa các mô hình trong tập Rashomon với tập nền cố định) để xuất 1 hình / 1 bảng phụ kiểm chứng tính tổng quát.
- **Đầu ra**: `results/e7_secondary_dataset_rq1.csv`, 1 hình phụ cho mục Discussion / Generalization.

---

### Giai đoạn D — Viết lại Bản thảo 10 Trang Springer LNNS & Đóng gói Nộp bài
- **Thời hạn mục tiêu**: Chốt bản thảo phản biện nội bộ tại **G4 (`01/03/2027`)**

#### Task D1: Tái cấu trúc `main.tex` theo Đề cương 6 Mục (10 Trang LNNS)
1. **Section 1 — Introduction (~1.0 trang)**: Nghĩa vụ pháp lý nêu lý do từ chối cụ thể (CFPB Circular 2022-03, EU AI Act Annex III point 5(b) — áp dụng `02/12/2027`), hiệu ứng Rashomon trên bài toán tín dụng, phát biểu `RQ1–RQ3` và đóng góp `C1–C3`.
2. **Section 2 — Related Work (~1.0 trang)**: 4 nhóm công trình (Model multiplicity & Rashomon; Explanation disagreement & SHAP multiplicity; Post-hoc explanation manipulation / fairwashing; Blockchain provenance & AI auditing — đối chiếu ProvChain và Sachan & Fickett 2025).
3. **Section 3 — Setting and Threat Model (~1.25 trang)**: Dữ liệu FICO HELOC & tái lập Cheon et al., định nghĩa tập Rashomon $R(\varepsilon)$, và mô hình đe dọa rõ ràng (*ai chọn gì, vào thời điểm nào: trước cam kết, sau khi thấy hồ sơ, hay sửa hậu kiểm*).
4. **Section 4 — Explanation Disagreement under Multiplicity (~2.5 trang)**: Kết quả thực nghiệm `E2`, `E3` (`RQ1` — bất đồng giữa các mô hình theo từng người bị từ chối) và `E4` (`RQ2` — độ nhạy tập nền & mức đẩy đặc trưng khỏi `top-4`).
5. **Section 5 — On-Chain Pre-Commitment and Batch Cost (~2.0 trang)**: Giao thức cam kết $h_{\text{cfg}}$ + Merkle batching, kết quả `E5` (`RQ3` — phần chọn giải thích bị chặn vs. còn lại), và `E6` (bảng chi phí gas lẻ vs. lô `{1, 16, 128, 1024}` dưới `cancun` và `amsterdam` + đối chiếu Sepolia `351,367 gas`).
6. **Section 6 — Discussion, Limitations, and Conclusion (~1.25 trang)**: Ý nghĩa thực tiễn, kết quả mở rộng `E7` (nếu có), đúng **1 câu** báo cáo kiểm tra sanity check `200/200 vs. 0/200`, giới hạn của cơ chế cam kết trước, và liên kết mã nguồn + dữ liệu tái lập.

#### Task D2: Kiểm toán Tái lập & Rà soát Ngôn từ trước khi Nộp
- Kiểm tra mọi con số trong `main.tex` đều trỏ về đúng tệp CSV/JSON trong `results/` và mã git commit đã đóng băng.
- Rà soát toàn văn theo danh sách kiểm tra cách diễn đạt ở Mục 1.3 và xác nhận đóng góp tác giả / xung đột lợi ích.

---

## 3. Bảng Tóm tắt Mốc Nghiệm thu & Phân công Gợi ý

| Mốc | Hạn chót | Hạng mục bắt buộc hoàn thành | Vai trò phụ trách chính (gợi ý theo phân công nhóm) |
|---|---|---|---|
| **Tuần 14–20/12** | `20/12/2026` | `Task A1` (`results/raw/`), `Task A4` (Pilot `RQ1` trên 3 mô hình HELOC đã chốt), tạm dừng UI | Trần Hùng Vĩ (Data/Raw), Phạm Quốc Vinh (Models), Lê Từ Nhân (SHAP) |
| **G1 — Dữ liệu** | `27/12/2026` | Hoàn tất `Task A1–A5`: `results/raw/`, `data/cards/heloc.md`, `results/rashomon_set.csv` (`E2`), `docs/lit_search.csv`, `references.bib` | Cả nhóm (Vĩ: Data card; Vinh: Rashomon set; Nhân: Lit search & Bib) |
| **G2 — Kết quả** | `31/01/2027` | Đóng băng `Task B1` (`E3` — `RQ1`) và `Task B2` (`E4` — `RQ2`) trên `1.168` hồ sơ HELOC | Lê Từ Nhân & Phạm Quốc Vinh (SHAP disagreement & biased background) |
| **G3 — Phát hiện** | `21/02/2027` | Hoàn tất `Task C1` (`E5` — Pre-commitment & Merkle batching), `Task C2` (`E6` — Gas Cancun vs. Amsterdam); `Task C3` (`E7` nếu kịp) | Trần Đình Duy (Vyper/Merkle), Trần Quốc Hải (Web3/Anvil Amsterdam), Nguyễn Văn Nguyên (Pipeline CLI & kiểm thử tái lập) |
| **G4 — Bản thảo** | `01/03/2027` | Hoàn tất `Task D1–D2`: Bản thảo tiếng Anh 10 trang Springer LNNS + gói `results/` & commit hoàn chỉnh để phản biện nội bộ | Toàn bộ 6 thành viên |
