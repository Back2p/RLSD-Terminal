"""Build the evidence-backed, offline HTML weekly deck and standalone SVG figures."""
from pathlib import Path
import csv
import json
import re
import html
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
ASSETS = HERE / 'assets'
ASSETS.mkdir(exist_ok=True)

names = ['M0', 'M3', '扩展 SFT', 'Step3', 'DeepSeek Flash', 'DeepSeek V4 Pro']
keys = ['m0', 'm3', 'sft', 'step3', 'flash', 'pro']
colors = ['#a9adb3', '#65778b', '#a8896b', '#800000', '#16847a', '#242c3d']
tasks = [
 ('952b8148', '配置修改与精确日志', '更新 YAML/TOML，并生成精确格式的 planner 日志'),
 ('08d6deda', '系统诊断日志', '生成多段系统诊断日志并附 CPU 信息'),
 ('a01cdd99', '包复制与 manifest', '复制二进制包、生成 manifest，并写校验日志'),
 ('1d4e5ca1', '配置与符号链接', '配置文件、符号链接与精确操作日志'),
 ('665388ba', '错误日志统计', '统计错误日志，按阈值判定并写 JSON 摘要'),
 ('3e3b1919', '文件镜像与大小', 'rsync 镜像两个文件并记录文件大小'),
 ('4b4baeb2', 'RSA 权限与指纹', 'RSA 密钥、权限设置与指纹审计日志'),
 ('6943a3e3', '登录 CSV 与可疑 IP', '整理失败登录日志 CSV，并生成可疑 IP 列表'),
 ('a539b78a', '备份校验与报告', '校验两个备份文件，并生成精确校验报告'),
 ('bee558b4', 'Markdown 尾随空白', '递归扫描 Markdown 尾随空白，输出路径、行号和原始整行'),
]
historical_path = ROOT / 'outputs/2026-10-20_task101_task102_handoff/task102_capability/TASK102_SLOT_MATRIX_40.csv'
sft_path = ROOT / '.task129-structured-verifier-20261022/handoff/task121/TASK121_PAIRED_TASK_ANALYSIS.csv'
step3_path = ROOT / 'RLSD-Terminal-step3-dev40-r4-20261026/docs/TASK117_V12_STEP3_DEV40_R4_RESULT.md'
with historical_path.open() as f:
    historical = {(r['task_id'], int(r['eval_seed']), int(r['eval_slot'])): r for r in csv.DictReader(f)}
with sft_path.open() as f:
    expanded = {(r['task_id'], int(r['seed']), int(r['slot'])): int(r['candidate_reward']) for r in csv.DictReader(f)}
step3 = dict((m[0], int(m[1])) for m in re.findall(r'\| `task_000000_([0-9a-f]{8})` \| [A-Z_]+ \| ([04])/4 \|', step3_path.read_text()))
assert len(step3) == 10
slots = []
for short, _, _ in tasks:
    for seed, slot in [(311, 0), (311, 1), (313, 0), (313, 1)]:
        k = ('task_000000_' + short, seed, slot)
        r = historical[k]
        assert k in expanded
        slots.append({'task': short, 'seed': seed, 'slot': slot, 'scores': [
            int(r['M0_reward']), int(r['M3_reward']), expanded[k], int(step3[short] == 4),
            int(r['DeepSeek-Flash_reward']), int(r['DeepSeek-V4-Pro_reward'])]})
matrix = [[sum(s['scores'][j] for s in slots if s['task'] == t[0]) for j in range(6)] for t in tasks]
totals = [sum(s['scores'][j] for s in slots) for j in range(6)]
assert totals == [20, 24, 28, 28, 31, 36]
pairs = {}
for j, key in enumerate(keys):
    a, b = [s['scores'][j] for s in slots], [s['scores'][3] for s in slots]
    pairs[key] = {'both': sum(x and y for x,y in zip(a,b)), 'left': sum(x and not y for x,y in zip(a,b)),
                  'step3': sum(y and not x for x,y in zip(a,b)), 'neither': sum(not x and not y for x,y in zip(a,b)),
                  'delta': [row[3] - row[j] for row in matrix]}
data = {'date': '2026-10-26', 'models': [{'key': k, 'name': n, 'score': s, 'color': c} for k,n,s,c in zip(keys,names,totals,colors)],
        'tasks': [{'id': t[0], 'name': t[1], 'description': t[2], 'scores': row} for t,row in zip(tasks,matrix)],
        'slots': slots, 'pairs': pairs, 'sources': [str(historical_path), str(sft_path), str(step3_path)],
        'training_progress': {'source': 'Supervisor accepted v12 closeout and Phase A in this conversation',
                              'completed_updates_after_batch': [0,1,2,3,3], 'note': 'Batch 4 has zero episode advantage; no fourth update.'}}
(HERE / 'data.json').write_text(json.dumps(data, ensure_ascii=False, indent=2))

plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 13, 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.spines.left': False, 'axes.edgecolor': '#d7d7d7',
                     'axes.labelcolor': '#5d626b', 'xtick.color': '#6e747c', 'ytick.color': '#303640',
                     'svg.fonttype': 'none', 'savefig.transparent': True})

def save(fig, name):
    path = ASSETS / name
    fig.savefig(path, format='svg', bbox_inches='tight')
    plt.close(fig)
    text = path.read_text()
    return text[text.index('<svg'):]

fig, ax = plt.subplots(figsize=(12.8, 5.6))
labels = ['M0', 'M3', 'Extended SFT', 'Step3', 'DeepSeek Flash', 'DeepSeek V4 Pro']
y = np.arange(6)
ax.barh(y, [s*2.5 for s in totals], color=colors, height=.52)
for i,s in enumerate(totals):
    ax.text(s*2.5 + 1.4, i, f'{s}/40  ·  {s*2.5:g}%', va='center', fontsize=16, fontweight='bold', color=colors[i])
ax.set_yticks(y, labels, fontsize=16)
ax.invert_yaxis(); ax.set_xlim(0,108); ax.set_xticks([0,20,40,60,80,100], ['0','20','40','60','80','100%'])
ax.grid(axis='x', color='#e8e8e8'); ax.set_axisbelow(True); ax.tick_params(length=0, pad=10)
ax.set_xlabel('Fixed DEV40 success rate', labelpad=15)
score_svg = save(fig, 'six-model-scores.svg')

fig, ax = plt.subplots(figsize=(13.6, 5.3))
x = np.arange(0,41)
for j,(key,name,color) in enumerate(zip(keys,labels,colors)):
    line, = ax.plot(x, np.r_[0,np.cumsum([s['scores'][j] for s in slots])], color=color,
                    linewidth=3 if j==3 else 1.9, alpha=1 if j==3 else .8, label=name,
                    linestyle='-' if j in [3,4,5] else ['--',':','-.'][j])
    line.set_gid('curve-' + key)
ax.set_xlim(0,40); ax.set_ylim(0,40); ax.set_xticks(range(0,41,4)); ax.set_yticks(range(0,41,5))
ax.set_xlabel('Slots counted (fixed task order; not training steps)', labelpad=12)
ax.set_ylabel('Cumulative successes', labelpad=10); ax.grid(color='#ececec'); ax.tick_params(length=0)
ax.legend(loc='upper left', frameon=False, ncol=3, fontsize=11)
cumulative_svg = save(fig, 'cumulative-slot-results.svg')

fig, ax = plt.subplots(figsize=(10.5, 4.8))
ax.step([0,1,2,3,4], [0,1,2,3,3], where='post', color='#800000', linewidth=3)
ax.scatter([0,1,2,3,4], [0,1,2,3,3], color='#800000', s=75, zorder=3)
ax.scatter([5], [5], facecolors='none', edgecolors='#aaa', s=110)
ax.annotate('Budget only; not completed', (5,5), xytext=(3.05,4.65), fontsize=11, color='#7c8188')
ax.annotate('Step3 checkpoint', (3,3), xytext=(1.5,3.75), color='#800000', fontsize=14,
            arrowprops={'arrowstyle':'-', 'color':'#800000'})
ax.annotate('Batch 4: zero advantage\nNo optimizer update', (4,3), xytext=(3.6,1.3), color='#5d626b', fontsize=12,
            arrowprops={'arrowstyle':'-', 'color':'#9b9fa6'})
ax.set_xlim(-.2,5.3); ax.set_ylim(-.1,5.4); ax.set_xticks(range(6)); ax.set_yticks(range(6))
ax.set_xlabel('Rollout batch completed'); ax.set_ylabel('Completed global optimizer updates')
ax.grid(color='#ececec'); ax.tick_params(length=0)
training_svg = save(fig, 'real-update-progress.svg')

template = (HERE / 'template.html').read_text()
slide_count = template.count('<section class="slide')
speech_path = HERE / '逐页讲解逐字稿.md'
if speech_path.exists():
    speeches = re.split(r'^## 第\d+页｜[^\n]*\n', speech_path.read_text(), flags=re.M)[1:]
    assert len(speeches) == slide_count, 'Speaker script and deck slide counts differ'
    speech_iter = iter(speeches)
    template = re.sub(r'data-notes="[^"]*"',
                      lambda _: 'data-notes="' + html.escape(next(speech_iter).strip().replace('\n\n', '<br><br>'), quote=True) + '"',
                      template)
page_index = iter(range(1, slide_count + 1))
template = re.sub(r'<span>\d{2} / 12(.*?)</span>',
                  lambda m: f'<span>{next(page_index):02d} / {slide_count}{m.group(1)}</span>', template)
template = template.replace('id="counter">1 / 12', f'id="counter">1 / {slide_count}')
template = template.replace('this.showSlide(11)', 'this.showSlide(this.slides.length-1)')
for token,value in [('__DATA__',json.dumps(data, ensure_ascii=False)), ('__SCORES__',score_svg),
                    ('__CUMULATIVE__',cumulative_svg), ('__TRAINING__',training_svg)]:
    template = template.replace(token,value)
(HERE / 'index.html').write_text(template)
print(json.dumps({'html':str(HERE/'index.html'),'slides':slide_count,'totals':totals,'slots':len(slots),'pair_sft_step3':pairs['sft']},ensure_ascii=False))
