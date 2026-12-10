"""Regenerate the Week 5 paper tables and figures from the bundled evidence."""
import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score


ROOT = Path(__file__).resolve().parents[1] / 'results'
RAW, TABLES, FIGURES = (ROOT / name for name in ('raw', 'tables', 'figures'))
for path in (TABLES, FIGURES):
    path.mkdir(exist_ok=True)
plt.rcParams.update({'font.size': 8, 'pdf.fonttype': 42, 'axes.spines.top': False, 'axes.spines.right': False})


def csv_rows(name):
    with (RAW / name).open(encoding='utf-8-sig', newline='') as file:
        return list(csv.DictReader(file))


def read_json(name):
    return json.loads((RAW / name).read_text(encoding='utf-8'))


def tex(value):
    return ''.join({'_': r'\_', '%': r'\%', '&': r'\&', '#': r'\#'}.get(char, char) for char in str(value))


def table(name, headings, rows, columns):
    with (TABLES / f'Tab_{name}.csv').open('w', newline='', encoding='utf-8') as file:
        output = csv.writer(file)
        output.writerow(headings)
        output.writerows(rows)
    body = [' & '.join(tex(value) for value in row) + r' \\' for row in (headings, *rows)]
    lines = [r'\begin{tabular}{' + columns + '}', r'\toprule', body[0], r'\midrule', *body[1:], r'\bottomrule', r'\end{tabular}']
    (TABLES / f'Tab_{name}.tex').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def save(figure, name):
    base = FIGURES / f'Fig_{name}'
    figure.savefig(base.with_suffix('.pdf'))
    figure.savefig(base.with_suffix('.png'), dpi=300)
    plt.close(figure)


def predictive_results():
    metrics = {(row['model'], row['split']): row for row in csv_rows('T1-01_retrained_metrics.csv')}
    results = []
    for model in ('LR', 'RF', 'XGB'):
        val, test = metrics[model, 'validation'], metrics[model, 'test']
        interval = lambda key: f"[{float(test[f'{key}_ci_low']):.3f}, {float(test[f'{key}_ci_high']):.3f}]"
        results.append([model, f"{float(val['average_precision']):.4f}",
                        f"{float(test['roc_auc']):.4f}", interval('roc_auc'),
                        f"{float(test['average_precision']):.4f}", interval('average_precision'),
                        *[f'{float(test[key]):.3f}' for key in ('precision', 'recall', 'f1')]])
    table('T1-01_retrained', ['Model', 'Val. AP', 'AUC', '95% CI', 'AP', '95% CI', 'Prec.', 'Recall', 'F1'], results, 'lrrrrrrrr')
    groups = defaultdict(dict)
    for row in csv_rows('T1-01_retrained_test_predictions.csv'):
        position, model = int(row['source_position']), row['model']
        if position in groups[model] or row['split'] != 'test':
            raise ValueError('Unexpected or duplicated prediction')
        groups[model][position] = int(row['label']), float(row['p_bad'])
    positions = sorted(groups['XGB'])
    if len(positions) != 1168 or any(set(positions) != set(group) for group in groups.values()):
        raise ValueError('Models must be paired on the same 1,168 test profiles')
    labels = np.array([groups['XGB'][key][0] for key in positions])
    scores = {}
    for model in ('LR', 'RF', 'XGB'):
        pairs = [groups[model][key] for key in positions]
        if not np.array_equal(labels, [pair[0] for pair in pairs]):
            raise ValueError('Test labels disagree across models')
        scores[model] = np.array([pair[1] for pair in pairs])
        for key, metric in [('roc_auc', roc_auc_score), ('average_precision', average_precision_score)]:
            if not math.isclose(metric(labels, scores[model]), float(metrics[model, 'test'][key]), abs_tol=1e-10):
                raise ValueError('Saved predictions and metrics disagree')
    rng = np.random.default_rng(20261127)
    positive, negative = np.flatnonzero(labels == 1), np.flatnonzero(labels == 0)
    bootstrap = defaultdict(list)
    for _ in range(2000):
        indices = np.r_[rng.choice(positive, size=len(positive), replace=True), rng.choice(negative, size=len(negative), replace=True)]
        for metric, evaluate in [('AP', average_precision_score), ('AUC', roc_auc_score)]:
            values = {model: evaluate(labels[indices], score[indices]) for model, score in scores.items()}
            for baseline in ('LR', 'RF'):
                bootstrap[metric, baseline].append(values['XGB'] - values[baseline])
    paired = []
    for metric, evaluate in [('AP', average_precision_score), ('AUC', roc_auc_score)]:
        for baseline in ('LR', 'RF'):
            delta = evaluate(labels, scores['XGB']) - evaluate(labels, scores[baseline])
            lo, hi = np.quantile(bootstrap[metric, baseline], [.025, .975])
            paired.append([f'XGB minus {baseline}', metric, f'{delta:+.4f}', f'[{lo:+.4f}, {hi:+.4f}]'])
    table('T1-01_retrained_paired', ['Comparison', 'Metric', 'Difference', '95% paired CI'], paired, 'llrr')
    fig, ax = plt.subplots(figsize=(4.8, 2.7), layout='constrained')
    for model, color, line in [('LR', '#0072B2', '--'), ('RF', '#D55E00', '-.'), ('XGB', '#009E73', '-')]:
        precision, recall, _ = precision_recall_curve(labels, scores[model])
        ax.step(recall, precision, color=color, ls=line, linewidth=1, label=model)
    ax.axhline(labels.mean(), ls=':', color='#444444', label='Positive prevalence')
    ax.set(xlim=(0, 1), ylim=(0, 1.02), xlabel='Recall (Bad)', ylabel='Precision (Bad)')
    ax.legend(loc='lower left', frameon=False)
    save(fig, 'T1-01_pr_curves')


def latency_results():
    window = read_json('T5-02_window1_summary.json')
    registry = 'DecisionRegistry'
    with (RAW / 'T5-02_window1_transactions.jsonl').open(encoding='utf-8') as file:
        journal = [json.loads(line) for line in file if line.strip()]
    confirmed = [row for row in journal if row['status'] == 'CONFIRMED' and row['within_timeout']]
    if len(confirmed) != 45 or len({row['tx_hash'] for row in confirmed}) != 45:
        raise ValueError('Expected 45 unique successful measurement receipts')
    tab_latency, tab_gas, normalized = [], [], []
    fig, ax = plt.subplots(figsize=(4.8, 2.65), layout='constrained')
    operations = [('grant', 'Grant', '#0072B2', '-', 55000, 36, 'new'),
                  ('register', 'Register', '#009E73', '--', 105000, 100, 'new'),
                  ('revoke', 'Revoke', '#D55E00', '-.', 35000, 36, 'overwrite')]
    for op, label, color, line, ceiling, size, state in operations:
        receipts = [row for row in confirmed if row['operation'] == op]
        times = np.sort([row['latency_seconds'] for row in receipts])
        if not np.array_equal(times, np.sort(window['latencies_seconds'][op])):
            raise ValueError(f'Latency summary disagrees with {op} receipts')
        gas = [row['gas'] for row in receipts]
        gas_median = int(np.median(gas))
        fees = [row['fee_wei'] for row in receipts]
        if any(row['fee_wei'] != row['gas'] * 10**9 for row in receipts):
            raise ValueError(f'{op} receipts do not have the stated 1 gwei effective gas price')
        p95 = times[math.ceil(.95 * len(times)) - 1]
        tab_latency.append([label, len(times), f'{np.median(times):.2f}', f'{p95:.2f}', f'{times[-1]:.2f}', 0])
        tab_gas.append([label, size, state, ceiling, gas_median, f'{min(gas)}--{max(gas)}',
                        f'{100*(gas_median/ceiling-1):+.1f}%', f'{np.median(fees)/1e18:.8f}'])
        for row in receipts:
            normalized.append(['T5-02', registry, op, size, state, row['gas'], ceiling, 'Sepolia',
                               'unverified', row['submitted_at'][:10], 1, row['tx_hash'], row['latency_seconds'],
                               'PublicNode', row['submitted_at'], row['received_at'], row['block'], 1, row['fee_wei']])
        ax.step(np.r_[0, times, 32], np.r_[0, np.arange(1, len(times)+1)/len(times), 1],
                where='post', lw=1.2, ls=line, color=color, label=label)
    table('T5-02_latency', ['Call', 'n', 'Median (s)', 'p95 (s)', 'Max (s)', 'Timeouts'], tab_latency, 'lrrrrr')
    table('T5-02_gas', ['Call', 'Bytes', 'Slot', 'Ceiling', 'Median', 'Min--max', 'Diff.', 'ETH'], tab_gas, 'lrlrrrrr')
    with (RAW / 'T5-02_latency_gas.csv').open('w', newline='', encoding='utf-8') as file:
        output = csv.writer(file)
        output.writerow(['scenario_id', 'contract', 'function', 'input_size', 'state', 'gas_used', 'estimated_gas', 'network',
                         'git_commit', 'run_date', 'window', 'tx_hash', 'latency_s', 'rpc', 'sent_utc', 'receipt_utc',
                         'block_number', 'effective_gas_price_gwei', 'fee_wei'])
        output.writerows(normalized)
    ax.set(xlim=(0, 32), ylim=(0, 1.04), xlabel='Time to receipt (s)', ylabel='Fraction with receipt')
    ax.legend(loc='lower right', frameon=False)
    save(fig, 'T5-02_latency_ecdf')


def supporting_results():
    stats = read_json('T1-01_T1-02_summary.json')
    log = (ROOT / 'logs/T1-01_replication_log.md').read_text(encoding='utf-8')
    intervals = {
        model: f"[{lo.replace(',', '.')}, {hi.replace(',', '.')}]"
        for model, lo, hi in re.findall(r'^\| (LR|RF|XGBoost) \| 0,\d{4} \| (0,\d{4})–(0,\d{4}) \|', log, re.M)
    }
    table('T1-01_replication', ['Model', 'Published', 'One seed', 'Seven-seed mean', 'Reported 95% CI'], [
        [row['model'], f"{row['paper']:.3f}", f"{row['pilot']:.4f}", f"{row['mean']:.4f}", intervals[row['model']]]
        for row in stats['auc']['models']
    ], 'lrrrr')
    n = stats['e3']['anchors']
    table('T1-02_detection', ['Arm', 'Detected changes', 'False alerts'],
          [[row['name'], f"{row['detected']}/{n}", f"{row['false_alerts']}/{n}"] for row in stats['e3']['baselines']], 'lrr')
    audit = read_json('T6-01_T6-02_Anvil_pilot.json')
    table('T6-01_Anvil_pilot', ['Test row', 'P(Bad)', 'Original', 'Changed copy', 'Registration gas'], [
        [row['source_position'], f"{float(row['risk_probability']):.4f}", row['verification'],
         row['altered_copy_verification'], row['gas_used']] for row in audit
    ], 'rrllr')
    errors = []
    for row in csv_rows('T2-01_XGB_error_examples.csv'):
        meta = {'source_position', 'label', 'p_bad', 'predicted_bad', 'base_value', 'margin', 'additivity_error'}
        contributions = [(key, float(value)) for key, value in row.items() if key not in meta]
        top, value = max(contributions, key=lambda item: abs(item[1]))
        if int(row['label']) == int(row['predicted_bad']):
            raise ValueError('Expected a misclassification')
        errors.append([row['source_position'], 'FN' if row['label'] == '1' else 'FP', f"{float(row['p_bad']):.3f}", top, f'{value:+.3f}'])
    table('T2-01_XGB_errors', ['Row', 'Error', 'P(Bad)', 'Largest absolute SHAP feature', 'Log-odds'], errors, 'rlrlr')
    fig, ax = plt.subplots(figsize=(4.8, 1.07), layout='constrained')
    ax.axis('off')
    for i, label in enumerate(['HELOC profile\nXGBoost + SHAP', 'Canonical record\nSQLite + SHA-256', 'Vyper registry\nID + two hashes']):
        x = .15+i*.35
        ax.text(x, .59, label, transform=ax.transAxes, ha='center', va='center',
                bbox={'boxstyle': 'round,pad=.45', 'ec': '#555555', 'fc': '#E5F0F7'})
        if i < 2:
            ax.annotate('', (x+.21,.59), (x+.14,.59), xycoords=ax.transAxes, arrowprops={'arrowstyle': '->'})
    save(fig, 'T6-01_workflow')


if __name__ == '__main__':
    predictive_results()
    latency_results()
    supporting_results()
