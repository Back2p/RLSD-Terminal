#!/usr/bin/env python3
"""Offline consistency checks of existing records, not an ML experiment."""
import collections
import csv
import datetime
import hashlib
import io
import json
import pathlib
import re
import subprocess

HERE = pathlib.Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
checks = []


def check(name, condition, detail=None):
    checks.append(dict(name=name, passed=bool(condition), detail=detail))


def read_json(path):
    return json.loads((HERE / path).read_text())


def rows(path):
    return list(csv.DictReader(io.StringIO((HERE / path).read_text())))


def slot_key(row, task="task_id", seed="eval_seed", slot="eval_slot"):
    return (row[task].split("_")[-1], int(row[seed]), int(row[slot]))


ledger = read_json("evidence/SOURCE_LEDGER.json")
check("archived_source_hashes", all(hashlib.sha256((HERE / x["archive"]).read_bytes()).hexdigest()
                                    == x["sha256"] for x in ledger), len(ledger))
for name in ["ALIGNMENT_FACT_BASELINE.md", "ALIGNMENT_QUESTIONS.md"]:
    original = subprocess.check_output(["git", "show",
        f"156f608b75fa4af92f697b81dc65cff0c691306e:handoff/chatgpt_codex_alignment_20261027/{name}"], cwd=REPO)
    check(f"original_unchanged:{name}", (HERE / name).read_bytes() == original)

response = (HERE / "CODEX_ALIGNMENT_RESPONSE.md").read_text()
sections = re.findall(r"### 问题编号：(\d+)\n(.*?)(?=\n### 问题编号：|\Z)", response, re.S)
check("all_26_numbered_answers", [int(n) for n, _ in sections] == list(range(1, 27)))
fields = ["答案：", "状态：", "证据：", "置信度：", "未解决项：", "对ChatGPT现有理解的修正："]
check("answer_required_fields", all(all(f in s for f in fields) and
      re.search(r"^- 状态：(CONFIRMED|PARTIAL|OUTDATED|UNKNOWN)。$", s, re.M)
      for _, s in sections))

matrix = rows("evidence/sources/S05/TASK102_SLOT_MATRIX_40.csv")
posthoc = rows("evidence/sources/S31/TASK121_PAIRED_TASK_ANALYSIS.csv")
weekly = rows("evidence/sources/S03/WEEKLY_PAIRED_SLOTS.csv")
mk = {slot_key(r): r for r in matrix}
pk = {slot_key(r, seed="seed", slot="slot"): r for r in posthoc}
wk = {slot_key(r): r for r in weekly}
check("same_40_unique_keys_across_existing_tables", len(mk) == len(pk) == len(wk) == 40
      and mk.keys() == pk.keys() == wk.keys())
check("evaluation_seeds_and_slots", {k[1] for k in mk} == {311, 313} and {k[2] for k in mk} == {0, 1})
check("10_tasks_4_slots", sorted(collections.Counter(k[0] for k in mk).values()) == [4] * 10)
totals = {c: sum(int(r[c]) for r in matrix) for c in ["M0_reward", "M2_reward", "M3_reward",
          "Qwen3-8B_reward", "DeepSeek-Flash_reward", "DeepSeek-V4-Pro_reward"]}
check("task102_totals", list(totals.values()) == [20, 9, 24, 16, 31, 36], totals)
check("posthoc_28", sum(int(r["candidate_reward"]) for r in posthoc) == 28)
for column, expected in [("task88_bv3_success", 15), ("task89_success", 17),
                         ("task96_h_success", 8), ("task90_parser_success", 24)]:
    check(f"weekly_total:{column}", sum(int(r[column]) for r in weekly) == expected)

step_report = (HERE / "evidence/sources/S08/TASK117_V12_STEP3_DEV40_R4_RESULT.md").read_text()
task_successes = dict((tid, int(n)) for tid, n in re.findall(
    r"\| `task_000000_([0-9a-f]+)` \| [^\n|]+ \| (\d)/4 \|", step_report))
check("step3_unique_slot_derivation_allowed", len(task_successes) == 10
      and set(task_successes.values()) <= {0, 4} and sum(task_successes.values()) == 28)
step = {k: task_successes[k[0]] // 4 for k in mk}
html = read_json("evidence/weekly_html/data.json")
hslots = {slot_key(r, task="task", seed="seed", slot="slot"): r for r in html["slots"]}
check("html_40_keys", len(hslots) == 40 and hslots.keys() == mk.keys())
check("html_scores_match_frozen_sources", all(hslots[k]["scores"] == [int(mk[k]["M0_reward"]),
    int(mk[k]["M3_reward"]), int(pk[k]["candidate_reward"]), step[k],
    int(mk[k]["DeepSeek-Flash_reward"]), int(mk[k]["DeepSeek-V4-Pro_reward"])] for k in mk))
pairs = {}
for name, values, expected in [("sft", {k: int(pk[k]["candidate_reward"]) for k in mk}, [20, 8, 8, 4]),
    ("flash", {k: int(mk[k]["DeepSeek-Flash_reward"]) for k in mk}, [22, 9, 6, 3]),
    ("pro", {k: int(mk[k]["DeepSeek-V4-Pro_reward"]) for k in mk}, [28, 8, 0, 4])]:
    counts = [sum(values[k] == a and step[k] == b for k in mk) for a, b in [(1,1),(1,0),(0,1),(0,0)]]
    pairs[name] = dict(zip(["both_success", "other_only", "step3_only", "both_fail"], counts))
    check(f"paired_counts:{name}", counts == expected, pairs[name])
task89pair = [sum(int(r["m3_success"]) == a and int(r["task89_success"]) == b for r in weekly)
              for a, b in [(1,1),(1,0),(0,1),(0,0)]]
check("task89_prose_typo_corrected_from_csv", task89pair == [12, 12, 5, 11], task89pair)

timeline = rows("evidence/sources/S21/U1_U4_TASK_GROUP_TIMELINE.csv")
patterns = [r["reward_pattern"] for r in timeline]
check("v12_group_denominators", len(timeline) == 16 and len({r["task_id"] for r in timeline}) == 10)
check("v12_homogeneous_groups", patterns.count("1111") == patterns.count("0000") == 5
      and sum(len(set(p)) == 2 for p in patterns) == 6)
check("v12_per_batch_rewards", [sum(r["reward_pattern"].count("1") for r in timeline if int(r["update"]) == i)
                                for i in [1,2,3,4]] == [11,11,9,0])
check("v12_nonzero_episode_advantages", sum(int(r["nonzero_episode_advantages"]) for r in timeline) == 24)
credits = rows("evidence/sources/S10/C3_UPDATE_GROUP_METRICS.csv")
check("v12_turn_token_coverage", [sum(int(r[c]) for r in credits) for c in
      ["turn_records", "nonzero_turn_advantages", "nonzero_advantage_action_tokens", "total_action_tokens"]]
      == [373, 118, 199929, 580479])
check("v12_first3_turn_token_coverage", [sum(int(r[c]) for r in credits[:3]) for c in
      ["turn_records", "nonzero_turn_advantages", "nonzero_advantage_action_tokens", "total_action_tokens"]]
      == [272, 118, 199929, 430085])
check("u4_credit_histogram", json.loads(credits[3]["critic_score_histogram_by_turn"])
      == {"-1":81, "0":19, "0.5":1})

training = read_json("evidence/local_audit/server_training_snapshot.json")
arm_checks = {}
for arm, values in training["arms"].items():
    arm_checks[arm] = dict(episode_count=sum(x["episode_count"] for x in values["updates"]),
        reward_by_update=[x["reward_positive"] for x in values["updates"]],
        completed_by_rank=[x["completed"] for x in values["rank_summaries"].values()])
    check(f"existing_training_receipt:{arm}", values["exit_code"] == "0"
        and len(values["updates"]) == 3 and arm_checks[arm]["episode_count"] == 48
        and arm_checks[arm]["completed_by_rank"] == [3]*4
        and values["hf_index_key_count"] == 399 and len(values["hf_shards"]) == 7, arm_checks[arm])
live = read_json("evidence/LIVE_STATUS.json")
check("live_claim_metadata_only", len(live["claims"]) == 2
      and all(c["metadata"]["status"] == "CLAIM_CONSUMED" and c["metadata"]["retry_allowed"] is False
              for c in live["claims"]))
check("live_no_matching_task39_process", live["task39_user_processes"] == []
      and live["task39_tmux_sessions"] == [] and live["compute_apps"]["rc"] == 0
      and live["compute_apps"]["stdout"] == "")

new_docs = ["README.md", "CODEX_ALIGNMENT_RESPONSE.md", "SHARED_FACT_BASELINE_REVISED.md",
            "TASK_REGISTER.md", "EXPERIMENT_REGISTER.md", "EVIDENCE_INDEX.md"]
missing = []
for name in new_docs:
    for target in re.findall(r"\]\(([^)]+)\)", (HERE / name).read_text()):
        if target == "evidence/FACT_CHECKS.json":
            continue  # This receipt is written at the end of this invocation.
        if "://" not in target and not target.startswith("#") and not (HERE / target.split("#")[0]).exists():
            missing.append([name,target])
check("new_document_local_links_exist", missing == [], missing)
check("obsidian_math_delimiters", all("\\(" not in (HERE / p).read_text()
      and "\\[" not in (HERE / p).read_text() for p in new_docs))

result = dict(observed_at=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
    scope="Offline checks of archived text/CSV/JSON only; no new experiment or runtime probe",
    passed=sum(c["passed"] for c in checks), total=len(checks), checks=checks)
(HERE / "evidence/FACT_CHECKS.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(dict(passed=result["passed"], total=result["total"],
                     failed=[c for c in checks if not c["passed"]]), ensure_ascii=False))
raise SystemExit(0 if result["passed"] == result["total"] else 1)
