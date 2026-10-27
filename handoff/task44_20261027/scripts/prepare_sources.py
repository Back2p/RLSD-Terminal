#!/usr/bin/env python3
"""Freeze existing public historical sources only. No remote/server execution."""
import hashlib
import json
import pathlib
import subprocess

HERE = pathlib.Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
BASE = "301d49c2ce5c1d298b689249ae351a39e3ab5e55"
ALIGN = "handoff/chatgpt_codex_alignment_20261027"
ledger = []


def git_bytes(ref, path):
    return subprocess.check_output(["git", "show", f"{ref}:{path}"], cwd=REPO)


def archive(sid, ref, path, data=None, **extra):
    commit = subprocess.check_output(["git", "rev-parse", ref], cwd=REPO, text=True).strip()
    if data is None:
        data = git_bytes(commit, path)
    target = HERE / "evidence" / sid / pathlib.Path(path).name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    ledger.append(dict(id=sid, source_commit=commit, source_path=path,
        source_url=f"https://github.com/Back2p/RLSD-Terminal/blob/{commit}/{path}",
        archive=str(target.relative_to(HERE)), sha256=hashlib.sha256(data).hexdigest(),
        bytes=len(data), **extra))


old_ledger = json.loads(git_bytes(BASE, f"{ALIGN}/evidence/SOURCE_LEDGER.json"))
allowed = set([f"S{i:02}" for i in range(1,14)] + [f"S{i:02}" for i in range(18,34)] + ["H01","H02","H03","H04"])
assert not allowed.intersection({"S15", "S16", "S34", "L01", "L02", "L03", "LIVE_STATUS"})
for item in old_ledger:
    if item["id"] not in allowed:
        continue
    data = git_bytes(BASE, f"{ALIGN}/{item['archive']}")
    assert hashlib.sha256(data).hexdigest() == item["sha256"]
    archive(item["id"], BASE, f"{ALIGN}/{item['archive']}", data=data,
            upstream_source_commit=item.get("source_commit", "LOCAL_PRESENTATION_ARCHIVED_BY_ALIGNMENT"),
            upstream_source_path=item.get("source_path"),
            upstream_source_url=item.get("url"), note="Exact archived source; not a fresh experiment or server read.")

for sid, ref, path in [
    ("B01", BASE, f"{ALIGN}/SHARED_FACT_BASELINE_REVISED.md"),
    ("B02", BASE, f"{ALIGN}/EXPERIMENT_REGISTER.md"),
    ("B03", BASE, f"{ALIGN}/STATUS_EVIDENCE_CLARIFICATION.md"),
    ("M01", "3a85ef125345904cbee7b6b1e6aea4852ca40732", "handoff/thesis_supervisor_20261027/PHENOMENON_TO_CAUSE_INITIAL_ANALYSIS.md"),
    ("X01", "65b33de67336c3e21f1975cc3f12689558966fb8", "handoff/task102/TASK102_FAILURE_TAXONOMY_104.csv"),
    ("X02", "65b33de67336c3e21f1975cc3f12689558966fb8", "handoff/task102/TASK102_PAIRED_SLOT_MATRIX.csv"),
    ("X03", "65b33de67336c3e21f1975cc3f12689558966fb8", "handoff/task102/TASK102_SCORE_MATRIX.csv"),
    ("X04", "65b33de67336c3e21f1975cc3f12689558966fb8", "handoff/task102/TASK102_FAILURE_MECHANISM_ANALYSIS.md"),
    ("X05", "65b33de67336c3e21f1975cc3f12689558966fb8", "handoff/task102/TASK102_EVIDENCE_INDEX.md"),
    ("X06", "90dddff0a0a93fd66952ee8e36c60da0e4a37e9c", "handoff/task43_20261027/EPISODE_RUNTIME_METADATA.csv"),
    ("X07", "90dddff0a0a93fd66952ee8e36c60da0e4a37e9c", "handoff/task43_20261027/SUMMARY.json"),
    ("F01", "964877503a84d8dcbe9a5136625a0d3f303abf00", "docs/evidence/formal_poc_v1/formal_results_aggregate.json"),
    ("F02", "964877503a84d8dcbe9a5136625a0d3f303abf00", "docs/evidence/formal_poc_v1/formal_results_analysis.json"),
    ("F03", "964877503a84d8dcbe9a5136625a0d3f303abf00", "scripts/parse_formal_training_run.py"),
    ("F04", "08019a648da22f7e6523633754e5309bca2410ee", "docs/31_TURN_CREDIT_GATING_PILOT_REPORT.md"),
    ("N01", "66490f7bff676de7d60d2aa53956a2865a73ba30", "docs/156_WEEKLY_N20_FIVE_CONDITION_RESULT_SEAL.md"),
    ("N02", "66490f7bff676de7d60d2aa53956a2865a73ba30", "docs/evidence/formal_v23_monday_n36_pilot/post_incident_n20/n20_endpoint_canonical_ledger.json"),
    ("N03", "66490f7bff676de7d60d2aa53956a2865a73ba30", "docs/evidence/formal_v23_monday_n36_pilot/post_incident_n20/n20_endpoint_result_index.json"),
    ("C01", "edf8d5f82314efed5b5c58cc35b7c43cbcfa30ae", "handoff/task88/TASK88_B_V3_DEV_COMPARE.md"),
    ("C02", "cb5f2227c041b0b3c7dc34eaa2d4bc1935c1de87", "handoff/task89/TASK89_FINAL_CLOSEOUT.md"),
    ("C03", "3ce5b7168839c930fed343933be69d15f30b4136", "handoff/task96/TASK96_H_FIXED40_DEV_CLOSEOUT.md"),
    ("C04", "5d82efd4facdb741decd6a0abcdd66da8d638985", "handoff/task90/phase_b/TASK90_FIXED_DEV_COMPARE.md"),
    ("C05", "b875e8469cc9336f7345d41df68f3ebb7873dce2", "handoff/task98prod/TASK98_PROD_FINAL_CLOSEOUT.md"),
    ("C06", "a451f2f2b6d61deb544e0c3824470ceb0c567c66", "handoff/task87/TASK87_DATA_SUPPLY_AUDIT.md"),
    ("C07", "aa32b68cdcd4d00b8487ff473513ab58603d6ba9", "handoff/task97/TASK97_DATA_AND_RUNTIME_GATE.md"),
    ("P01", "69248480c515e71373aebf2ede214ce194b76c18", "handoff/weekly_20261020/WEEKLY_REPORT_3MIN.pptx"),
    ("P02", "69248480c515e71373aebf2ede214ce194b76c18", "handoff/weekly_20261020/WEEKLY_PPT_QA.md"),
    ("P03", "69248480c515e71373aebf2ede214ce194b76c18", "handoff/weekly_20261020/slide_previews/slide-1.png"),
    ("P04", "69248480c515e71373aebf2ede214ce194b76c18", "handoff/weekly_20261020/slide_previews/slide-2.png"),
    ("P05", "69248480c515e71373aebf2ede214ce194b76c18", "handoff/weekly_20261020/slide_previews/slide-3.png"),
]:
    archive(sid, ref, path)

# The actual local HTML is an authorized reporting asset, not a private chat attachment.
manifest = json.loads(git_bytes(BASE, f"{ALIGN}/evidence/HTML_ORIGINAL_FILE_MANIFEST.json"))
html_root = pathlib.Path(manifest["source_directory"])
for sid, name in [("H05","index.html"),("H06","template.html"),("H07","preview.png")]:
    expected = next(x for x in manifest["files"] if x["path"] == name)
    data = (html_root / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == expected["sha256"]
    archive(sid, BASE, f"{ALIGN}/evidence/HTML_ORIGINAL_FILE_MANIFEST.json", data=data,
        note="Original local presentation file, verified against the accepted hash manifest.",
        original_local_path=str(html_root/name), original_filename=name)
    # Use its own filename to keep image/HTML readers usable.
    target = HERE / ledger[-1]["archive"]
    replacement = target.with_name(name)
    target.rename(replacement)
    ledger[-1]["archive"] = str(replacement.relative_to(HERE))

(HERE / "evidence/SOURCE_LEDGER.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=2)+"\n")
index=["# 固定来源与证据边界", "",
    "本轮复算只读取包内既有Git/本地汇报，不访问原服务器。S/H沿用对齐来源ID；F为Formal/pilot，N为旧N20，X为历史补充，P为原PPT，B为已接受基线，M为待核验备忘录，C为原closeout/门禁。",
    "", "Task39仅在B01/B02使用已接受的非隔离汇总；不纳入其运行/heldout/SIF/答案资产。原始reward、优势代理和报告汇总分层登记。",
    "", "| ID | 包内来源 | 固定Git来源 | SHA256 |", "|---|---|---|---|"]
for e in ledger:
    u=e.get("upstream_source_url") or e["source_url"]
    label=e.get("upstream_source_commit") or e["source_commit"]
    index.append(f"| {e['id']} | [{pathlib.Path(e['archive']).name}]({e['archive']}) | [{label}]({u}) | `{e['sha256']}` |")
index += ["", "H05–H07为真实本地HTML/模板/预览，经301d49c已接受manifest核验后完整归档；不是私人会话附件或十五页PPTX。",
    "", "Formal v1 F01的字段来自F03：16行masked优势分成四组，每行L1≤1e-7视为零；322/800称零优势组代理。本轮不读取旧pickle，不将其与v12直接reward普查合并。",
    "", "新增原论文核查见[evidence/PRIMARY_LITERATURE_REVIEW.json](evidence/PRIMARY_LITERATURE_REVIEW.json)，任务恢复及范围见[evidence/TASK_REQUEST_SNAPSHOT.json](evidence/TASK_REQUEST_SNAPSHOT.json)。",
    "", "主要缺口：DEV成功行部分逐轨迹字段未保留；U4完整反馈/终态/Verifier receipt缺失；旧v12启动R0字节身份未证。文件一致性不证明根因唯一、评分语义正确或能力泛化。"]
(HERE/"EVIDENCE_INDEX.md").write_text("\n".join(index)+"\n")
print(json.dumps(dict(source_files=len(ledger), bytes=sum(x["bytes"] for x in ledger)), ensure_ascii=False))
