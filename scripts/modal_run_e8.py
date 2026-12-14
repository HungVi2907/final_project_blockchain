"""Run E8 RQ1+RQ2 in parallel across 3 Modal CPU containers (8 vCPU, 16 GB RAM each)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

import modal
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"

app = modal.App("superbells-e8-multidataset")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "numpy>=1.26,<2.3",
        "pandas>=2.2,<3",
        "scikit-learn>=1.5,<2",
        "xgboost>=2.1,<4",
        "scipy>=1.11,<2",
        "shap>=0.46,<1",
        "xlrd>=2,<3",
    )
    .add_local_file(
        str(ROOT / "scripts" / "run_e8_multidataset_rq1_rq2.py"),
        "/app/run_e8_multidataset_rq1_rq2.py",
    )
    .add_local_file(
        str(ROOT / "src" / "credit_audit" / "data.py"),
        "/app/credit_audit/data.py",
    )
    .add_local_file(
        str(ROOT / "data" / "raw" / "german_uci144" / "german.data"),
        "/data/german.data",
    )
    .add_local_file(
        str(ROOT / "data" / "raw" / "default of credit card clients.xls"),
        "/data/taiwan.xls",
    )
    .add_local_file(
        str(ROOT / "artifacts" / "cheon_iclr2025" / "research" / "iclr2025" / "data" / "givemecredit" / "givemecredit_raw.csv"),
        "/data/givemecredit_raw.csv",
    )
)


@app.function(image=image, cpu=8.0, memory=16384, timeout=1800)
def remote_german_rq2() -> dict:
    import sys as _sys
    import warnings

    _sys.path.insert(0, "/app")
    import run_e8_multidataset_rq1_rq2 as e8

    warnings.filterwarnings("ignore", category=UserWarning)
    e8._install_shap_xgb_compat()
    print("[Modal] Starting german_uci144 RQ2...", flush=True)
    res = e8.run_german_rq2_only(Path("/data/german.data"))
    print(f"[Modal] Finished german_uci144 RQ2 (denied={res['total_denied_test']})", flush=True)
    return res


@app.function(image=image, cpu=8.0, memory=16384, timeout=1800)
def remote_taiwan_rq1_rq2() -> dict:
    import sys as _sys

    _sys.path.insert(0, "/app")
    import run_e8_multidataset_rq1_rq2 as e8

    print("[Modal] Starting taiwan_uci350 RQ1+RQ2...", flush=True)
    res = e8.run_taiwan_task(Path("/data/taiwan.xls"))
    print(f"[Modal] Finished taiwan_uci350 in {res['elapsed_seconds']}s", flush=True)
    return res


@app.function(image=image, cpu=8.0, memory=16384, timeout=3600)
def remote_givemecredit_rq1_rq2() -> dict:
    import sys as _sys

    _sys.path.insert(0, "/app")
    import run_e8_multidataset_rq1_rq2 as e8

    print("[Modal] Starting givemecredit RQ1+RQ2...", flush=True)
    res = e8.run_givemecredit_task(Path("/data/givemecredit_raw.csv"))
    print(f"[Modal] Finished givemecredit in {res['elapsed_seconds']}s", flush=True)
    return res


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


@app.local_entrypoint()
def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    print("Spawning 3 parallel Modal containers (8 vCPU, 16 GB each)...", flush=True)
    f_german = remote_german_rq2.spawn()
    f_taiwan = remote_taiwan_rq1_rq2.spawn()
    f_gmc = remote_givemecredit_rq1_rq2.spawn()

    german_rq2 = f_german.get()
    (RESULTS_DIR / "e8_part_german_rq2.json").write_text(json.dumps(german_rq2, indent=2) + "\n", encoding="utf-8")
    print("[Local] Saved german_uci144 RQ2.", flush=True)

    taiwan_res = f_taiwan.get()
    (RESULTS_DIR / "e8_part_taiwan.json").write_text(json.dumps(taiwan_res, indent=2) + "\n", encoding="utf-8")
    print("[Local] Saved taiwan_uci350 RQ1+RQ2.", flush=True)

    gmc_res = f_gmc.get()
    (RESULTS_DIR / "e8_part_givemecredit.json").write_text(json.dumps(gmc_res, indent=2) + "\n", encoding="utf-8")
    print("[Local] Saved givemecredit RQ1+RQ2.", flush=True)

    german_rq1 = json.loads((RESULTS_DIR / "e7_german_rq1_summary.json").read_text(encoding="utf-8"))
    summary = {
        "experiment": "Task_E8_MultiDataset_RQ1_and_RQ2_Modal",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": _git_commit(),
        "german_uci144": {"rq1_from_e7": german_rq1["results_by_epsilon"], "rq2": german_rq2},
        "taiwan_uci350": taiwan_res,
        "givemecredit": gmc_res,
    }
    out_json = RESULTS_DIR / "e8_multidataset_rq1_rq2_summary.json"
    out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    rq1_rows = []
    for ds_id, res in (("taiwan_uci350", taiwan_res), ("givemecredit", gmc_res)):
        for eps_str, r in res["rq1_by_epsilon"].items():
            da = r["evaluated_denied_any"]
            du = r["evaluated_unanimously_denied"]
            rq1_rows.append({
                "dataset_id": ds_id,
                "epsilon": eps_str,
                "n_models": r["n_models"],
                "lr": r["by_family"]["LR"],
                "rf": r["by_family"]["RF"],
                "xgb": r["by_family"]["XGBoost"],
                "decision_ambiguity_rate": r["decision_ambiguity_rate_full_test"],
                "denied_any_n": da["n_profiles"],
                "denied_any_top4_diff": da["any_top4_set_disagreement_rate"],
                "denied_any_top1_diff": da["any_top1_disagreement_rate"],
                "jaccard_within": da.get("mean_pairwise_jaccard_within_family"),
                "jaccard_cross": da.get("mean_pairwise_jaccard_cross_family"),
                "unanimous_n": du["n_profiles"],
                "unanimous_top4_diff": du.get("any_top4_set_disagreement_rate"),
            })
    pd.DataFrame(rq1_rows).to_csv(RESULTS_DIR / "e8_multidataset_rq1_summary.csv", index=False)

    rq2_rows = []
    for rq2_obj in (german_rq2, taiwan_res["rq2"], gmc_res["rq2"]):
        for row in rq2_obj["targeted_attack"]:
            rq2_rows.append({"dataset_id": rq2_obj["dataset_id"], **row})
    pd.DataFrame(rq2_rows).to_csv(RESULTS_DIR / "e8_multidataset_rq2_summary.csv", index=False)

    print(f"\nSaved E8 results -> {out_json}", flush=True)
    for row in rq1_rows:
        print(
            f"  [RQ1] {row['dataset_id']:14s} eps={row['epsilon']} models={row['n_models']:2d} "
            f"amb={row['decision_ambiguity_rate']:.2%} top4_diff={row['denied_any_top4_diff']:.2%} "
            f"j_within={row['jaccard_within']} j_cross={row['jaccard_cross']}",
            flush=True,
        )
    for rq2_obj in (german_rq2, taiwan_res["rq2"], gmc_res["rq2"]):
        r100 = next(s for s in rq2_obj["sensitivity"] if s["regime"] == "random_100")
        t10 = [a for a in rq2_obj["targeted_attack"] if a["tv_budget_delta"] == 0.10]
        t10_str = ", ".join(f"{a['target_feature']}: {a['per_profile_rate']:.1%} vs {a['global_rate']:.1%}" for a in t10)
        print(
            f"  [RQ2] {rq2_obj['dataset_id']:14s} n_denied={rq2_obj['evaluated_denied_profiles']} "
            f"rand100_diff={r100['top4_set_change_rate']:.2%} | TV=0.10: {t10_str}",
            flush=True,
        )
