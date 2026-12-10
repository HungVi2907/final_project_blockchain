"""Build the short Vietnamese report from frozen experiment artifacts."""
import csv
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib.font_manager import FontProperties
import numpy as np
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs'
FIG = OUT / 'figures/heloc_results'
FIG.mkdir(parents=True, exist_ok=True)
TEAL, INK, BLUE, RED = '#007669', '#15372F', '#3F6EA3', '#A7364F'
FONT = Path('C:/Windows/Fonts/arial.ttf')
BOLD = Path('C:/Windows/Fonts/arialbd.ttf')
pdfmetrics.registerFont(TTFont('ArialVI', str(FONT)))
pdfmetrics.registerFont(TTFont('ArialVI-Bold', str(BOLD)))
pdfmetrics.registerFontFamily('ArialVI', normal='ArialVI', bold='ArialVI-Bold')
plt.rcParams.update({'font.family': FontProperties(fname=str(FONT)).get_name(),
                     'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.labelcolor': INK, 'text.color': INK, 'xtick.color': INK, 'ytick.color': INK,
                     'svg.fonttype': 'none', 'axes.edgecolor': '#B1CEC2'})


def read_json(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def read_csv(name):
    with (ROOT / name).open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def savefig(fig, name):
    fig.savefig(FIG / f'{name}.png', dpi=240, bbox_inches='tight', facecolor='white')
    fig.savefig(FIG / f'{name}.svg', bbox_inches='tight', facecolor='white')
    plt.close(fig)


metrics = read_csv('artifacts/heloc_standard_v1/results/metrics.csv')
test = {r['model']: r for r in metrics if r['split'] == 'test'}
validation = {r['model']: r for r in metrics if r['split'] == 'validation'}
xai = read_json('artifacts/heloc_retrained_xai/summary.json')
examples = read_json('artifacts/heloc_retrained_xai/examples.json')
audit = read_json('artifacts/heloc_retrained_audit/summary.json')
sepolia = read_json('artifacts/sepolia_t5_publicnode/window-1/summary.json')
global_shap = read_csv('artifacts/heloc_retrained_xai/global_importance.csv')
journal = [json.loads(line) for line in (ROOT / 'artifacts/sepolia_t5_publicnode/window-1/transactions.jsonl').read_text().splitlines()]
confirmed = [r for r in journal if r.get('status') == 'CONFIRMED']
assert all(len([r for r in confirmed if r['operation'] == op]) == 15 for op in ['grant', 'register', 'revoke'])
assert len(examples) == len(audit) == 3
assert xai['test_rows'] == 1168 and xai['features'] == 43

# Conceptual workflow: vector-native shapes preserve labels and exact topology.
fig, ax = plt.subplots(figsize=(7.2, 1.8))
ax.set_xlim(0, 10); ax.set_ylim(0, 2); ax.axis('off')
labels = [('HELOC test', '43 đặc trưng'), ('XGBoost', 'P(Bad) + TreeSHAP'),
          ('JSON v2 / SQLite', 'Chuẩn hóa + SHA-256'), ('Registry Vyper', 'ID + hai commitment')]
for i, (title, subtitle) in enumerate(labels):
    x = .05 + i * 2.52
    ax.add_patch(FancyBboxPatch((x, .8), 2.23, .86, boxstyle='round,pad=0.04,rounding_size=0.09',
                               facecolor='#E4F3EC' if i < 3 else '#E6EDF7', edgecolor='#B1CEC2'))
    ax.text(x+1.115, 1.36, title, ha='center', va='center', fontsize=10, weight='bold')
    ax.text(x+1.115, 1.04, subtitle, ha='center', va='center', fontsize=8.6)
    if i < 3:
        ax.annotate('', xy=(x+2.47, 1.23), xytext=(x+2.27, 1.23), arrowprops={'arrowstyle': '->', 'color': TEAL, 'lw': 1.5})
ax.text(5, .35, 'Xác minh: tính lại hash off-chain và đối chiếu với commitment trên chuỗi', ha='center', fontsize=9)
savefig(fig, '01_workflow')

fig, ax = plt.subplots(figsize=(7.2, 2.8))
top = global_shap[:7][::-1]
names = [r['feature'] for r in top]; values = [float(r['mean_abs_shap_log_odds']) for r in top]
ax.barh(names, values, color=TEAL, height=.63)
ax.set_xlabel('Trung bình |SHAP| trên 1.168 hồ sơ test (log-odds)')
ax.set_xlim(0, .53); ax.tick_params(axis='y', labelsize=9)
ax.xaxis.grid(True, color='#E1EFE9'); ax.set_axisbelow(True)
for i, value in enumerate(values): ax.text(value+.007, i, f'{value:.3f}', va='center', fontsize=9)
fig.subplots_adjust(left=.43, right=.98, bottom=.22, top=.98)
savefig(fig, '02_global_shap')

e = next(e for e in examples if e['source_position'] == 0)
contributions = sorted(e['explanation']['feature_contributions'], key=lambda x: abs(x['value']), reverse=True)
entries = contributions[:5] + [{'feature': '38 đặc trưng còn lại (tổng)', 'value': sum(c['value'] for c in contributions[5:])}]
entries = entries[::-1]
fig, ax = plt.subplots(figsize=(7.2, 2.5))
v = [c['value'] for c in entries]
ax.barh([c['feature'] for c in entries], v, color=[TEAL if x >= 0 else BLUE for x in v], height=.62)
ax.axvline(0, color=INK, lw=.7); ax.set_xlim(min(-.1, min(v)-.08), max(v)+.10)
ax.set_xlabel('Đóng góp vào log-odds lớp Bad (có dấu)'); ax.tick_params(axis='y', labelsize=9)
for i, value in enumerate(v):
    ax.text(value+(.009 if value >= 0 else -.009), i, f'{value:+.3f}', va='center', ha='left' if value >= 0 else 'right', fontsize=9)
fig.subplots_adjust(left=.43, right=.98, bottom=.23, top=.98)
savefig(fig, '03_local_shap')

fig, ax = plt.subplots(figsize=(7.2, 2.55))
ops, labels = ['grant', 'register', 'revoke'], ['Cấp quyền', 'Đăng ký', 'Thu hồi quyền']
for i, op in enumerate(ops):
    vals = sepolia['latencies_seconds'][op]
    ax.scatter(np.array(vals), i+np.linspace(-.12,.12,len(vals)), color=BLUE, alpha=.75, s=23, label='Từng giao dịch' if i==0 else None)
    center = sepolia['measured_by_operation'][op]['median_seconds']
    ax.plot([center,center], [i-.23,i+.23], color=TEAL, lw=3, label='Trung vị' if i==0 else None)
ax.set_yticks(range(3), labels); ax.invert_yaxis(); ax.set_xlim(0,35)
ax.set_xlabel('Thời gian gửi đến nhận biên nhận (giây)'); ax.xaxis.grid(True, color='#E1EFE9'); ax.set_axisbelow(True)
ax.legend(loc='lower right', frameon=False, fontsize=9)
fig.subplots_adjust(left=.18, right=.98, bottom=.24, top=.96)
savefig(fig, '04_sepolia_latency')

# Short, deliberately paginated report.
styles = {
    'title': ParagraphStyle('title', fontName='ArialVI-Bold', fontSize=23, leading=28, textColor=colors.HexColor(INK), spaceAfter=10),
    'subtitle': ParagraphStyle('subtitle', fontName='ArialVI', fontSize=10, leading=14, textColor=colors.HexColor('#3D5A50'), spaceAfter=12),
    'h': ParagraphStyle('h', fontName='ArialVI-Bold', fontSize=13, leading=17, textColor=colors.HexColor(TEAL), spaceBefore=10, spaceAfter=7),
    'body': ParagraphStyle('body', fontName='ArialVI', fontSize=10.2, leading=14.5, textColor=colors.HexColor(INK), spaceAfter=7),
    'caption': ParagraphStyle('caption', fontName='ArialVI', fontSize=8.3, leading=11.3, textColor=colors.HexColor('#3D5A50'), spaceAfter=9),
    'small': ParagraphStyle('small', fontName='ArialVI', fontSize=8.0, leading=11, textColor=colors.HexColor('#3D5A50'), spaceAfter=4),
    'cell': ParagraphStyle('cell', fontName='ArialVI', fontSize=9, leading=12),
}
story=[]
def para(text, style='body'):
    story.append(Paragraph(text, styles[style]))
def image(name, width=17.4*cm):
    path=FIG / f'{name}.png'
    from PIL import Image as PILImage
    with PILImage.open(path) as im: w,h=im.size
    story.append(Image(str(path), width=width, height=width*h/w))
def table(rows, widths):
    data=[[Paragraph(str(c), styles['cell']) for c in row] for row in rows]
    t=Table(data, colWidths=widths, repeatRows=1, hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#E1EFE9')),
                          ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F5F9F6')]),
                          ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),7),
                          ('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),6),
                          ('BOTTOMPADDING',(0,0),(-1,-1),6),
                          ('LINEBELOW',(0,0),(-1,0),.7,colors.HexColor('#B1CEC2'))]))
    story.append(t);story.append(Spacer(1,8))

para('SUPER BELLS  /  IS355  /  KẾT QUẢ THỰC NGHIỆM', 'subtitle')
para('Rủi ro tín dụng có giải thích<br/>và kiểm toán bằng blockchain', 'title')
para('Báo cáo ngắn · Cập nhật ngày 27/11/2026<br/>FICO HELOC · XGBoost huấn luyện lại ngày 25/11 · Sepolia: cửa sổ đo thứ nhất', 'subtitle')
para('<b>Kết quả chính.</b> Đã có mô hình được chọn, giải thích TreeSHAP cho 1.168 hồ sơ test, luồng tạo và xác minh bản ghi trên Anvil, cùng 45 giao dịch thử nghiệm thành công trong cửa sổ Sepolia đầu tiên. Báo cáo phản ánh nguyên mẫu nghiên cứu và kết quả đã lưu tại thời điểm trên.')
para('1. Mục tiêu và luồng thực hiện', 'h')
para('Hệ thống dự đoán xác suất hồ sơ thuộc lớp rủi ro Bad, giải thích đóng góp của các đặc trưng và kiểm tra bản ghi có thay đổi sau khi đăng ký hay không. Dữ liệu và giải thích lưu off-chain; hợp đồng chỉ nhận Decision ID và hai commitment.')
image('01_workflow')
para('Hình 1. Luồng XGBoost → TreeSHAP → bản ghi chuẩn hóa → cam kết blockchain. Xác minh hash chứng minh bản ghi khớp cam kết theo điều kiện kiểm tra.', 'caption')
para('2. Huấn luyện và lựa chọn mô hình', 'h')
para('Dữ liệu có <b>43 đặc trưng</b>; train/validation/test lần lượt gồm <b>3.739 / 935 / 1.168</b> hồ sơ. Nhãn 1 = Bad, 0 = Good. Tìm siêu tham số bằng CV phân tầng 4 fold trên train; chọn mô hình theo Average Precision (AP) validation và chọn ngưỡng tối đa hóa F1 validation. [1]')
rows=[['Mô hình','AP validation','AUC test','AP test','F1 test']]
for model,label in [('LR','Logistic Regression'),('RF','Random Forest'),('XGB','XGBoost')]:
    rows.append([label,*[f'{float(v):.4f}'.replace('.',',') for v in [validation[model]['average_precision'], test[model]['roc_auc'],test[model]['average_precision'],test[model]['f1']]]])
table(rows,[5.1*cm,3.0*cm,3.0*cm,3.0*cm,3.0*cm])
para('<b>XGBoost được chọn</b> vì AP validation cao nhất (0,7667), với ngưỡng P(Bad) ≈ 0,4325. Logistic Regression có AUC và F1 test cao hơn một chút; khoảng cách nhỏ chưa đủ để khẳng định XGBoost vượt trội rõ rệt.')

story.append(PageBreak())
para('3. Giải thích XGBoost bằng TreeSHAP', 'h')
para('Dùng TreeSHAP chính xác, chế độ <i>tree-path-dependent</i> của XGBoost 2.1.4. Giá trị nền lấy từ thống kê đường đi của cây đã huấn luyện; không dùng tệp 100 dòng nền. Giải thích nằm trong <b>không gian log-odds lớp Bad</b>, không phải phần trăm xác suất. [2]')
para('Đã tính <b>1.168 × 43 đóng góp</b>. Sai số lớn nhất giữa giá trị nền cộng tổng SHAP và đầu ra raw là <b>5,96 × 10<super>-7</super></b>. Sigmoid của đầu ra raw khớp xác suất mô hình; chênh lệch với dự đoán test đã lưu chỉ khoảng 5,55 × 10<super>-17</super>.')
image('02_global_shap')
para('Hình 2. Bảy đặc trưng đứng đầu theo trung bình |SHAP|. Đây là độ lớn đóng góp theo mô hình; không thể suy ra chiều ảnh hưởng chung từ biểu đồ này.', 'caption')
para('Đặc trưng <b>ExternalRiskEstimate_geq_70</b> đứng đầu (0,4568), tiếp theo là <b>NetFractionRevolvingBurden_geq_50</b> (0,1791) và <b>NoDelqEver</b> (0,1357). Các biến là đặc trưng đã xử lý của bộ HELOC; thứ hạng không phải bằng chứng nhân quả.')
image('03_local_shap')
base=e['explanation']['base_value']; margin=e['explanation']['model_output']
para(f'Hình 3. Hồ sơ test vị trí 0: P(Bad) = 70,45%, nhãn thật Bad, vượt ngưỡng 43,25%. Nền {base:+.4f} cộng các đóng góp cho đầu ra {margin:+.4f} log-odds; sigmoid chuyển thành xác suất. Năm đóng góp lớn nhất và tổng 38 biến còn lại được hiển thị.', 'caption')
para('Ở hồ sơ này, ExternalRiskEstimate_geq_70 và AvgYearsInFile_geq_5 có đóng góp dương vào log-odds Bad. Diễn giải chỉ áp dụng cho hồ sơ, mô hình và phương pháp SHAP đã chọn; không quy thành lời khuyên thay đổi đặc trưng để bảo đảm đổi quyết định.')

story.append(PageBreak())
para('4. Tích hợp, kiểm toán và thử nghiệm Sepolia', 'h')
para('<b>Anvil.</b> Dashboard tạo dự đoán và SHAP từ hồ sơ test đã xử lý, sinh bản ghi schema v2 và đăng ký hai commitment. Ba hồ sơ đại diện có kết quả sau; phép sửa thay xác suất và tính lại canonical bytes, giữ cam kết on-chain gốc. [3]')
rows=[['Trường hợp / vị trí test','P(Bad)','Bản gốc','Bản sửa']]
labels={'true_bad':'Bad dự đoán đúng / 0','missed_bad':'Bad bị bỏ sót / 1','false_alarm':'Good bị báo nhầm / 4'}
for r in audit: rows.append([labels[r['category']],f"{float(r['risk_probability'])*100:.2f}%".replace('.',','),r['verification'],r['altered_copy_verification']])
table(rows,[7.0*cm,2.4*cm,3.5*cm,4.2*cm])
para('Gas đăng ký Anvil của ba hồ sơ là 93.495–93.507. Các ví dụ này kiểm tra luồng và phát hiện sửa đổi; chưa đủ để kết luận tỷ lệ phát hiện trên mọi kịch bản tấn công.', 'caption')
para('<b>Sepolia - cửa sổ 1.</b> Hoàn tất <b>15 chu kỳ / 45 giao dịch</b> cấp quyền, đăng ký và thu hồi, không có timeout. Commitment là mã băm thử nghiệm, tách biệt với ba bản ghi XGBoost trên Anvil. [4]')
image('04_sepolia_latency')
para('Hình 4. Mỗi điểm là một giao dịch; vạch xanh là trung vị. Thời gian từ gửi đến nhận receipt qua PublicNode, có giãn yêu cầu RPC khoảng 0,7 giây. Một chu kỳ được phục hồi sau lỗi đọc block; đã đối soát trước khi tiếp tục.', 'caption')
rows=[['Thao tác (n = 15)','Trung vị (s)','P95 (s)','Gas trung vị']]
for op,label in [('grant','Cấp quyền'),('register','Đăng ký'),('revoke','Thu hồi')]:
    s=sepolia['measured_by_operation'][op]; gas=median(r['gas'] for r in confirmed if r['operation']==op)
    rows.append([label,f"{s['median_seconds']:.2f}".replace('.',','),f"{s['p95_seconds']:.2f}".replace('.',','),f'{gas:,.0f}'.replace(',','.')])
table(rows,[6.0*cm,3.5*cm,3.5*cm,4.1*cm])
para('5. Giới hạn và bước tiếp theo', 'h')
para('Test fold 5 đã được dự án sử dụng trước đó; chỉ số chưa phản ánh một tập kiểm định mới. SHAP không chứng minh nhân quả; hash không chứng minh mô hình đúng hay công bằng. Sepolia mới có một cửa sổ, chưa đạt kế hoạch hai cửa sổ cách nhau ít nhất sáu giờ. Cần hoàn thành cửa sổ 2 và bổ sung dữ liệu chi tiết cho đối chứng B0/B1/B2.')
para('<b>Nguồn trong workspace</b> (đường dẫn tính từ gốc dự án):', 'small')
for source in ['[1] artifacts/heloc_standard_v1/results/metrics.csv; selection.json trong cùng gói.',
               '[2] artifacts/heloc_retrained_xai/: summary.json, global_importance.csv, examples.json.',
               '[3] artifacts/heloc_retrained_audit/summary.json và receipt theo từng hồ sơ.',
               '[4] artifacts/sepolia_t5_publicnode/window-1/: summary.json, transactions.jsonl.']:
    para(source,'small')

def footer(canvas, doc):
    canvas.saveState();canvas.setStrokeColor(colors.HexColor('#B1CEC2'));canvas.line(1.8*cm,1.5*cm,19.2*cm,1.5*cm)
    canvas.setFont('ArialVI',8);canvas.setFillColor(colors.HexColor('#3D5A50'))
    canvas.drawString(1.8*cm,1.05*cm,'Super Bells · IS355 · Kết quả hiện có ngày 27/11/2026')
    canvas.drawRightString(19.2*cm,1.05*cm,str(doc.page));canvas.restoreState()

pdf=OUT / 'SuperBells_BaoCaoNgan_KetQua_HELOC_XAI_Web3.pdf'
doc=SimpleDocTemplate(str(pdf),pagesize=(21*cm,29.7*cm),rightMargin=1.8*cm,leftMargin=1.8*cm,
                      topMargin=1.65*cm,bottomMargin=1.9*cm,title='Super Bells - Kết quả HELOC, XAI và Web3',author='Super Bells')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
manifest={'pdf':pdf.name,'figure_files':[p.name for p in sorted(FIG.glob('*'))],
          'sources':{str(p.relative_to(ROOT)):sha256(p.read_bytes()).hexdigest() for p in [
              ROOT/'artifacts/heloc_standard_v1/results/metrics.csv', ROOT/'artifacts/heloc_retrained_xai/summary.json',
              ROOT/'artifacts/heloc_retrained_audit/summary.json', ROOT/'artifacts/sepolia_t5_publicnode/window-1/summary.json']}}
(FIG/'provenance.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf-8')
print(pdf)
