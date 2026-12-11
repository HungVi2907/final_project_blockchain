"""Task B5 — Generate publication-ready Springer LNNS vector (.pdf) and 300-DPI (.png)
figures summarizing E3 (RQ1) and E4 (RQ2) for Milestone G2 (uses only stdlib + numpy + matplotlib).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
FIG_DIR = RESULTS_DIR / "figures"

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.labelsize": 9.5,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "legend.fontsize": 8.0,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.dpi": 300,
})

C_NAVY = "#1B365D"
C_TEAL = "#2A7B88"
C_AMBER = "#C87A19"
C_CRIMSON = "#B23A48"
C_SLATE = "#64748B"


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def save_fig(fig: plt.Figure, stem: str) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_DIR / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / f"{stem}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_rq1_disagreement() -> None:
    s = json.loads((RESULTS_DIR / "e3_rq1_summary.json").read_text(encoding="utf-8"))
    per_app = read_csv_rows(RESULTS_DIR / "e3_rq1_per_applicant.csv")

    eps_keys = ["0.005", "0.01", "0.02"]
    labels = [f"$\\varepsilon={e}$\n($n={s['results_by_epsilon'][e]['n_models']}$)" for e in eps_keys]

    f43_top4 = [s["results_by_epsilon"][e]["features_43_k4"]["denied_by_at_least_one"]["any_topk_set_disagreement_rate"] * 100 for e in eps_keys]
    f43_top1 = [s["results_by_epsilon"][e]["features_43_k4"]["denied_by_at_least_one"]["any_top1_disagreement_rate"] * 100 for e in eps_keys]
    c14_top4 = [s["results_by_epsilon"][e]["concepts_14_k4"]["denied_by_at_least_one"]["any_topk_set_disagreement_rate"] * 100 for e in eps_keys]
    c14_top1 = [s["results_by_epsilon"][e]["concepts_14_k4"]["denied_by_at_least_one"]["any_top1_disagreement_rate"] * 100 for e in eps_keys]
    amb_f1 = [s["results_by_epsilon"][e]["predictive_multiplicity_val_f1_threshold"]["decision_ambiguity_rate"] * 100 for e in eps_keys]
    amb_mr = [s["results_by_epsilon"][e]["predictive_multiplicity_matched_denial_rate_control"]["decision_ambiguity_rate"] * 100 for e in eps_keys]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.1))

    x = np.arange(len(eps_keys))
    w = 0.14
    bars = [
        (f43_top4, "Top-4 set diff (43 feat)", C_NAVY),
        (c14_top4, "Top-4 set diff (14 concepts)", C_TEAL),
        (f43_top1, "#1 reason diff (43 feat)", C_CRIMSON),
        (c14_top1, "#1 reason diff (14 concepts)", C_AMBER),
        (amb_f1, "Decision amb. (Val-F1)", C_SLATE),
        (amb_mr, "Decision amb. (matched rate)", "#94A3B8"),
    ]
    offsets = np.linspace(-2.5 * w, 2.5 * w, len(bars))
    for offset, (vals, lbl, col) in zip(offsets, bars):
        rects = ax1.bar(x + offset, vals, width=w, label=lbl, color=col, edgecolor="white", linewidth=0.4)
        for r in rects:
            h = r.get_height()
            ax1.text(r.get_x() + r.get_width() / 2, h + 1.2, f"{h:.0f}", ha="center", va="bottom", fontsize=6.5)

    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.set_ylim(0, 114)
    ax1.set_ylabel("Percentage of applicants (%)")
    ax1.set_title("(a) Multiplicity & Top-4 Denial-Reason Disagreement")
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.legend(ncol=2, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.18))

    data_43 = [
        np.array([int(r["distinct_reasons_union"]) for r in per_app if float(r["epsilon"]) == float(e) and r["granularity"] == "features_43"])
        for e in eps_keys
    ]
    data_14 = [
        np.array([int(r["distinct_reasons_union"]) for r in per_app if float(r["epsilon"]) == float(e) and r["granularity"] == "concepts_14"])
        for e in eps_keys
    ]

    pos_43 = x - 0.18
    pos_14 = x + 0.18
    bp1 = ax2.boxplot(data_43, positions=pos_43, widths=0.30, patch_artist=True, showfliers=False, medianprops={"color": "white", "linewidth": 1.4})
    bp2 = ax2.boxplot(data_14, positions=pos_14, widths=0.30, patch_artist=True, showfliers=False, medianprops={"color": "white", "linewidth": 1.4})
    for b in bp1["boxes"]:
        b.set_facecolor(C_NAVY)
        b.set_alpha(0.88)
    for b in bp2["boxes"]:
        b.set_facecolor(C_TEAL)
        b.set_alpha(0.88)

    ax2.axhline(4, color=C_CRIMSON, linestyle=":", linewidth=1.1, label="Fixed top-4 (no shopping = 4)")
    ax2.plot([], [], color=C_NAVY, linewidth=6, label="43 binary/numeric features")
    ax2.plot([], [], color=C_TEAL, linewidth=6, label="14 raw credit-bureau concepts")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels)
    ax2.set_ylim(3.3, 15.8)
    ax2.set_ylabel("Distinct denial reasons available $|\\bigcup_m S_m(x)|$")
    ax2.set_title("(b) Per-Applicant Reason Shopping Capacity")
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.legend(frameon=False, loc="upper left")

    fig.tight_layout()
    save_fig(fig, "fig_rq1_rashomon_disagreement")


def plot_rq1_pairwise_heatmap() -> None:
    pw = read_csv_rows(RESULTS_DIR / "e3_rq1_pairwise.csv")
    fams = ["LR", "RF", "XGBoost"]

    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.6), gridspec_kw={"wspace": 0.36})
    for ax, gran, title in (
        (axes[0], "features_43", "(a) 43 Model Features ($\\varepsilon=0.01$)"),
        (axes[1], "concepts_14", "(b) 14 Raw Bureau Concepts ($\\varepsilon=0.01$)"),
    ):
        g = {r["pair_group"]: float(r["mean_jaccard"]) for r in pw if float(r["epsilon"]) == 0.01 and r["granularity"] == gran}
        mat = np.zeros((3, 3), dtype=float)
        for i, f1 in enumerate(fams):
            for j, f2 in enumerate(fams):
                key = "_vs_".join(sorted((f1, f2)))
                mat[i, j] = g[key]
        im = ax.imshow(mat, vmin=0.50, vmax=1.0, cmap="YlGnBu")
        ax.set_xticks(range(3))
        ax.set_yticks(range(3))
        ax.set_xticklabels(fams)
        ax.set_yticklabels(fams)
        ax.set_title(title)
        for i in range(3):
            for j in range(3):
                col = "white" if mat[i, j] > 0.78 else "black"
                ax.text(j, i, f"{mat[i, j]:.3f}", ha="center", va="center", color=col, fontweight="bold", fontsize=9.5)

    cbar = fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.86, label="Mean Pairwise Top-4 Jaccard Similarity")
    cbar.ax.tick_params(labelsize=8)
    save_fig(fig, "fig_rq1_pairwise_jaccard")


def plot_rq2_sensitivity_and_attack() -> None:
    s = json.loads((RESULTS_DIR / "e4_rq2_summary.json").read_text(encoding="utf-8"))
    atk = read_csv_rows(RESULTS_DIR / "e4_rq2_biased_background.csv")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.3))

    order_strats = [
        ("random_200", "Random (n=200)"),
        ("random_100", "Random (n=100)"),
        ("random_50", "Random (n=50)"),
        ("random_25", "Random (n=25)"),
        ("good_only_100", "Good-only (n=100)"),
        ("good_only_all", "Good-only (all)"),
        ("bad_only_all", "Bad-only (all)"),
        ("bad_only_100", "Bad-only (n=100)"),
        ("kmeans_100", "k-means (k=100)"),
        ("kmeans_50", "k-means (k=50)"),
        ("tree_path_dependent", "Tree-path-dep."),
    ]
    by_s = {r["strategy"]: r for r in s["natural_background_sensitivity_by_strategy"]}
    y_labels = [lbl for _, lbl in order_strats]
    v43 = [by_s[k]["feat43_top4_change_mean"] * 100 for k, _ in order_strats]
    v14 = [by_s[k]["concept14_top4_change_mean"] * 100 for k, _ in order_strats]

    y = np.arange(len(y_labels))
    h = 0.36
    ax1.barh(y - h / 2, v43, height=h, color=C_NAVY, label="43 model features")
    ax1.barh(y + h / 2, v14, height=h, color=C_TEAL, label="14 raw concepts")
    ax1.set_yticks(y)
    ax1.set_yticklabels(y_labels)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 108)
    ax1.set_xlabel("Denied applicants changing top-4 reasons (%)")
    ax1.set_title("(a) Natural Background Sensitivity (Locked XGBoost)")
    ax1.grid(axis="x", linestyle="--", alpha=0.35)
    ax1.legend(ncol=2, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.18))

    seen = []
    for r in atk:
        t = r["target_feature"]
        if t not in seen:
            seen.append(t)
    # Plot 4 representative targets: ExtRisk>=80, NoDelqEver, ExtRisk>=70, ExternalRiskEstimate (concept)
    pick = [t for t in ("ExternalRiskEstimate_geq_80", "NoDelqEver", "ExternalRiskEstimate_geq_70", "ExternalRiskEstimate") if t in seen]
    palette = [C_CRIMSON, C_NAVY, C_AMBER, C_TEAL]
    for tgt, col in zip(pick, palette):
        sub = sorted([r for r in atk if r["target_feature"] == tgt], key=lambda r: float(r["tv_budget_delta"]))
        xs = [float(r["tv_budget_delta"]) for r in sub]
        y_per = [float(r["per_applicant_success_rate"]) * 100 for r in sub]
        y_glob = [float(r["global_precommitted_success_rate"]) * 100 for r in sub]
        short = tgt.replace("ExternalRiskEstimate", "ExtRisk").replace("_geq_", ">=")
        if tgt == "ExternalRiskEstimate":
            short = "ExtRisk (concept)"
        ax2.plot(xs, y_per, marker="o", linewidth=1.8, color=col, label=f"{short} (uncommitted)")
        ax2.plot(xs, y_glob, marker="s", linestyle="--", linewidth=1.3, alpha=0.85, color=col, label=f"{short} (pre-committed)")

    ax2.set_xlabel("Total Variation distribution-shift budget $\\delta$")
    ax2.set_ylabel("Displacement success rate out of top-4 (%)")
    ax2.set_ylim(-3, 106)
    ax2.set_title("(b) Biased Background Attack: Uncommitted vs. Pre-Committed")
    ax2.grid(True, linestyle="--", alpha=0.35)
    ax2.legend(fontsize=7.0, ncol=2, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.18))

    fig.tight_layout()
    save_fig(fig, "fig_rq2_background_and_attack")


def main() -> None:
    plot_rq1_disagreement()
    plot_rq1_pairwise_heatmap()
    plot_rq2_sensitivity_and_attack()
    print(f"Generated figures in {FIG_DIR}:")
    for p in sorted(FIG_DIR.glob("*")):
        print(" ", p.name)


if __name__ == "__main__":
    main()
