"""Render the HELOC results at LNCS text width from local experiment files.

Install matplotlib==3.10.9 (which includes NumPy as a dependency), then run
python scripts/build_springer_figures.py. Output paths are relative to this repo.
"""

import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.ticker import FuncFormatter, PercentFormatter
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/figures/heloc_results/springer"
WIDTH = 122 / 25.4  # llncs.cls v2.25 sets textwidth to 12.2 cm.
INK, BLUE, GOLD = "#202020", "#24628D", "#956209"
GRID = "#DDDDDD"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8,
    "pdf.fonttype": 42, "axes.unicode_minus": False,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": .6, "text.color": INK, "axes.labelcolor": INK,
})


def read_json(path):
    return json.loads((ROOT / "artifacts" / path).read_text(encoding="utf-8"))


def vi(value, digits=2):
    return f"{value:.{digits}f}".replace(".", ",")


def save(fig, number):
    fig.savefig(OUTPUT / f"Fig{number}.pdf", facecolor="white")
    fig.savefig(OUTPUT / f"Fig{number}.png", dpi=1200, facecolor="white")
    plt.close(fig)


def load_xgb_test():
    path = ROOT / "artifacts/heloc_standard_v1/results/metrics.csv"
    with path.open(newline="", encoding="utf-8") as stream:
        row, = (r for r in csv.DictReader(stream) if (r["model"], r["split"]) == ("XGB", "test"))
    counts = np.array([[int(row["tn"]), int(row["fp"])], [int(row["fn"]), int(row["tp"])]])
    threshold = float(row["threshold"])
    if (counts < 0).any() or counts.sum() != int(row["rows"]) or counts[1].sum() != int(row["bad_count"]):
        raise ValueError("Confusion counts disagree with HELOC test totals")
    if np.any(counts.sum(axis=1) == 0) or not 0 < threshold < 1:
        raise ValueError("Missing actual class or invalid threshold")
    return counts, threshold


def draw_confusion_matrix(counts, threshold):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.32))
    fig.subplots_adjust(left=.26, right=.98, top=.83, bottom=.14)
    ax.set(xlim=(0, 2), ylim=(2, 0))
    descriptions = [["Dự đoán đúng", "Báo nhầm"], ["Bỏ sót", "Phát hiện đúng"]]
    for row, col in np.ndindex(2, 2):
        x, y = col + .5, row + .5
        percent = 100 * counts[row, col] / counts[row].sum()
        ax.add_patch(Rectangle((col + .025, row + .035), .95, .93,
                               facecolor="#DBEAF0" if row == col else "#F6F6F6",
                               edgecolor="#888888", linewidth=.6))
        ax.text(x, y - .21, str(counts[row, col]), ha="center", va="center",
                fontsize=12, fontweight="bold")
        ax.text(x, y + .08, f"{vi(percent, 1)}%", ha="center", va="center")
        ax.text(x, y + .28, descriptions[row][col], ha="center", va="center")
    ax.set_xticks([.5, 1.5], ["Dự đoán Good", "Dự đoán Bad"])
    ax.set_yticks([.5, 1.5], [f"Thực tế {name}\n(n = {sum(row)})"
                              for name, row in zip(["Good", "Bad"], counts)])
    ax.tick_params(length=0, pad=5)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title(f"Ngưỡng P(Bad) = {vi(100 * threshold)}%", fontsize=8.5, pad=6)
    save(fig, 1)


SHAP_LABELS = {
    "ExternalRiskEstimate_geq_70": "Điểm rủi ro ngoài ≥ 70",
    "ExternalRiskEstimate_geq_80": "Điểm rủi ro ngoài ≥ 80",
    "AvgYearsInFile_geq_5": "Tuổi hồ sơ TB ≥ 5 năm",
    "AvgYearsInFile_geq_7": "Tuổi hồ sơ TB ≥ 7 năm",
    "NoDelqEver": "Chưa từng quá hạn",
    "NetFractionRevolvingBurden_geq_50": "Gánh nặng quay vòng ≥ 50%",
    "NetFractionRevolvingBurden_geq_20": "Gánh nặng quay vòng ≥ 20%",
}


def shap_case(example, threshold):
    explanation = example["explanation"]
    base, margin = float(explanation["base_value"]), float(explanation["model_output"])
    probability = float(example["prediction"]["risk_probability"])
    parts = sorted(explanation["feature_contributions"], key=lambda row: abs(row["value"]), reverse=True)
    if (example["true_label"] != 1 or explanation["output_space"] != "raw"
            or len(parts) != 43 or not math.isclose(example["threshold"], threshold)
            or len({row["feature"] for row in parts}) != len(parts)):
        raise ValueError("Unexpected SHAP feature set or classification threshold")
    values = [row["value"] for row in parts[:5]] + [math.fsum(row["value"] for row in parts[5:])]
    totals = np.array([base, *(base + np.cumsum(values))])
    if (not math.isclose(totals[-1], margin, abs_tol=1e-5)
            or not math.isclose(1 / (1 + math.exp(-margin)), probability, abs_tol=1e-6)
            or (probability >= threshold) != (example["category"] == "true_bad")):
        raise ValueError(f"Inconsistent explanation for test position {example['source_position']}")
    names = [SHAP_LABELS.get(row["feature"], row["feature"]) for row in parts[:5]]
    return example["source_position"], probability, margin, ["Giá trị nền", *names, "38 đặc trưng còn lại", "Đầu ra"], totals


def draw_shap_waterfalls(examples, threshold):
    cases = [
        shap_case(next(e for e in examples if e["category"] == category), threshold)
        for category in ("true_bad", "missed_bad")
    ]
    fig, axes = plt.subplots(2, 1, figsize=(WIDTH, 4.67), sharex=True)
    fig.subplots_adjust(left=.40, right=.966, top=.855, bottom=.105, hspace=.38)
    limit = math.log(threshold / (1 - threshold))
    combined_totals = np.concatenate([totals for _, _, _, _, totals in cases])
    lower, upper = min(combined_totals.min(), limit), max(combined_totals.max(), limit)
    for ax, (position, probability, margin, labels, totals), outcome in zip(
        axes, cases, ["(a) Phát hiện đúng Bad", "(b) Bỏ sót Bad"]
    ):
        ax.set_xlim(lower - .30, upper + .30)
        ax.axvline(limit, linestyle="--", color=GOLD, lw=1, zorder=2)
        ax.barh(0, totals[0], color="#AAAAAA", height=.65, zorder=3)
        for i, (start, end) in enumerate(zip(totals, totals[1:]), 1):
            delta = end - start
            ax.plot([start, start], [i - .67, i - .33], color="#777777", lw=.6)
            ax.barh(i, delta, left=start, color=BLUE if delta >= 0 else "white",
                    edgecolor=BLUE, hatch=None if delta >= 0 else "////", height=.65, lw=.6, zorder=3)
            ax.annotate(("+" if delta >= 0 else "") + vi(delta, 3), (end, i),
                        xytext=(3 if delta >= 0 else -3, 0), textcoords="offset points",
                        ha="left" if delta >= 0 else "right", va="center", fontsize=7)
        ax.barh(7, margin, color=INK, height=.65, zorder=3)
        ax.set_yticks(range(8), labels, fontsize=7.3)
        ax.tick_params(axis="y", length=0)
        ax.set_ylim(7.6, -.6)
        ax.grid(axis="x", color=GRID, lw=.5)
        ax.set_axisbelow(True)
        ax.set_title(f"{outcome} (test {position})   P(Bad) = {vi(probability * 100)}%",
                     loc="left", fontsize=8.5, x=-.20)
    axes[-1].xaxis.set_major_formatter(FuncFormatter(lambda value, _: vi(value, 1)))
    axes[-1].set_xlabel("Log-odds lớp Bad")
    fig.legend(handles=[Rectangle((0, 0), 1, 1, color=BLUE, label="Tăng"),
                        Rectangle((0, 0), 1, 1, facecolor="white", edgecolor=BLUE, hatch="////", label="Giảm"),
                        Line2D([0], [0], color=GOLD, linestyle="--", label="Ngưỡng Bad")],
               loc="upper center", bbox_to_anchor=(.5, .995), ncol=3, frameon=False)
    save(fig, 2)


def draw_verification(audit):
    if not audit:
        raise ValueError("Missing Anvil records")
    outcomes = [sum(row[key] == status for row in audit) for key, status in
                [("verification", "VERIFIED"), ("altered_copy_verification", "MISMATCH")]]
    if outcomes != [len(audit)] * 2:
        raise ValueError("Anvil evidence differs from the verification paths shown")

    fig, ax = plt.subplots(figsize=(WIDTH, 2.05))
    fig.subplots_adjust(left=.025, right=.975, top=.96, bottom=.055)
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")

    def box(x, y, width, top, bottom, fill="#F6F6F6"):
        ax.add_patch(FancyBboxPatch((x, y), width, .22, boxstyle="round,pad=0.005,rounding_size=0.024",
                                    facecolor=fill, edgecolor=INK, lw=.6))
        ax.text(x + width / 2, y + .145, top, ha="center", va="center", fontsize=8, fontweight="bold")
        ax.text(x + width / 2, y + .065, bottom, ha="center", va="center", fontsize=7)

    def arrow(x1, y1, x2, y2):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops={"arrowstyle": "->", "lw": .7, "color": INK})

    box(.29, .735, .42, "Registry Anvil", "Decision ID + hai hash", "#DBEAF0")
    arrow(.5, .73, .5, .696)
    ax.text(.5, .66, "Hai phép đối chiếu dùng cùng dữ liệu trên chuỗi", ha="center", va="center", fontsize=7)
    for y, candidate, check, status, count in zip(
        [.40, .06], ["Bản gốc", "Bản sao sửa"], ["Cả hai hash khớp", "Hash bản ghi lệch"],
        ["VERIFIED", "MISMATCH"], outcomes,
    ):
        box(.01, y, .27, candidate, "Tính lại hai hash")
        box(.35, y, .30, "Đối chiếu hash", check)
        box(.72, y, .27, status, f"{count}/{len(audit)} hồ sơ", "#DBEAF0" if y > .1 else "#F6F6F6")
        arrow(.29, y + .11, .34, y + .11)
        arrow(.66, y + .11, .71, y + .11)
    save(fig, 3)


def draw_latency(window, receipts):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.58))
    fig.subplots_adjust(left=.15, right=.977, top=.82, bottom=.19)
    styles = [("grant", "Cấp quyền", INK, "-"), ("register", "Đăng ký", BLUE, "--"),
              ("revoke", "Thu hồi", GOLD, "-.")]
    series = []
    for operation, label, color, line in styles:
        values = np.sort(np.asarray(window["latencies_seconds"][operation], dtype=float))
        recorded = np.sort([row["latency_seconds"] for row in receipts if row["operation"] == operation])
        stats = window["measured_by_operation"][operation]
        if (values.size == 0 or not np.isfinite(values).all() or np.any(values < 0)
                or values.size != stats["samples"] or stats["confirmed"] != stats["samples"]
                or stats["timeouts"] or not np.array_equal(values, recorded)):
            raise ValueError(f"Latency summary does not match confirmed receipts for {operation}")
        series.append((operation, label, color, line, values))
    right = max(12, max(values[-1] for _, _, _, _, values in series) * 1.1)
    for operation, label, color, line, values in series:
        ranks = np.arange(1, values.size + 1) / values.size
        ax.step([0, *values, right], [0, *ranks, 1], where="post", color=color,
                lw=1.1, linestyle=line, label=label)
        if operation == "register":
            count = np.count_nonzero(values <= 10)
            point = (10, count / values.size)
            ax.scatter(*point, color=BLUE, zorder=4, s=12)
            ax.annotate(f"{count}/{values.size} lượt đăng ký\ntrong 10 giây", point, xytext=(.50, .39),
                        textcoords="axes fraction", arrowprops={"arrowstyle": "->", "color": BLUE, "lw": .7},
                        fontsize=7.5)
    ax.axvline(10, color="#999999", linestyle=":", lw=.7)
    ax.set(xlim=(0, right), ylim=(0, 1.03), xlabel="Thời gian đến biên nhận (giây)",
           ylabel="Tỷ lệ tích lũy")
    ax.set_yticks(np.linspace(0, 1, 5))
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(color=GRID, lw=.5)
    ax.set_axisbelow(True)
    ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.02), ncol=3, frameon=False)
    save(fig, 4)


def main():
    counts, threshold = load_xgb_test()
    examples = read_json("heloc_retrained_xai/examples.json")
    audit = read_json("heloc_retrained_audit/summary.json")
    window = read_json("sepolia_t5_publicnode/window-1/summary.json")
    journal = ROOT / "artifacts/sepolia_t5_publicnode/window-1/transactions.jsonl"
    with journal.open(encoding="utf-8") as stream:
        entries = [json.loads(line) for line in stream if line.strip()]
    receipts = [row for row in entries if row["status"] == "CONFIRMED" and row["within_timeout"]]
    if len({row["tx_hash"] for row in receipts}) != len(receipts):
        raise ValueError("Duplicate confirmed Sepolia transaction hashes")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    draw_confusion_matrix(counts, threshold)
    draw_shap_waterfalls(examples, threshold)
    draw_verification(audit)
    draw_latency(window, receipts)
    print(OUTPUT)


if __name__ == "__main__":
    main()
