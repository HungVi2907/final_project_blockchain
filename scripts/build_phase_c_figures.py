"""Task C5 — Generate publication-ready Springer LNNS vector (.pdf) and 300-DPI (.png)
figures for Phase C (E5, E6, E7) using only stdlib + numpy + matplotlib.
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


def plot_e6_gas_merkle_hardforks() -> None:
    s = json.loads((RESULTS_DIR / "e6_gas_summary.json").read_text(encoding="utf-8"))
    rows = s["summary_rows"]

    def get_gas(hf: str, contract: str, op: str) -> float:
        for r in rows:
            if r["hardfork"] == hf and r["contract"] == contract and r["operation"] == op:
                return float(r["median_gas_per_decision"])
        raise KeyError((hf, contract, op))

    def get_gas_incl_cfg(hf: str, op: str) -> float:
        for r in rows:
            if r["hardfork"] == hf and r["contract"] == "PreCommittedDecisionRegistry" and r["operation"] == op:
                return float(r["median_gas_per_decision_incl_config"])
        raise KeyError((hf, op))

    batch_sizes = [1, 16, 128, 1024]
    x = np.arange(len(batch_sizes))

    cancun_batch = [get_gas("cancun", "PreCommittedDecisionRegistry", f"register_batch_{b}") for b in batch_sizes]
    amst_batch = [get_gas("amsterdam", "PreCommittedDecisionRegistry", f"register_batch_{b}") for b in batch_sizes]
    amst_incl_cfg = [get_gas_incl_cfg("amsterdam", f"register_batch_{b}") for b in batch_sizes]

    leg_cancun = get_gas("cancun", "DecisionRegistry", "register_record")
    leg_amst = get_gas("amsterdam", "DecisionRegistry", "register_record")
    sepolia_ref = float(s["sepolia_reference_gas"]["register_record"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.0))

    # Panel (a): Legacy single-write reconciliation (Cancun vs Amsterdam vs Sepolia)
    bars_x = np.arange(3)
    vals_a = [leg_cancun, leg_amst, sepolia_ref]
    cols_a = [C_NAVY, C_CRIMSON, C_AMBER]
    lbls_a = ["Anvil\n(Cancun)", "Anvil\n(Amsterdam)", "Sepolia\n(90 receipts)"]
    rects = ax1.bar(bars_x, vals_a, width=0.52, color=cols_a, edgecolor="white", linewidth=0.5)
    for r in rects:
        h = r.get_height()
        ax1.text(r.get_x() + r.get_width() / 2, h + 7000, f"{int(h):,}", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    ax1.set_xticks(bars_x)
    ax1.set_xticklabels(lbls_a)
    ax1.set_ylim(0, 415000)
    ax1.set_ylabel("Median gas per single registration")
    ax1.set_title("(a) EIP-8037 Gas Reconciliation (DecisionRegistry)")
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    # Panel (b): Amortized gas per decision across Merkle batch sizes (log scale)
    ax2.plot(x, amst_batch, marker="o", linewidth=2.0, color=C_CRIMSON, label="Amsterdam batch only")
    ax2.plot(x, amst_incl_cfg, marker="s", linestyle="--", linewidth=1.4, color=C_AMBER, label="Amsterdam batch + config")
    ax2.plot(x, cancun_batch, marker="^", linewidth=1.8, color=C_NAVY, label="Cancun batch only")
    ax2.axhline(sepolia_ref, color=C_SLATE, linestyle=":", linewidth=1.2, label=f"Sepolia single write ({int(sepolia_ref):,})")

    for xi, ya, yc in zip(x, amst_batch, cancun_batch):
        ax2.annotate(f"{ya:,.0f}", (xi, ya), textcoords="offset points", xytext=(0, -12), ha="center", fontsize=7.5, color=C_CRIMSON)
        ax2.annotate(f"{yc:,.0f}", (xi, yc), textcoords="offset points", xytext=(0, -12), ha="center", fontsize=7.5, color=C_NAVY)

    ax2.set_yscale("log")
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"N={b}" for b in batch_sizes])
    ax2.set_ylim(60, 1.5e6)
    ax2.set_xlabel("Merkle batch size (decisions per on-chain root)")
    ax2.set_ylabel("Amortized gas per decision (log scale)")
    ax2.set_title("(b) Pre-Committed Merkle Batching Amortization")
    ax2.grid(True, which="both", linestyle="--", alpha=0.30)
    ax2.legend(frameon=False, loc="lower left", fontsize=7.8)

    fig.tight_layout()
    save_fig(fig, "fig_rq3_gas_merkle_hardforks")


def plot_e5_threat_and_audit() -> None:
    s5 = json.loads((RESULTS_DIR / "e5_rq3_summary.json").read_text(encoding="utf-8"))
    e3 = json.loads((RESULTS_DIR / "e3_rq1_summary.json").read_text(encoding="utf-8"))
    atk = read_csv_rows(RESULTS_DIR / "e4_rq2_biased_background.csv")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.1))

    # Panel (a): Uncommitted vs Pre-committed shopping freedom (RQ1 & RQ2)
    r010 = e3["results_by_epsilon"]["0.01"]["features_43_k4"]["denied_by_at_least_one"]["any_topk_set_disagreement_rate"] * 100
    r010_imm = e3["results_by_epsilon"]["0.01"]["features_43_k4"]["denied_by_at_least_one"]["immutable_shopping_shift"]["can_drop_at_least_one_anchor_immutable_rate"] * 100

    def get_atk(tgt: str, delta: float) -> tuple[float, float]:
        for r in atk:
            if r["target_feature"] == tgt and float(r["tv_budget_delta"]) == delta:
                return float(r["per_applicant_success_rate"]) * 100, float(r["global_precommitted_success_rate"]) * 100
        raise KeyError((tgt, delta))

    nodelq_u, nodelq_p = get_atk("NoDelqEver", 0.10)
    ext80_u, ext80_p = get_atk("ExternalRiskEstimate_geq_80", 0.10)
    ext60_u, ext60_p = get_atk("ExternalRiskEstimate_geq_60", 0.50)

    cats = ["Model\nTop-4 diff\n(ε=0.01)", "Model\nImmut. drop\n(ε=0.01)", "BG attack\nNoDelqEver\n(δ=0.1)", "BG attack\nExtRisk≥80\n(δ=0.1)", "BG attack\nExtRisk≥60\n(δ=0.5)"]
    u_vals = [r010, r010_imm, nodelq_u, ext80_u, ext60_u]
    p_vals = [0.0, 0.0, nodelq_p, ext80_p, ext60_p]

    x = np.arange(len(cats))
    w = 0.36
    b1 = ax1.bar(x - w / 2, u_vals, width=w, color=C_CRIMSON, label="Uncommitted (post-hoc per-applicant)")
    b2 = ax1.bar(x + w / 2, p_vals, width=w, color=C_NAVY, label="Pre-committed (locked $h_{cfg}$)")
    for rects in (b1, b2):
        for r in rects:
            h = r.get_height()
            ax1.text(r.get_x() + r.get_width() / 2, h + 1.5, f"{h:.0f}%", ha="center", va="bottom", fontsize=7.0)
    ax1.set_xticks(x)
    ax1.set_xticklabels(cats, fontsize=7.5)
    ax1.set_ylim(0, 114)
    ax1.set_ylabel("Attacker / shopping success rate (%)")
    ax1.set_title("(a) Shopping Reduction via On-Chain Pre-Commitment")
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.legend(frameon=False, loc="upper right", fontsize=7.8)

    # Panel (b): Background Distribution Audit detectability vs delta
    by_d = sorted(s5["background_audit_by_delta"], key=lambda r: float(r["tv_budget_delta"]))
    deltas = [float(r["tv_budget_delta"]) for r in by_d]
    ess_ratio = [float(r["mean_ess_ratio"]) for r in by_d]
    max_z = [float(r["mean_max_z"]) for r in by_d]
    max_ks = [float(r["mean_max_ks"]) for r in by_d]

    ln1 = ax2.plot(deltas, ess_ratio, marker="o", linewidth=2.0, color=C_NAVY, label="ESS ratio ($ESS/B$)")
    ln2 = ax2.plot(deltas, max_ks, marker="^", linewidth=1.6, color=C_TEAL, label="Max weighted KS stat")
    ax2.axhline(0.80, color=C_NAVY, linestyle=":", linewidth=1.1, alpha=0.75, label="ESS audit threshold (0.80)")
    ax2.set_xlabel("Total Variation distribution-shift budget $\\delta$")
    ax2.set_ylabel("ESS ratio / Max KS statistic")
    ax2.set_ylim(-0.04, 1.05)
    ax2.grid(True, linestyle="--", alpha=0.30)

    ax2_r = ax2.twinx()
    ax2_r.spines["top"].set_visible(False)
    ln3 = ax2_r.plot(deltas, max_z, marker="s", linewidth=1.9, color=C_CRIMSON, label="Max standardized shift ($z$)")
    ax2_r.axhline(0.25, color=C_CRIMSON, linestyle="--", linewidth=1.0, alpha=0.75, label="$z$ audit threshold (0.25)")
    ax2_r.set_ylabel("Max feature mean shift ($z$-score)", color=C_CRIMSON)
    ax2_r.tick_params(axis="y", labelcolor=C_CRIMSON)
    ax2_r.set_ylim(0, 4.2)

    ax2.set_title("(b) Off-Chain Background Audit Detectability (100% flagged)")
    lines = ln1 + ln2 + ln3
    labels = [l.get_label() for l in lines]
    ax2.legend(lines, labels, frameon=False, loc="center right", fontsize=7.5)

    fig.tight_layout()
    save_fig(fig, "fig_rq3_threat_and_audit")


def plot_e7_german_generalization() -> None:
    e3 = json.loads((RESULTS_DIR / "e3_rq1_summary.json").read_text(encoding="utf-8"))
    e7 = json.loads((RESULTS_DIR / "e7_german_rq1_summary.json").read_text(encoding="utf-8"))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.8))

    # Panel (a): Concept-level RQ1 disagreement (HELOC 14 concepts vs German 20 raw attrs)
    metrics = ["Top-4 set\ndisagreement", "#1 reason\ndisagreement", "Decision\nambiguity"]
    h_010 = e3["results_by_epsilon"]["0.01"]
    g_010 = e7["results_by_epsilon"]["0.01"]
    h_020 = e3["results_by_epsilon"]["0.02"]
    g_020 = e7["results_by_epsilon"]["0.02"]

    heloc_010 = [
        h_010["concepts_14_k4"]["denied_by_at_least_one"]["any_topk_set_disagreement_rate"] * 100,
        h_010["concepts_14_k4"]["denied_by_at_least_one"]["any_top1_disagreement_rate"] * 100,
        h_010["predictive_multiplicity_val_f1_threshold"]["decision_ambiguity_rate"] * 100,
    ]
    german_010 = [
        g_010["raw_20_attributes_k4_denied_any"]["any_top4_set_disagreement_rate"] * 100,
        g_010["raw_20_attributes_k4_denied_any"]["any_top1_disagreement_rate"] * 100,
        g_010["predictive_multiplicity"]["decision_ambiguity_rate"] * 100,
    ]
    heloc_020 = [
        h_020["concepts_14_k4"]["denied_by_at_least_one"]["any_topk_set_disagreement_rate"] * 100,
        h_020["concepts_14_k4"]["denied_by_at_least_one"]["any_top1_disagreement_rate"] * 100,
        h_020["predictive_multiplicity_val_f1_threshold"]["decision_ambiguity_rate"] * 100,
    ]
    german_020 = [
        g_020["raw_20_attributes_k4_denied_any"]["any_top4_set_disagreement_rate"] * 100,
        g_020["raw_20_attributes_k4_denied_any"]["any_top1_disagreement_rate"] * 100,
        g_020["predictive_multiplicity"]["decision_ambiguity_rate"] * 100,
    ]

    x = np.arange(len(metrics))
    w = 0.19
    bars = [
        (heloc_010, f"HELOC S1 (ε=0.01, n={h_010['n_models']})", C_NAVY),
        (german_010, f"German S2 (ε=0.01, n={g_010['n_models']})", C_TEAL),
        (heloc_020, f"HELOC S1 (ε=0.02, n={h_020['n_models']})", "#5B7DB1"),
        (german_020, f"German S2 (ε=0.02, n={g_020['n_models']})", C_AMBER),
    ]
    offsets = np.linspace(-1.5 * w, 1.5 * w, 4)
    for off, (vals, lbl, col) in zip(offsets, bars):
        rects = ax1.bar(x + off, vals, width=w, color=col, label=lbl)
        for r in rects:
            h = r.get_height()
            ax1.text(r.get_x() + r.get_width() / 2, h + 1.3, f"{h:.0f}", ha="center", va="bottom", fontsize=7.0)
    ax1.set_xticks(x)
    ax1.set_xticklabels(metrics)
    ax1.set_ylim(0, 114)
    ax1.set_ylabel("Percentage of applicants (%)")
    ax1.set_title("(a) Concept-Level Disagreement: HELOC vs. German Credit")
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.legend(frameon=False, loc="upper right", fontsize=7.4)

    # Panel (b): Within-family vs Cross-family Top-4 Jaccard
    j_cats = ["Within-family\n(ε=0.01)", "Within-family\n(ε=0.02)", "Cross-family\n(ε=0.02)"]
    h_j = [
        h_010["concepts_14_k4"]["denied_by_at_least_one"]["mean_pairwise_jaccard_within_family"],
        h_020["concepts_14_k4"]["denied_by_at_least_one"]["mean_pairwise_jaccard_within_family"],
        h_020["concepts_14_k4"]["denied_by_at_least_one"]["mean_pairwise_jaccard_cross_family"],
    ]
    g_j = [
        g_010["raw_20_attributes_k4_denied_any"]["mean_pairwise_jaccard_within_family"],
        g_020["raw_20_attributes_k4_denied_any"]["mean_pairwise_jaccard_within_family"],
        g_020["raw_20_attributes_k4_denied_any"]["mean_pairwise_jaccard_cross_family"],
    ]
    x2 = np.arange(len(j_cats))
    w2 = 0.34
    jb1 = ax2.bar(x2 - w2 / 2, h_j, width=w2, color=C_NAVY, label="FICO HELOC (14 concepts)")
    jb2 = ax2.bar(x2 + w2 / 2, g_j, width=w2, color=C_TEAL, label="German Credit UCI 144 (20 attrs)")
    for rects in (jb1, jb2):
        for r in rects:
            h = r.get_height()
            ax2.text(r.get_x() + r.get_width() / 2, h + 0.015, f"{h:.3f}", ha="center", va="bottom", fontsize=7.3)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(j_cats, fontsize=8.0)
    ax2.set_ylim(0, 1.15)
    ax2.set_ylabel("Mean Pairwise Top-4 Jaccard Similarity")
    ax2.set_title("(b) Within-Family vs. Cross-Family Similarity")
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.legend(frameon=False, loc="upper right", fontsize=7.8)

    fig.tight_layout()
    save_fig(fig, "fig_e7_german_generalization")


def main() -> None:
    plot_e6_gas_merkle_hardforks()
    plot_e5_threat_and_audit()
    plot_e7_german_generalization()
    print(f"Generated Phase C figures in {FIG_DIR}:")
    for p in sorted(FIG_DIR.glob("fig_*")):
        print(" ", p.name)


if __name__ == "__main__":
    main()
