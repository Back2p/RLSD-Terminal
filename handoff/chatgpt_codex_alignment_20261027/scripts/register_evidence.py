#!/usr/bin/env python3
"""Archive existing text evidence; no network, models, environments, or tests."""
import hashlib
import json
import pathlib
import subprocess

HERE = pathlib.Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
WORKSPACE = REPO.parent
OUT = HERE / "evidence"
ledger = []


def save(source_id, data, name, **metadata):
    dest = OUT / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    ledger.append(dict(id=source_id, archive=str(dest.relative_to(HERE)),
                       sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), **metadata))


def git_file(source_id, ref, path, repo=REPO):
    commit = subprocess.check_output(["git", "rev-parse", ref], cwd=repo, text=True).strip()
    data = subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=repo)
    save(source_id, data, f"sources/{source_id}/{pathlib.Path(path).name}",
         kind="GIT_SNAPSHOT", source_commit=commit, source_path=path,
         url=f"https://github.com/Back2p/RLSD-Terminal/blob/{commit}/{path}")


for source_id, ref, path in [
    ("S01", "0491576503d16cf1c929a5d9245fc7c4d0cf6ea5", "handoff/weekly_20261020/WEEKLY_EXPERIMENT_RESULTS_BRIEF.md"),
    ("S02", "0491576503d16cf1c929a5d9245fc7c4d0cf6ea5", "handoff/weekly_20261020/WEEKLY_EVIDENCE_INDEX.md"),
    ("S03", "0491576503d16cf1c929a5d9245fc7c4d0cf6ea5", "handoff/weekly_20261020/WEEKLY_PAIRED_SLOTS.csv"),
    ("S04", "65b33de67336c3e21f1975cc3f12689558966fb8", "handoff/task102/TASK102_CAPABILITY_GAP_REPORT.md"),
    ("S05", "65b33de67336c3e21f1975cc3f12689558966fb8", "handoff/task102/TASK102_SLOT_MATRIX_40.csv"),
    ("S06", "65b33de67336c3e21f1975cc3f12689558966fb8", "handoff/task102/TASK102_TASK_CASEBOOK.md"),
    ("S07", "65b33de67336c3e21f1975cc3f12689558966fb8", "handoff/task102/TASK102_TASK_SPEC_ACCEPTANCE.csv"),
    ("S08", "f694c604f30d70866f85400df57b33d5e3a2528e", "docs/TASK117_V12_STEP3_DEV40_R4_RESULT.md"),
    ("S09", "28a168928d43ac1016c4a8906942a50810c0ed04", "handoff/task35_20261026/C3_CREDIT_SIGNAL_AUDIT.md"),
    ("S10", "28a168928d43ac1016c4a8906942a50810c0ed04", "handoff/task35_20261026/derived/C3_UPDATE_GROUP_METRICS.csv"),
    ("S11", "28a168928d43ac1016c4a8906942a50810c0ed04", "handoff/task35_20261026/R0_INITIALIZATION_PROVENANCE.md"),
    ("S12", "e2b62e0fdcd17e08cd74c589264f90cf2a87b035", "handoff/task36_20261026/R0_LIVE_PRESERVATION_RESULT.md"),
    ("S13", "e2b62e0fdcd17e08cd74c589264f90cf2a87b035", "handoff/task36_20261026/R0_HISTORICAL_IDENTITY_VERDICT.md"),
    ("S14", "ea3285dfcea94cacdeef1bfaa90e01510152ed8b", "handoff/task37_20261026/PAIRED_EVAL_REPORT.md"),
    ("S15", "6b82e6903902f600a903e7dd1c6215858cfb987a", "handoff/task39_20261026/TASK39_PROTOCOL_LOCK.md"),
    ("S16", "6b82e6903902f600a903e7dd1c6215858cfb987a", "handoff/task39_20261027/REPLACEMENT_POOL_PROGRESS.md"),
    ("S17", "24e5edd212aef7147aecb1defdfc95624ea184cd", "handoff/task41_20261026/STORAGE_ROOT_CAUSE.md"),
    ("S18", "e0ad2a1", "handoff/task40_20261027/ANALYSIS_SUMMARY.json"),
    ("S19", "e0ad2a1", "handoff/task40_20261027/CAUSAL_EVIDENCE_MATRIX.md"),
    ("S20", "90dddff0a0a93fd66952ee8e36c60da0e4a37e9c", "handoff/task43_20261027/ROOT_CAUSE_VERDICT.md"),
    ("S21", "90dddff0a0a93fd66952ee8e36c60da0e4a37e9c", "handoff/task43_20261027/U1_U4_TASK_GROUP_TIMELINE.csv"),
    ("S22", "90dddff0a0a93fd66952ee8e36c60da0e4a37e9c", "handoff/task43_20261027/U4_UPSTREAM_RCA.md"),
    ("S23", "08019a648da22f7e6523633754e5309bca2410ee", "docs/36_TASK15_HIERARCHICAL_GATING_PILOT_REPORT.md"),
    ("S24", "31b46ef1a5d79f97167e5b327634adb7b2b0c979", "docs/40_TASK16_EVIDENCE_AND_STORAGE_AUDIT.md"),
    ("S25", "964877503a84d8dcbe9a5136625a0d3f303abf00", "docs/24_FORMAL_MULTI_SEED_POC_REPORT.md"),
    ("S26", "be1dd3ff1918cd958272d29a34abb96d0f0105e2", "docs/29_SUPERVISOR_TASK13_REVIEW_AND_TURN_CREDIT_PILOT_DECISIONS.md"),
    ("S27", "6941a1a4a1def9086b0f82c2a52829a7da2f993d", "src/terminal_rlsd/advantages.py"),
    ("S28", "28a168928d43ac1016c4a8906942a50810c0ed04", "handoff/task35_20261026/evidence/raw/TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json"),
    ("S32", "90dddff0a0a93fd66952ee8e36c60da0e4a37e9c", "handoff/task43_20261027/evidence/source/ppo_utils.py"),
    ("S33", "e0ad2a1", "handoff/task40_20261027/PRIOR_WORK_BOUNDARY.md"),
    ("S34", "6b82e6903902f600a903e7dd1c6215858cfb987a", "handoff/task39_20261027/EVAL_PRECLAIM_GATES.md"),
]:
    git_file(source_id, ref, path)

posthoc = WORKSPACE / ".task129-structured-verifier-20261022"
for source_id, name in [("S29", "TASK121_SFT_COMPARISON_REPORT.md"),
                        ("S30", "TASK121_POSTHOC_DEV40_VERDICT.json"),
                        ("S31", "TASK121_PAIRED_TASK_ANALYSIS.csv")]:
    git_file(source_id, "5911f1e9138f6201a7da23e814876c26cb9242a2",
             f"handoff/task121/{name}", repo=posthoc)

audit = WORKSPACE / "RLSD-Terminal-task39-20261026/handoff/experiment_audit_20261027"
for source_id, name in [("L01", "EXPERIMENT_METHOD_CODE_AUDIT.md"),
                        ("L02", "server_training_snapshot.json"),
                        ("L03", "cpu_negative_probes.json")]:
    source = audit / name
    save(source_id, source.read_bytes(), f"local_audit/{name}",
         kind="PRE_EXISTING_LOCAL_RECEIPT_NOT_SOURCE_COMMITTED", source_path=str(source),
         source_checkout="6b82e6903902f600a903e7dd1c6215858cfb987a",
         note="Existing audit, not rerun by alignment; its recommendations are not new authorization.")

html = WORKSPACE / "outputs/2026-10-26_rlsd_weekly_html"
for source_id, name in [("H01", "data.json"), ("H02", "build_report.py"),
                        ("H03", "逐页讲解逐字稿.md"), ("H04", "README.md")]:
    source = html / name
    save(source_id, source.read_bytes(), f"weekly_html/{name}",
         kind="LOCAL_PRESENTATION_NOT_PREVIOUSLY_GIT_TRACKED", source_path=str(source),
         note="Archived by alignment now; does not assert identity to a ChatGPT attachment.")

html_files = []
for p in sorted(html.rglob("*")):
    if p.is_file():
        html_files.append(dict(path=str(p.relative_to(html)), bytes=p.stat().st_size,
                               sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
(OUT / "HTML_ORIGINAL_FILE_MANIFEST.json").write_text(
    json.dumps(dict(source_directory=str(html), files=html_files,
                    note="Original local files, hashes only for HTML/assets; no rendering or rebuilding."),
               ensure_ascii=False, indent=2) + "\n")

for name in ["LIVE_STATUS.json", "ISSUE_39_COMMENTS.json", "ISSUE_41_COMMENTS.json",
             "ISSUE43_COMMENTS.json", "ISSUE45.json", "ISSUE46_COMMENTS.json",
             "GIT_REFERENCE_SNAPSHOT.json"]:
    source = OUT / name
    data = source.read_bytes()
    ledger.append(dict(id=name.removesuffix(".json"), kind="THIS_TURN_READ_ONLY_RECEIPT",
                       archive=str(source.relative_to(HERE)), bytes=len(data),
                       sha256=hashlib.sha256(data).hexdigest()))

(OUT / "SOURCE_LEDGER.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
index = ["# 固定证据索引", "",
         "所有SHA256均针对归档文件字节；原模型树/轨迹SHA见对应报告，不能与文字文件SHA混用。S为固定Git版本，L为此前本地审查收据，H为本地汇报来源。",
         "", "| ID | 归档 | 原版本与路径 | SHA256 |", "|---|---|---|---|"]
for entry in ledger:
    if "source_commit" in entry:
        source = f"[{entry['source_commit'][:12]}]({entry['url']}) · `{entry['source_path']}`"
    else:
        source = f"{entry['kind']} · `{entry.get('source_path', '本轮只读收据')}`"
    index.append(f"| {entry['id']} | [{pathlib.Path(entry['archive']).name}]({entry['archive']}) | {source} | `{entry['sha256']}` |")
index += ["", "[本地十五页文件完整哈希目录](evidence/HTML_ORIGINAL_FILE_MANIFEST.json)。GitHub中途刷新曾失败，后续恢复并取得Issue46两条新评论；成功快照之后的新增状态不自动推断。",
          "", "证据优先级：原始运行收据/冻结身份 → 固定版本报告与裁决 → 有hash的本地收据 → 汇报派生表 → 会话转述。L01未来建议仅为历史文本，本轮不采纳为新授权。",
          "", "Issue46范围澄清6437056453：硕士开题工作流与Issue44阿里实验项目分别对齐，共享证据但不合并目标与执行安排。"]
(HERE / "EVIDENCE_INDEX.md").write_text("\n".join(index) + "\n")
print(json.dumps(dict(registered_sources=len(ledger), total_bytes=sum(x["bytes"] for x in ledger))))
