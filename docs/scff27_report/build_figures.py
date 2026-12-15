"""Render the SCFF27 report's vector figures from the archived experiment outputs."""

from pathlib import Path
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import PercentFormatter


REPORT = Path(__file__).resolve().parent
RESULTS = REPORT.parents[1] / "results"
FIGURES = REPORT / "figures"
FIGURES.mkdir(exist_ok=True)
WIDTH = 122 / 25.4  # llncs text width in inches
BLUE = "#174c83"
ORANGE = "#a4471e"
INK = "#182639"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8.5,
    "axes.labelsize": 8.5,
    "axes.titlesize": 8.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.labelcolor": INK,
    "text.color": INK,
    "pdf.fonttype": 42,
    "figure.dpi": 140,
})


def load_summary(filename):
    return json.loads((RESULTS / filename).read_text(encoding="utf-8"))


def save(fig, name):
    fig.savefig(FIGURES / f"{name}.pdf", metadata={"CreationDate": None})
    plt.close(fig)


def setup_percent_axis(ax, ylim):
    ax.set_ylim(ylim)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#d8dee5", linewidth=0.55)


def plot_multiplicity():
    by_epsilon = load_summary("e3_rq1_summary.json")["results_by_epsilon"]
    levels = [by_epsilon[key] for key in ("0.005", "0.01", "0.02")]
    positions = list(range(len(levels)))
    fig, (decisions, reasons) = plt.subplots(1, 2, figsize=(WIDTH, 2.45))
    fig.subplots_adjust(left=.113, right=.975, bottom=.19, top=.79, wspace=.41)

    for key, label, color, marker, style in (
        ("predictive_multiplicity_val_f1_threshold", "Validation F1", BLUE, "o", "-"),
        ("predictive_multiplicity_matched_denial_rate_control", "Matched rate", ORANGE, "s", "--"),
    ):
        values = [level[key]["decision_ambiguity_rate"] for level in levels]
        decisions.plot(positions, values, label=label, color=color, marker=marker, linestyle=style)
    decisions.set_title("(a) Decision ambiguity", loc="left", pad=28)
    decisions.legend(loc="lower left", bbox_to_anchor=(-.03, 1.015), frameon=False, fontsize=8, borderaxespad=0)
    setup_percent_axis(decisions, (0, .32))

    for key, label, color, marker, shift in (
        ("denied_by_at_least_one", "Denied by any", BLUE, "o", -.07),
        ("unanimously_denied", "Denied by all", ORANGE, "s", .07),
    ):
        cohorts = [level["features_43_k4"][key] for level in levels]
        values = [cohort["any_topk_set_disagreement_rate"] for cohort in cohorts]
        bounds = [cohort["any_topk_set_disagreement_ci95"] for cohort in cohorts]
        errors = [[v - b[0] for v, b in zip(values, bounds)], [b[1] - v for v, b in zip(values, bounds)]]
        reasons.errorbar([i + shift for i in positions], values, yerr=errors, fmt=marker,
                         color=color, capsize=2.5, label=label, markersize=4.5)
    reasons.set_title("(b) Top-four disagreement", loc="left", pad=28)
    reasons.legend(loc="lower left", bbox_to_anchor=(-.04, 1.015), frameon=False, fontsize=8, borderaxespad=0)
    reasons.set_yticks([.94, .96, .98, 1])
    setup_percent_axis(reasons, (.935, 1.005))

    for ax in (decisions, reasons):
        ax.set_xticks(positions, ["0.005", "0.010", "0.020"])
        ax.set_xlim(-.25, 2.25)
        ax.set_xlabel(r"Validation AP tolerance $\varepsilon$")
    save(fig, "multiplicity")


def plot_backgrounds():
    summary = load_summary("e4_rq2_summary.json")
    natural = {row["strategy"]: row for row in summary["natural_background_sensitivity_by_strategy"]}
    sizes = [25, 50, 100, 200]
    values = [natural[f"random_{size}"]["feat43_top4_change_mean"] for size in sizes]
    cases = sorted(
        (row for row in summary["biased_background_attack_results"] if row["target_feature"] == "NoDelqEver"),
        key=lambda row: row["tv_budget_delta"],
    )
    fig, (random, displacement) = plt.subplots(1, 2, figsize=(WIDTH, 2.48))
    fig.subplots_adjust(left=.113, right=.966, bottom=.19, top=.77, wspace=.42)

    bars = random.bar(range(len(sizes)), values, color=BLUE, width=.61)
    random.bar_label(bars, labels=[f"{value:.1%}" for value in values], padding=2, fontsize=8)
    random.set_title("(a) Top-four set changed", loc="left", pad=29)
    random.text(0, 1.025, "Mean across 10 seeds per size", transform=random.transAxes, fontsize=8)
    random.set_xlabel("Random background rows")
    random.set_xticks(range(len(sizes)), sizes)
    setup_percent_axis(random, (0, .205))

    budgets = [row["tv_budget_delta"] for row in cases]
    for key, label, color, marker, style in (
        ("per_applicant_success_rate", "Per profile", BLUE, "o", "-"),
        ("global_precommitted_success_rate", "One global", ORANGE, "s", "--"),
    ):
        displacement.plot(budgets, [row[key] for row in cases], label=label, color=color,
                          marker=marker, linestyle=style, markersize=3.7)
    displacement.set_title("(b) NoDelqEver displaced", loc="left", pad=29)
    displacement.legend(loc="lower left", bbox_to_anchor=(-.03, 1.015), frameon=False, fontsize=8, borderaxespad=0)
    displacement.set_xlabel(r"Total variation budget $\delta$")
    displacement.set_xticks([0, .25, .5, .75, 1], ["0", ".25", ".50", ".75", "1"])
    setup_percent_axis(displacement, (0, 1.05))
    save(fig, "backgrounds")


def draw_protocol():
    fig, ax = plt.subplots(figsize=(WIDTH, 1.78))
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    ax.text(.025, .945, "OFF-CHAIN WORKFLOW", fontsize=8, fontweight="bold", color="#005b4a")
    ax.text(.025, .007, "ON-CHAIN EVIDENCE", fontsize=8, fontweight="bold", color=BLUE)
    stages = [
        (.026, "Prepare policy", "Model and explainer\nconfiguration", "Configuration\nID + digest"),
        (.366, "Score and explain", "XGBoost, TreeSHAP\nand canonical record", "Record digest\nor batch root"),
        (.706, "Verify record", "Recompute hash and\ncheck proof for batch", "Read registry\ncommitments"),
    ]
    width = .269
    for x, title, detail, evidence in stages:
        center = x + width / 2
        for y, height, fill, edge in (
            (.53, .34, "#eaf4ef", "#397569"),
            (.08, .25, "#edf3fa", BLUE),
        ):
            ax.add_patch(FancyBboxPatch(
                (x, y), width, height, boxstyle="round,pad=0.005,rounding_size=0.014",
                facecolor=fill, edgecolor=edge, linewidth=.8,
            ))
        ax.text(center, .774, title, fontsize=8.9, fontweight="bold", ha="center", va="center")
        ax.text(center, .622, detail, fontsize=8.2, ha="center", va="center")
        ax.text(center, .204, evidence, fontsize=8.2, ha="center", va="center")
        start, stop = (.35, .52) if title == "Verify record" else (.52, .35)
        ax.annotate("", xy=(center, stop), xytext=(center, start),
                    arrowprops={"arrowstyle": "->", "color": INK, "lw": .9})
    for start, stop in ((.305, .354), (.645, .694)):
        ax.annotate("", xy=(stop, .70), xytext=(start, .70),
                    arrowprops={"arrowstyle": "->", "color": INK, "lw": 1})
    save(fig, "protocol")


if __name__ == "__main__":
    plot_multiplicity()
    plot_backgrounds()
    draw_protocol()
