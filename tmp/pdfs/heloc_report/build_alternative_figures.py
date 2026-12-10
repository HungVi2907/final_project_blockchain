import csv
import json
from math import log
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.ticker import FuncFormatter, PercentFormatter
import numpy as np


ROOT = Path.cwd()
OUT = ROOT / 'docs/figures/heloc_results'
INK, MUTED, TEAL = '#15372F', '#415B55', '#007669'
RED, BLUE, GRID = '#A7364F', '#3F6EA3', '#DCE7E4'
plt.rcParams.update({
    'font.family': 'DejaVu Sans', 'font.size': 11, 'text.color': INK,
    'axes.labelcolor': INK, 'axes.edgecolor': GRID, 'xtick.color': MUTED,
    'ytick.color': MUTED, 'axes.spines.top': False, 'axes.spines.right': False,
    'axes.unicode_minus': False,
})


def vi(value, digits=1):
    return f'{value:.{digits}f}'.replace('.', ',')


def read(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def title(fig, heading, detail):
    fig.text(.044, .945, heading, fontsize=19, fontweight='bold', va='top')
    fig.text(.044, .862, detail, fontsize=10.5, color=MUTED, va='top')


def save(fig, name, source):
    fig.text(.044, .038, source, fontsize=8.5, color=MUTED, va='bottom')
    fig.savefig(OUT / f'{name}.png', dpi=220, facecolor='white')
    plt.close(fig)


with (ROOT / 'artifacts/heloc_standard_v1/results/metrics.csv').open(newline='', encoding='utf-8') as file:
    metric = next(row for row in csv.DictReader(file) if row['model'] == 'XGB' and row['split'] == 'test')
counts = np.array([[int(metric['tn']), int(metric['fp'])], [int(metric['fn']), int(metric['tp'])]])
assert counts.sum() == int(metric['rows']) and counts[1].sum() == int(metric['bad_count'])
fractions = counts / counts.sum(axis=1, keepdims=True)
fig, ax = plt.subplots(figsize=(9.2, 5.0))
title(fig, 'XGBoost sai ở đâu trên tập test?', '1.168 hồ sơ HELOC  •  Ngưỡng P(Bad) 43,25%  •  Phần trăm tính theo từng hàng')
fig.subplots_adjust(left=.22, right=.936, bottom=.16, top=.77)
descriptions = [['Good dự đoán đúng', 'Good bị báo nhầm'], ['Bad bị bỏ sót', 'Bad phát hiện đúng']]
for i in range(2):
    for j in range(2):
        color = TEAL if i == j else RED
        ax.add_patch(Rectangle((j+.018, i+.035), .964, .93,
                               color=to_rgba(color, .09 + .25*fractions[i,j]), linewidth=0))
        ax.text(j+.5, i+.34, f'{counts[i,j]}', ha='center', va='center', fontsize=24, fontweight='bold')
        ax.text(j+.5, i+.60, f'{vi(100*fractions[i,j])}%', ha='center', va='center', fontsize=13, color=color)
        ax.text(j+.5, i+.79, descriptions[i][j], ha='center', va='center', fontsize=10)
ax.set_xlim(0,2); ax.set_ylim(2,0)
ax.set_xticks([.5,1.5], ['Dự đoán Good', 'Dự đoán Bad'])
ax.set_yticks([.5,1.5], ['Thực tế Good\n(545 hồ sơ)', 'Thực tế Bad\n(623 hồ sơ)'])
ax.tick_params(axis='both', length=0, pad=8)
for spine in ax.spines.values(): spine.set_visible(False)
save(fig, '05_confusion_matrix', 'Nguồn  •  metrics.csv, dòng XGB trên tập test')


examples = read('artifacts/heloc_retrained_xai/examples.json')
fig, axes = plt.subplots(1, 2, figsize=(13.2, 6.7), sharex=True)
title(fig, 'Hai hồ sơ Bad, hai dự đoán khác nhau', 'TreeSHAP cộng dồn từ giá trị nền đến log-odds lớp Bad  •  Cùng thang đo cho cả hai hồ sơ')
fig.subplots_adjust(left=.194, right=.969, top=.675, bottom=.146, wspace=.90)
short = {'ExternalRiskEstimate_geq_70': 'Điểm rủi ro ngoài ≥ 70',
         'ExternalRiskEstimate_geq_80': 'Điểm rủi ro ngoài ≥ 80',
         'AvgYearsInFile_geq_5': 'Tuổi hồ sơ TB ≥ 5 năm',
         'AvgYearsInFile_geq_7': 'Tuổi hồ sơ TB ≥ 7 năm',
         'NoDelqEver': 'Chưa từng quá hạn',
         'NetFractionRevolvingBurden_geq_50': 'Gánh nặng quay vòng ≥ 50%',
         'NetFractionRevolvingBurden_geq_20': 'Gánh nặng quay vòng ≥ 20%'}
for ax, position, outcome in zip(axes, [0,1], ['phát hiện đúng Bad', 'bỏ sót Bad']):
    example = next(item for item in examples if item['source_position'] == position)
    explanation = example['explanation']
    parts = sorted(explanation['feature_contributions'], key=lambda row: abs(row['value']), reverse=True)
    increments = [row['value'] for row in parts[:5]] + [sum(row['value'] for row in parts[5:])]
    base, output = explanation['base_value'], explanation['model_output']
    totals = [base, *(base + np.cumsum(increments))]
    assert abs(totals[-1] - output) < 1e-5
    threshold = log(example['threshold']/(1-example['threshold']))
    ax.axvline(threshold, lw=1.5, ls='--', color='#87570A', zorder=2)
    ax.barh(0, base, color='#8CA6A0', height=.62, zorder=3)
    for row, (start, end) in enumerate(zip(totals, totals[1:]), start=1):
        ax.plot([start,start], [row-1+.32,row-.32], color=MUTED, lw=.7, zorder=3)
        ax.barh(row, end-start, left=start, color=TEAL if end >= start else BLUE, height=.62, zorder=3)
        anchor = end + (.022 if end >= start else -.022)
        ax.text(anchor, row, vi(end-start,3) if end < start else '+'+vi(end-start,3),
                ha='left' if end >= start else 'right', va='center', fontsize=9)
    ax.plot([output,output],[6.32,6.68],color=MUTED,lw=.7,zorder=3)
    ax.barh(7, output, color=INK, height=.62, zorder=3)
    for row, value in [(0, base),(7, output)]:
        ax.text(value + (.025 if value >= 0 else -.025),row,vi(value,3),
                ha='left' if value >= 0 else 'right',va='center',fontsize=9,fontweight='bold')
    ax.set_yticks(range(8), ['Giá trị nền', *[short[row['feature']] for row in parts[:5]], '38 đặc trưng còn lại', 'Đầu ra'])
    ax.tick_params(axis='y',length=0,labelsize=9.8)
    ax.set_ylim(7.6,-.6); ax.set_xlim(-1.03,1.10)
    ax.set_xticks([-.75,-.5,-.25,0,.25,.5,.75,1])
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v,_: vi(v,2).rstrip('0').rstrip(',')))
    ax.set_xlabel('Log-odds lớp Bad'); ax.grid(axis='x', color=GRID); ax.set_axisbelow(True)
    ax.set_title(f'Vị trí {position}  •  {outcome}\nP(Bad) = {vi(100*example["prediction"]["risk_probability"],2)}%', loc='left', pad=10, fontsize=12, fontweight='bold')
fig.legend(handles=[Line2D([0],[0],color=TEAL,lw=5,label='Tăng log-odds'),
                    Line2D([0],[0],color=BLUE,lw=5,label='Giảm log-odds'),
                    Line2D([0],[0],color='#87570A',ls='--',label='Ngưỡng phân loại Bad')],
           loc='upper left', bbox_to_anchor=(.039,.823), frameon=False, ncol=3, fontsize=9.5)
save(fig, '06_shap_waterfall_comparison', 'Nguồn  •  examples.json, hồ sơ test vị trí 0 và 1. Thứ tự các bước theo độ lớn tuyệt đối của SHAP.')


audit = read('artifacts/heloc_retrained_audit/summary.json')
assert all(row['verification'] == 'VERIFIED' and row['altered_copy_verification'] == 'MISMATCH' for row in audit)
fig, ax = plt.subplots(figsize=(11.1, 5.15))
title(fig, 'Anvil phát hiện bản ghi đã sửa như thế nào?', f'{len(audit)} hồ sơ XGBoost  •  Bản sao bị thay đổi P(Bad) rồi chuẩn hóa JSON lại')
fig.subplots_adjust(left=.044, right=.955, top=.785, bottom=.14)
ax.set(xlim=(0, 1), ylim=(0, 1)); ax.axis('off')


def box(x,y,w,h,heading,detail,border=GRID,background='#F5F9F7'):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.007,rounding_size=.018',
                               facecolor=background,edgecolor=border,lw=1.2))
    ax.text(x+w/2,y+h*.65,heading,ha='center',va='center',fontsize=11,fontweight='bold',color=INK)
    ax.text(x+w/2,y+h*.30,detail,ha='center',va='center',fontsize=9.2,color=MUTED)


def arrow(x1,y1,x2,y2):
    ax.annotate('',xy=(x2,y2),xytext=(x1,y1),arrowprops={'arrowstyle':'->','color':MUTED,'lw':1.25})


box(.257,.73,.486,.22,'Registry trên Anvil','Decision ID và hai hash đã đăng ký',BLUE,'#EFF5FC')
ax.text(.5,.63,'Đối chiếu với cùng hai hash trên chuỗi',ha='center',va='center',fontsize=10)
arrow(.5,.72,.5,.67)
for y, name, action, comparison, outcome, color, tint in [
    (.36,'Bản ghi gốc','Tính lại hai hash','Cả hai hash khớp','VERIFIED',TEAL,'#E6F4ED'),
    (.06,'Bản sao đã sửa','Tính lại hai hash','Hash bản ghi sai lệch','MISMATCH',RED,'#FBECEF'),
]:
    box(.01,y,.27,.20,name,action)
    box(.347,y,.305,.20,'Kiểm tra commitment',comparison)
    box(.73,y,.26,.20,outcome,f'{len(audit)}/{len(audit)} hồ sơ',color,tint)
    arrow(.289,y+.10,.337,y+.10); arrow(.661,y+.10,.72,y+.10)
save(fig, '07_anvil_verification', 'Nguồn  •  heloc_retrained_audit/summary.json. Trong phép sửa P(Bad), hash phiên bản mô hình vẫn khớp.')


sepolia = read('artifacts/sepolia_t5_publicnode/window-1/summary.json')
fig, ax = plt.subplots(figsize=(9.7,5.65))
title(fig, 'Giao dịch Sepolia mất bao lâu để có biên nhận?', 'Cửa sổ đo thứ nhất  •  PublicNode  •  15 giao dịch mỗi thao tác, không có timeout')
fig.subplots_adjust(left=.115,right=.96,bottom=.155,top=.73)
ax.set(xlim=(0,32),ylim=(0,1.045),xlabel='Thời gian từ lúc gửi đến khi nhận biên nhận (giây)',
       ylabel='Tỷ lệ tích lũy')
ax.set_xticks(np.arange(0,33,4))
ax.set_yticks(np.linspace(0,1,6)); ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
ax.grid(color=GRID); ax.set_axisbelow(True)
for operation,name,color,linestyle in [('grant','Cấp quyền',TEAL,'-'),('register','Đăng ký',BLUE,'--'),('revoke','Thu hồi quyền',RED,'-.')]:
    raw = sepolia['latencies_seconds'][operation]
    assert len(raw) == 15 and all(isinstance(value, (float,int)) for value in raw)
    sorted_values = np.sort(raw)
    x = [0,*sorted_values,32]
    y = [0,*[i/len(raw) for i in range(1,len(raw)+1)],1]
    ax.step(x,y,where='post',color=color,linestyle=linestyle,lw=2,label=name)
    if operation == 'register':
        by_ten = sum(value <= 10 for value in raw)
        ax.scatter([10],[by_ten/len(raw)], color=color,zorder=5,s=28)
        ax.annotate(f'{by_ten}/{len(raw)} lượt đăng ký\ncó biên nhận trong 10 giây',
                    xy=(10,by_ten/len(raw)),xytext=(15,.48),fontsize=10,
                    arrowprops={'arrowstyle':'->','lw':1,'color':BLUE},color=INK)
ax.axvline(10,color=MUTED,linestyle=':',lw=1)
ax.legend(loc='lower left',bbox_to_anchor=(0,1.02),ncol=3,frameon=False,borderaxespad=0,fontsize=10)
save(fig, '08_sepolia_ecdf', 'Nguồn  •  sepolia_t5_publicnode/window-1/summary.json. Mốc 10 giây dùng để minh họa cách đọc.')
