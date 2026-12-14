# Scripts Vận hành & Thực nghiệm (`scripts/`)

Thư mục chứa các CLI script triển khai DApp, chuẩn bị dữ liệu, chạy thực nghiệm nghiên cứu và xuất biểu đồ báo cáo.

## 1. Triển khai DApp & Ví Sepolia
| Script | Vai trò |
|---|---|
| `generate_sepolia_wallet.py` | Tạo ví Sepolia mới và ghi vào `.env` cục bộ (`--write-env`). |
| `deploy_v2_sepolia.py` | Kiểm tra preflight (`--preflight`), deploy `PreCommittedDecisionRegistry.vy`, gọi `register_config` ban đầu, xuất `deployments/sepolia_v2.json` và seed bảng `configs` trên Supabase. |

## 2. Dữ liệu & Huấn luyện Baseline
| Script | Vai trò |
|---|---|
| `download_german_uci144.py`, `download_taiwan.py` | Tải dữ liệu thô German Credit và Taiwan Credit từ UCI. |
| `taiwan_smoke.py`, `role_b_smoke.py` | Chạy kiểm tra nhanh pipeline ML + bản ghi. |
| `train_heloc_standard.py`, `audit_retrained_heloc.py`, `explain_retrained_heloc.py` | Huấn luyện, chọn mô hình chuẩn FICO HELOC (`LR`/`RF`/`XGB`) và kiểm toán SHAP. |
| `run_multidataset_prediction.py`, `package_final_predictions.py` | Chạy benchmark dự đoán trên 4 bộ dữ liệu và đóng gói `final_prediction_results/`. |
| `replicate_cheon.py`, `compare_cheon_results.py`, `german_credit_robustness.py`, `heloc_training.py`, `heloc_shap_sensitivity.py` | Tái lập kết quả Cheon et al. (ICLR 2025) và kiểm tra độ nhạy lịch sử. |

## 3. Thực nghiệm Nghiên cứu (`E1–E8`) & Đóng gói
| Script | Vai trò |
|---|---|
| `run_phase_a_e1_and_datacard.py`, `build_rashomon_set.py`, `run_pilot_rq1.py` | Phase A (`E1`, `E2`): chuẩn hóa raw, dựng tập Rashomon HELOC (`123` fits) và chạy pilot `RQ1`. |
| `compute_rashomon_shap.py`, `run_e3_rq1_analysis.py`, `run_e4_rq2.py` | Phase B (`E3`, `E4`): đo bất đồng `RQ1` và độ nhạy / tấn công tập nền `RQ2` trên HELOC. |
| `run_e5_rq3_threat_audit.py`, `run_e6_gas_hardforks.py`, `run_e7_german_rq1.py` | Phase C (`E5–E7`): định lượng giảm mối đe dọa `RQ3`, đo gas Anvil (`cancun` vs `amsterdam`), và `RQ1` German Credit. |
| `run_e8_multidataset_rq1_rq2.py`, `modal_run_e8.py` | Chạy song song trên **Modal** (3 container 8 vCPU) hoàn thiện `RQ1 + RQ2` cho đủ 4/4 dataset. |
| `build_phase_b_figures.py`, `build_phase_c_figures.py`, `build_springer_figures.py`, `build_short_results_pdf.py`, `package_phase_b_g2.py`, `package_phase_c_g3.py` | Vẽ biểu đồ LNCS và đóng gói các mốc kết quả đã khóa (`G2`, `G3`). |
