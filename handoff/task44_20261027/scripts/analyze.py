#!/usr/bin/env python3
"""CPU-only historical synthesis. Standard library; no network or model imports."""
from __future__ import annotations

import collections
import csv
import hashlib
import html
from html.parser import HTMLParser
import itertools
import json
import pathlib
import re
import xml.etree.ElementTree as ET
import zipfile

HERE = pathlib.Path(__file__).resolve().parents[1]
NR = "NOT_RECORDED"
DEV = "TASK86_DEV40"
N20 = "N20_ENDPOINT_C533"
ledger = json.loads((HERE / "evidence/SOURCE_LEDGER.json").read_text())
sources = {r["id"]: HERE / r["archive"] for r in ledger}


def table(sid):
    with sources[sid].open(newline="") as f:
        return list(csv.DictReader(f))


def obj(sid):
    return json.loads(sources[sid].read_text())


def write_table(name, rows, fields=None):
    if not rows:
        raise ValueError(f"empty output: {name}")
    fields = fields or list(dict.fromkeys(k for r in rows for k in r))
    with (HERE / name).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, restval=NR, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def key(row, seed="eval_seed", slot="eval_slot"):
    return row["task_id"], int(row[seed]), int(row[slot])


def keyed(rows, seed="eval_seed", slot="eval_slot"):
    result = {}
    for row in rows:
        k = key(row, seed, slot)
        if k in result:
            raise ValueError(f"duplicate slot identity: {k}")
        result[k] = row
    return result


def binary(value):
    if str(value) not in {"0", "1", "0.0", "1.0"}:
        raise ValueError(f"nonbinary outcome: {value}")
    return int(float(value))


def paired(left, right):
    if set(left) != set(right):
        raise ValueError("key mismatch: do not force a comparison")
    return {name: sum(binary(left[k]) == a and binary(right[k]) == b for k in left)
            for name, a, b in [("both_success",1,1),("left_only",1,0),
                               ("right_only",0,1),("both_fail",0,0)]}


def make_matrix():
    six, weekly, sft = keyed(table("S05")), keyed(table("S03")), keyed(table("S31"), "seed", "slot")
    if not (six.keys() == weekly.keys() == sft.keys()) or len(six) != 40:
        raise ValueError("historical DEV40 keysets differ")
    failures = {(r["model"],key(r)):r for r in table("X01")}
    contracts={r["task_id"]:r for r in table("S07")}
    families={r["task_short_id"]:r["task_family"] for r in table("X03") if r["task_short_id"]!="TOTAL"}
    six_columns = {"M0":"M0_reward", "M2":"M2_reward", "M3":"M3_reward",
                   "Qwen3-8B":"Qwen3-8B_reward", "DeepSeek-Flash":"DeepSeek-Flash_reward",
                   "DeepSeek-V4-Pro":"DeepSeek-V4-Pro_reward"}
    weekly_columns = {"M0":"m0", "M2":"m2", "M3":"m3", "Task88":"task88_bv3",
                      "Task89":"task89", "Task90":"task90_parser", "Task96":"task96_h"}
    models = list(six_columns) + ["Task88","Task89","Task90","Task96","Expanded-SFT","Step3-R4"]
    step_counts = dict((tid,int(n)) for tid,n in re.findall(
        r"\| `(task_000000_[0-9a-f]+)` \| [^\n|]+ \| (\d)/4 \|", sources["S08"].read_text()))
    if len(step_counts) != 10 or not set(step_counts.values()) <= {0,4}:
        raise ValueError("Step3 partial task outcomes cannot be expanded to individual slots")
    output = []
    # Use the frozen candidate table's ordering; joins use keys, not input row positions.
    for model in models:
        for k in sft:
            row = dict(cohort=DEV, model=model, training_seed=17 if model not in
                       {"Qwen3-8B","DeepSeek-Flash","DeepSeek-V4-Pro"} else "NOT_APPLICABLE",
                task_id=k[0], task_family=families[k[0].split("_")[-1]],task_prompt_type=six[k]["task_prompt_type"],
                category_schema="TASK102_SUPPLIED_FAMILY_AND_PROMPT_TYPE",eval_seed=k[1], eval_slot=k[2],
                reference_sif_sha256=contracts[k[0]]["frozen_sif_sha256"],
                reference_student_prompt_sha256=contracts[k[0]]["student_prompt_sha256"],
                identity_evidence="CANONICAL_CSV_KEYS;TASK_CONTRACT_NOT_EACH_RUN_BYTE_ATTESTATION",
                reward=NR, turn_count=NR, generation_requests=NR, parser_events=NR,
                runtime_events=NR, timeout_events=NR, termination_cause=NR,
                source_ids="", source_record="", label_evidence="ROW_LABEL",
                protocol_equivalence="KEYS_MATCH;FULL_PROTOCOL_PARTIAL", missing_fields="")
            if model in six_columns:
                row.update(reward=binary(six[k][six_columns[model]]), source_ids="S05",
                           source_record=f"task/seed/slot={k}")
            if model in weekly_columns:
                prefix = weekly_columns[model]
                value = binary(weekly[k][prefix+"_success"])
                if model in six_columns and row["reward"] != value:
                    raise ValueError("two existing DEV sources disagree")
                row.update(reward=value, parser_events=int(weekly[k][prefix+"_parser_events"]),
                           source_ids=row["source_ids"]+";S03", source_record=f"task/seed/slot={k}")
            if model == "Expanded-SFT":
                row.update(reward=binary(sft[k]["candidate_reward"]),source_ids="S31;S30",
                           source_record=f"task/seed/slot={k}",label_evidence="POSTHOC_ACCEPTED_ROW",
                           identity_evidence="POSTHOC_KEY_AND_ORDER_VALIDATION_S30")
            if model == "Task88":
                row["identity_evidence"]="COMPLETION_ORDER_MAPPED_TO_MANIFEST_SEEDS;S03;C01"
            if model == "Step3-R4":
                row.update(reward=step_counts[k[0]]//4,source_ids="S08", source_record=k[0],
                    label_evidence="DERIVED_FROM_TASK_0_OF_4_OR_4_OF_4",termination_cause="environment_done")
            if (model,k) in failures:
                f = failures[model,k]
                if row["reward"] != 0:
                    raise ValueError("failure taxonomy refers to a successful row")
                row.update(turn_count=int(f["turn_count"]),parser_events=int(f["parser_events"]),
                    runtime_events=int(f["runtime_events"]),timeout_events=int(f["timeout_events"]),
                    termination_cause=f["termination_cause"],source_ids=row["source_ids"]+";X01",
                    source_record=row["source_record"]+f";trajectory_line={f['trajectory_line']}")
            row["source_ids"] = row["source_ids"].strip(";")
            row["source_ids"] += ";S07;X03"
            row["missing_fields"] = ";".join(c for c in ["turn_count","generation_requests","parser_events",
                "runtime_events","timeout_events"] if row[c] == NR)
            output.append(row)
    n20_records=obj("N02")["records"]
    identities={}
    for r in n20_records:
        identity=tuple(r[f] for f in ["sif_sha256","source_tree_sha256","student_prompt_sha256"])
        if key(r) in identities and identities[key(r)]!=identity:
            raise ValueError("N20 same slot key has conflicting task/environment identity")
        identities[key(r)]=identity
    for i,r in enumerate(n20_records,1):
        output.append(dict(cohort=N20,model="N20-"+r["condition"],training_seed="NOT_APPLICABLE" if r["condition"]=="BASE" else 17,
            task_id=r["task_id"],task_family=r["primary_family"],task_prompt_type=NR,category_schema="N20_PRIMARY_FAMILY",
            reference_sif_sha256=r["sif_sha256"],reference_student_prompt_sha256=r["student_prompt_sha256"],
            identity_evidence="RECORDED_KEYS_AND_TASK_HASHES_N02;NOT_FRESH_RUNTIME_CHECK",
            eval_seed=int(r["eval_seed"]),
            eval_slot=int(r["eval_slot"]),reward=binary(r["reward"]),turn_count=r["turn_count"],
            generation_requests=r["target_model_generation_requests"],parser_events=r["parser_failure_count"],
            runtime_events=r["runtime_failure_count"],timeout_events=r["timeout_count"],
            termination_cause=r["termination_cause"],source_ids="N02;N01",source_record=f"records[{i-1}]",
            label_evidence="SEALED_ROW_LEDGER",protocol_equivalence="KEYS_AND_TASK_HASHES_MATCH;TRAIN_EVAL_RUNTIME_PARTIAL",
            missing_fields=""))
    return output


def matrix_summaries(matrix):
    blocks=collections.defaultdict(list)
    for r in matrix:
        blocks[r["cohort"],r["model"]].append(r)
    pairs=[]
    for cohort in dict.fromkeys(r["cohort"] for r in matrix):
        models=list(dict.fromkeys(r["model"] for r in matrix if r["cohort"] == cohort))
        for left,right in itertools.combinations(models,2):
            a={key(r):r["reward"] for r in blocks[cohort,left]}
            b={key(r):r["reward"] for r in blocks[cohort,right]}
            pairs.append(dict(cohort=cohort,left_model=left,right_model=right,
                **paired(a,b),slots=len(a),task_clusters=len({k[0] for k in a}),
                interpretation="DESCRIPTIVE_PAIRING;NOT_CAUSAL_OR_GENERALIZATION"))
    summaries=[]
    for (cohort,model),rows in blocks.items():
        for task in dict.fromkeys(r["task_id"] for r in rows):
            values=[r for r in rows if r["task_id"] == task]
            summaries.append(dict(cohort=cohort,model=model,task_id=task,task_family=values[0]["task_family"],
                successes=sum(r["reward"] for r in values),slots=len(values),
                parser_events_sum_known=sum(r["parser_events"] for r in values if r["parser_events"] != NR),
                parser_events_known_rows=sum(r["parser_events"] != NR for r in values),
                source_ids=";".join(sorted({x for r in values for x in r["source_ids"].split(";")}))))
    # Independently compare the 15 published pairs, preserving their direction.
    for r in table("X02"):
        a={key(x):x["reward"] for x in blocks[DEV,r["left_model"]]}
        b={key(x):x["reward"] for x in blocks[DEV,r["right_model"]]}
        if any(v != int(r[k]) for k,v in paired(a,b).items()):
            raise ValueError("published Task102 pair does not reproduce")
    return blocks,pairs,summaries


def signal_summaries():
    groups=table("S21")
    credits={int(r["update_or_attempt"]):r for r in table("S10")}
    rows=[]
    for update in range(1,5):
        g=[r for r in groups if int(r["update"]) == update]
        c=credits[update]
        if len(g) != 4 or any(len(r["reward_pattern"]) != 4 or set(r["reward_pattern"])-{"0","1"} for r in g):
            raise ValueError("invalid v12 task-group geometry")
        successes=sum(r["reward_pattern"].count("1") for r in g)
        mixed=sum(len(set(r["reward_pattern"])) == 2 for r in g)
        row=dict(update=update,episodes=16,successes=successes,groups=4,mixed_groups=mixed,
            all_success_groups=sum(r["reward_pattern"] == "1111" for r in g),
            all_failure_groups=sum(r["reward_pattern"] == "0000" for r in g),
            nonzero_episode_advantages=mixed*4,
            positive_episode_advantages=sum(r["reward_pattern"].count("1") for r in g if len(set(r["reward_pattern"]))==2),
            negative_episode_advantages=sum(r["reward_pattern"].count("0") for r in g if len(set(r["reward_pattern"]))==2),
            turns=int(c["turn_records"]),nonzero_turn_advantages=int(c["nonzero_turn_advantages"]),
            action_tokens=int(c["total_action_tokens"]),active_action_tokens=int(c["nonzero_advantage_action_tokens"]),
            optimizer_updates=int(c["optimizer_update_committed"]=="True"),
            rlsd_effective_change_worker_metric=c["rlsd_effective_advantage_changed_ratio_log"],
            turn_active_token_fraction=float(c["nonzero_advantage_action_token_fraction"]),source_ids="S21;S10;X06")
        rows.append(row)
    formal=[]
    tasks=[]
    run_rows=[]
    for run in obj("F01")["runs"]:
        for u in run["training_updates"]:
            n=u["homogeneous_group_fraction"]*4
            if abs(n-round(n))>1e-8:
                raise ValueError("Formal v1 zero-A proxy is not on four-group grid")
            formal.append(dict(method=run["method"],training_seed=run["seed"],update=u["step"],groups=4,
                zero_advantage_group_proxy_count=round(n),zero_advantage_group_proxy_fraction=u["homogeneous_group_fraction"],
                full_batch_zero_advantage_proxy=int(n==4),reward_mean=u["reward"],pass_at_4=u["pass_at_4"],
                raw_grad_norm=u["raw_grad_norm"],policy_update_steps=u["policy_update_steps"],
                metric_definition="FOUR_CONTIGUOUS_ROWS_EACH;ALL_MASKED_ADV_L1_LE_1E-7;NOT_RAW_REWARD_CENSUS",source_ids="F01;F03"))
        success=sum(t["successes"] for t in run["heldout_tasks"].values())
        run_rows.append(dict(method=run["method"],training_seed=run["seed"],updates=len(run["training_updates"]),
            zero_advantage_group_proxy=sum(round(u["homogeneous_group_fraction"]*4) for u in run["training_updates"]),
            group_instances=4*len(run["training_updates"]),eval_successes=success,eval_slots=64,
            wall_clock_s=run["wall_clock_s"],peak_gpu_memory_mib=run["peak_gpu_memory_mib"],source_ids="F01"))
        for tid,t in run["heldout_tasks"].items():
            tasks.append(dict(method=run["method"],training_seed=run["seed"],task_id=tid,
                successes=t["successes"],trials=t["trials"],ordered_eval_seed_ids=NR,
                source_ids="F01",source_pointer=f"runs[method={run['method']},seed={run['seed']}].heldout_tasks.{tid}"))
    history=[]
    n20=obj("N02")["records"]
    for g in [r for r in groups if r["update"] == "4"]:
        for method in sorted({r["condition"] for r in n20}):
            r=[x for x in n20 if x["condition"] == method and x["task_id"] == g["task_id"]]
            if not r:
                raise ValueError("missing historical reference task")
            history.append(dict(task_id=g["task_id"],historical_condition=method,historical_successes=sum(x["reward"] for x in r),
                historical_slots=len(r),v12_u3_successes=g["previous_successes"],v12_u4_successes=0,
                first_in_v12_run=g["first_in_run"],schedule_sif_matches_n20_recorded_sif=all(x["sif_sha256"]==g["sif_sha256"] for x in r),
                actual_v12_runtime_sif_identity="NOT_SAVED",causal_comparability="NOT_A_MATCHED_COUNTERFACTUAL",
                confounds="INITIALIZATION;CHECKPOINT;SEED;RUNTIME;OBSERVATION_CAP;SAMPLING",source_ids="N02;S21;S22"))
    return rows,formal,run_rows,tasks,history


class Slides(HTMLParser):
    def __init__(self):
        super().__init__();self.slides=[];self.current=None;self.heading=None;self.skip=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="section" and "slide" in a.get("class","").split():
            self.current=dict(page=len(self.slides)+1,title="",visible_text=[],notes=a.get("data-notes",""))
            self.slides.append(self.current)
        if self.current is not None:
            if tag in {"script","style"}:self.skip+=1
            if tag in {"h1","h2"} and not self.current["title"]:self.heading=tag
    def handle_endtag(self,tag):
        if tag in {"script","style"} and self.skip:self.skip-=1
        if tag==self.heading:self.heading=None
        if tag=="section":self.current=None
    def handle_data(self,data):
        if self.current is not None and not self.skip:
            s=data.strip()
            if s:self.current["visible_text"].append(s)
            if self.heading:self.current["title"]+=s


def presentation_text():
    slides=Slides();slides.feed(sources["H05"].read_text())
    for s in slides.slides:
        s["visible_text"]=" ".join(s["visible_text"])
        s["notes"]=html.unescape(re.sub(r"<br\s*/?>","\n",s["notes"]))
    ppt=[]
    with zipfile.ZipFile(sources["P01"]) as z:
        names=sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+.xml",n)),
                     key=lambda n:int(re.search(r"slide(\d+)",n).group(1)))
        for i,name in enumerate(names,1):
            root=ET.fromstring(z.read(name))
            ppt.append(dict(page=i,texts=[n.text for n in root.iter() if n.tag.endswith("}t") and n.text]))
    return dict(html_source="H05;H03",html_slides=slides.slides,ppt_source="P01;P03;P04;P05",ppt_slides=ppt)


def make_catalog(blocks,formal_runs):
    U="UNKNOWN";NA="NOT_APPLICABLE";NE="NOT_EVALUATED"
    common=dict(initialization_tree_sha256=U,source_model_revision=U,train_data=U,train_task_split=U,
        additional_sft_updates=U,additional_grpo_updates=U,additional_hindsight_updates=U,
        terminal_rlsd_enabled=U,train_rollouts=U,optimizer_steps=U,training_seed=U,eval_manifest_sha256=U,
        evaluation_task_clusters=U,evaluation_slots=NE,evaluation_successes=NE,evaluation_percent=NE,
        repeatedly_observed=U,blindness=U,generation_requests=NR,parser_events=NR,runtime_events=NR,timeout_events=NR,
        wall_clock_s=NR,peak_gpu_memory_mib=NR,paired_reference=NA,interpretation="DESCRIPTIVE_ONLY")
    catalog=[]
    dev_meta={
      "M0":dict(initialization="Task83 merged-SFT candidate; not raw pretrained",additional_sft_updates=0,additional_grpo_updates=0,additional_hindsight_updates=0,train_rollouts=0,optimizer_steps=0,generation_requests=211,parser_events=19,source_ids="S01;S02"),
      "M2":dict(initialization="M0",additional_sft_updates=17,additional_grpo_updates=0,additional_hindsight_updates=0,train_data="24 success trajectories;135 Action samples",optimizer_steps=17,generation_requests=170,parser_events=5,source_ids="S01;S02"),
      "M3":dict(initialization="M2",additional_grpo_updates=5,additional_hindsight_updates=0,train_rollouts=80,optimizer_steps=5,generation_requests=154,parser_events=10,source_ids="S01;S02"),
      "Task88":dict(initialization="M0",additional_grpo_updates=20,additional_hindsight_updates=0,train_rollouts=320,optimizer_steps=20,generation_requests=258,parser_events=29,source_ids="C01;S01"),
      "Task89":dict(initialization="M3;LR=3e-7",additional_grpo_updates=5,additional_hindsight_updates=0,train_rollouts=80,optimizer_steps=5,generation_requests=232,parser_events=20,source_ids="C02;S01"),
      "Task90":dict(initialization="M3;parser recovery wrapper;no new model",additional_sft_updates=0,additional_grpo_updates=0,additional_hindsight_updates=0,optimizer_steps=0,train_rollouts=0,generation_requests=155,parser_events=11,source_ids="C04;S01"),
      "Task96":dict(initialization="M2",additional_grpo_updates=5,additional_hindsight_updates=5,train_rollouts=80,optimizer_steps=5,generation_requests=160,parser_events=6,source_ids="C03;S01"),
      "Qwen3-8B":dict(initialization="Standard local checkpoint;not certified raw-base identity",training_seed=NA,source_ids="S04;S05",generation_requests=NR,parser_events=NR),
      "DeepSeek-Flash":dict(initialization="External API alias;revision unknown",training_seed=NA,source_ids="S04;S05",generation_requests=262),
      "DeepSeek-V4-Pro":dict(initialization="External API alias;revision unknown",training_seed=NA,source_ids="S04;S05",generation_requests=168),
      "Expanded-SFT":dict(initialization="M0+Task115 LoRA;posthoc merge",initialization_tree_sha256=U,
          evaluated_model_identity="TREE:56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e",
          additional_sft_updates=34,additional_grpo_updates=0,additional_hindsight_updates=0,optimizer_steps=34,
          train_data="265 Action samples;26654 Action tokens",train_task_split="TRAIN10",generation_requests=172,parser_events=7,
          source_ids="S29;S30;S31",execution_contract="Task115/Task120 failed;Task121 posthoc data accepted"),
      "Step3-R4":dict(initialization="Rebuilt R0;historical startup byte identity unproven",additional_grpo_updates=3,
          additional_hindsight_updates=3,terminal_rlsd_enabled=True,train_rollouts=48,optimizer_steps=3,
          train_task_split="TRAIN10;8 unique tasks in U1-U3",generation_requests=153,parser_events=18,
          evaluated_model_identity="WEIGHT_FILE:2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8",
          source_ids="S08;S09;S21",eval_manifest_sha256="2f51bf2ff5cc17ba27eac5a9834395e9e3c700fa8a04ff835ce9201acb073f5c")}
    for model,meta in dev_meta.items():
        rows=blocks[DEV,model]
        r=dict(common,experiment_id=model,cohort=DEV,model_or_arm=model,status="COMPLETE",metric_scope="EVALUATION",
            training_seed=17,eval_manifest_sha256="abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4",
            evaluation_task_clusters=10,evaluation_slots=len(rows),evaluation_successes=sum(x["reward"] for x in rows),
            evaluation_percent=100*sum(x["reward"] for x in rows)/len(rows),repeatedly_observed=True,blindness="NO",
            comparability="MATCHED_DEV_KEYS;INITIALIZATION_BUDGET_RUNTIME_PARTIAL")
        r.update(meta)
        if model not in {"Qwen3-8B","DeepSeek-Flash","DeepSeek-V4-Pro"}:
            r["terminal_rlsd_enabled"] = model == "Step3-R4"
        if model in {"M3","Task88","Task89","Task90","Task96","Step3-R4"}:
            r["additional_sft_updates"] = 0
        if model in {"M0","M2","M3","Task88","Task89","Task90","Task96","Expanded-SFT","Step3-R4"}:
            r.update(runtime_events=0,timeout_events=0)
        catalog.append(r)
    for r in formal_runs:
        catalog.append(dict(common,experiment_id=f"Formal-v1-{r['method']}-seed{r['training_seed']}",cohort="FORMAL_POC_V1",
            model_or_arm=r["method"],status="COMPLETE",metric_scope="EVALUATION",initialization="Frozen Qwen3-8B v1",
            additional_grpo_updates=20,additional_hindsight_updates=0,terminal_rlsd_enabled=r["method"]=="rlsd",
            optimizer_steps=20,train_rollouts=320,training_seed=r["training_seed"],train_task_split="6 mixed training tasks;8 heldout tasks",
            evaluation_task_clusters=8,evaluation_slots=64,evaluation_successes=r["eval_successes"],
            evaluation_percent=100*r["eval_successes"]/64,blindness="PREREGISTERED_HELDOUT;MONITORING_DEVIATION_RECORDED",
            wall_clock_s=r["wall_clock_s"],peak_gpu_memory_mib=r["peak_gpu_memory_mib"],
            source_ids="F01;F02;S25",comparability="MATCHED_WITHIN_FORMAL_V1;NOT_DEV40"))
    for method,successes in [("GRPO",18),("Hindsight",21),("Hierarchical",23)]:
        catalog.append(dict(common,experiment_id="Task16-"+method,cohort="TASK16_PILOT",model_or_arm=method,status="COMPLETE",
            metric_scope="EVALUATION",initialization="Frozen Task16 checkpoint;not current R0",training_seed="17;41",
            additional_grpo_updates="5 PER RUN",additional_hindsight_updates="0" if method=="GRPO" else "5 PER RUN",
            optimizer_steps="5 PER RUN;2 RUNS",terminal_rlsd_enabled=method=="Hierarchical",
            evaluation_task_clusters=6,evaluation_slots=48,evaluation_successes=successes,evaluation_percent=100*successes/48,
            blindness="IDENTITY_RESERVED_PRE_PILOT",source_ids="S23;S24",comparability="WITHIN_PILOT_SMALL_EFFECT;NOT_DEV40"))
        for seed,success in zip([17,41],{"GRPO":[9,9],"Hindsight":[9,12],"Hierarchical":[10,13]}[method]):
            catalog.append(dict(common,experiment_id=f"Task16-{method}-seed{seed}",cohort="TASK16_PILOT",
                model_or_arm=method,status="COMPLETE",metric_scope="EVALUATION",initialization="Frozen Task16 checkpoint",
                training_seed=seed,additional_grpo_updates=5,optimizer_steps=5,terminal_rlsd_enabled=method=="Hierarchical",
                evaluation_task_clusters=6,evaluation_slots=24,evaluation_successes=success,evaluation_percent=100*success/24,
                source_ids="S23",blindness="IDENTITY_RESERVED_PRE_PILOT",record_level="RUN",
                comparability="WITHIN_PILOT;SAME_RESULTS_AS_POOLED_ROWS;DO_NOT_DOUBLE_COUNT"))
    for method in ["GRPO","NLL-turn","Hindsight-turn"]:
        catalog.append(dict(common,experiment_id="Task14-"+method,cohort="TASK14_TURN_PILOT",model_or_arm=method,status="COMPLETE",
            metric_scope="EVALUATION",initialization="Earlier frozen Qwen3-8B pilot",training_seed="13;29",
            additional_grpo_updates="5 PER RUN",optimizer_steps="5 PER RUN;2 RUNS",source_ids="F04",
            evaluation_task_clusters=4,evaluation_slots=32,
            evaluation_successes={"GRPO":9,"NLL-turn":10,"Hindsight-turn":12}[method],
            evaluation_percent={"GRPO":28.125,"NLL-turn":31.25,"Hindsight-turn":37.5}[method],
            blindness="NO;EVAL_TASKS_SCREENED_DURING_SELECTION",
            comparability="REPORT_ONLY_SMALL_PILOT;NOT_DEV40"))
    nindex={"N20-"+r["condition"]:r for r in obj("N03")["conditions"]}
    for model,r0 in nindex.items():
        rows=blocks[N20,model]
        catalog.append(dict(common,experiment_id=model,cohort=N20,model_or_arm=model,status="COMPLETE",metric_scope="EVALUATION",
            initialization="N20 pristine Qwen3-8B;not M0",training_seed=NA if model=="N20-BASE" else 17,additional_grpo_updates=0 if model=="N20-BASE" else 5,
            optimizer_steps=0 if model=="N20-BASE" else 5,train_rollouts=0 if model=="N20-BASE" else 80,
            evaluation_task_clusters=20,evaluation_slots=40,evaluation_successes=sum(r["reward"] for r in rows),
            evaluation_percent=100*sum(r["reward"] for r in rows)/40,repeatedly_observed=True,blindness="NO",
            generation_requests=sum(r["generation_requests"] for r in rows),parser_events=sum(r["parser_events"] for r in rows),
            runtime_events=0,timeout_events=0,eval_manifest_sha256="c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864",
            source_ids="N01;N02;N03",comparability="SAME_KEYS_SIF_PROMPT;OBS_CAP_AND_PYTHON_VERSION_CONFOUNDED"))
    for attempt,sft_updates,merge in [(1,0,"NOT_COMPLETED"),(2,34,"COMPLETED"),(3,34,"FAILED_BEFORE_STAGING")]:
        catalog.append(dict(common,experiment_id=f"Task98-attempt{attempt}",cohort="ENGINEERING_CHAIN",model_or_arm="expanded SFT to GRPO",
            status="NOT EVALUATED",metric_scope="NO_EVALUATION",initialization="M0",additional_sft_updates=sft_updates,
            additional_grpo_updates=0,merge_status=merge,claim_status="CONSUMED",source_ids="C05;C06;S01",
            comparability="NO_ENDPOINT;NOT_A_ZERO_SCORE"))
    catalog.append(dict(common,experiment_id="Task97",cohort="ENGINEERING_CHAIN",model_or_arm="Expanded data/runtime preclaim gate",
        status="BLOCKED",metric_scope="NO_EVALUATION",initialization="M0",additional_grpo_updates=0,additional_sft_updates=0,
        optimizer_steps=0,claim_status="NOT_CREATED",source_ids="C07",train_data="48 trajectories;265 Action samples;26654 Action tokens",
        comparability="DATA_GATE_PASS;RUNTIME_NO_GO;NO_SCORE"))
    for u in range(1,5):
        catalog.append(dict(common,experiment_id=f"v12-U{u}",cohort="V12_TRAIN",model_or_arm="C hierarchical",
            status="COMPLETE" if u<4 else "BLOCKED",metric_scope="TRAIN_ONLY",initialization="Rebuilt R0;startup bytes unproven",
            optimizer_steps=int(u<4),train_rollouts=16,training_seed=17,training_reward_successes=[11,11,9,0][u-1],
            training_reward_trials=16,source_ids="S10;S21;X06",comparability="CHANGING_TASK_COMPOSITION;NOT_EVAL_CURVE"))
    catalog.append(dict(common,experiment_id="Task20-raw-base",cohort=DEV,model_or_arm="raw Qwen3 base request",status="BLOCKED",
        metric_scope="NO_EVALUATION",initialization=U,source_ids="B01;B02",comparability="NOT_QWEN16_OF40;NO_ACCEPTED_ENDPOINT"))
    for arm in ["A","C"]:
        catalog.append(dict(common,experiment_id="Task39-"+arm,cohort="TASK39_SEPARATE_WORKSTREAM",model_or_arm=arm,
            status="NOT EVALUATED",metric_scope="ACCEPTED_NONISOLATED_SUMMARY_ONLY",initialization="Task36 R0",
            initialization_tree_sha256="56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e",
            additional_grpo_updates=3,optimizer_steps=3,train_rollouts=48,training_seed=17,source_ids="B01;B02",
            comparability="OUT_OF_SCOPE;NO_RUNTIME_OR_HELDOUT_READS;NO_SCORE"))
    issue_map={"M0":1,"M2":1,"M3":1,"Task88":3,"Task89":4,"Task90":5,"Task96":12,
               "Qwen3-8B":22,"DeepSeek-Flash":22,"DeepSeek-V4-Pro":22,"Task97":14}
    source_index={r["id"]:r for r in ledger}
    for row in catalog:
        first=row["source_ids"].split(";")[0];src=source_index[first]
        row["source_commit"]=src.get("upstream_source_commit") or src["source_commit"]
        row["report_path"]=src.get("upstream_source_path") or src["source_path"]
        row["report_url"]=src.get("upstream_source_url") or src["source_url"]
        eid=row["experiment_id"]
        issue=issue_map.get(eid)
        if eid.startswith("Task98-"):issue=17
        if eid.startswith("v12-"):issue=26
        if eid.startswith("Task39-"):issue=39
        row["issue_url"]=f"https://github.com/Back2p/RLSD-Terminal/issues/{issue}" if issue else U
        if eid.startswith("Task39-"):row["status_as_of"]="ACCEPTED_BASELINE_301d49c;NOT_LIVE_REFRESH"
        row.setdefault("record_level","ARM_POOLED_TWO_SEEDS" if str(row["training_seed"]) in {"17;41","13;29"} else
                       "BATCH" if row["cohort"]=="V12_TRAIN" else "ATTEMPT" if eid.startswith("Task98-") else "RUN_OR_EVALUATED_ARTIFACT")
        if eid in {"M0","M2","Task88","Expanded-SFT","Task97"} or eid.startswith("Task98-"):
            row["initialization_tree_sha256"]="54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
            row["init_identity_scope"]="M0_RECEIPT_VERIFIED_BY_C07;NOT_A_FRESH_EACH_RUN_STARTUP_ATTESTATION"
            row["source_ids"] += ";C07"
        row["status_scope"]="POSTHOC_EVALUATION_DATA_ONLY;ORIGINAL_CONTRACT_FAILED" if eid=="Expanded-SFT" else row["metric_scope"]
        if row["status"]=="NOT EVALUATED":row["status"]="NOT_EVALUATED"
        if eid in {"DeepSeek-Flash","DeepSeek-V4-Pro"}:
            row["api_cost_upperbound_rmb_reported"] = 1.33 if eid=="DeepSeek-Flash" else 16.14
            row["api_cost_scope"] = "HISTORICAL_LEDGER_UPPER_BOUND;NOT_ACTUAL_INVOICE"
        if eid=="M0":row["evaluated_model_identity"]="TREE:54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
        if eid=="Task88":row["evaluated_model_identity"]="TREE:b71b53739fcd86e24e1543f76e69666798866274bcc90b5e0a4cdf68dc70811a"
        if eid=="Task96":row["evaluated_model_identity"]="TREE:e67c7750b33d38fcf5b6084b4818fc55de77ba002f9ffc1bae38b75130b52b61"
    return catalog


def pilot_tasks():
    matches=re.findall(r"\| `([0-9a-f]{8})` \| ([0-9.]+)% \| ([0-9.]+)% \| ([0-9.]+)% \|",sources["S23"].read_text())
    if len(matches)!=6: raise ValueError("Task16 task table changed")
    result=[]
    for tid,*percentages in matches:
        for model,pct in zip(["GRPO","Hindsight","Hierarchical"],percentages):
            count=float(pct)*8/100
            if abs(count-round(count))>1e-6: raise ValueError("pilot task count not integral")
            result.append(dict(cohort="TASK16_PILOT",model=model,task_short_id=tid,successes=round(count),trials=8,
                training_seeds="17;41",eval_seeds="211;223;227;229",aggregation="TASK_OVER_TWO_TRAINING_SEEDS",
                per_slot_labels="NOT_RECORDED_IN_AVAILABLE_REPORT",source_ids="S23"))
    return result


def main():
    for r in ledger:
        if hashlib.sha256((HERE/r["archive"]).read_bytes()).hexdigest() != r["sha256"]:
            raise ValueError(f"source hash changed: {r['id']}")
    (HERE/"derived").mkdir(exist_ok=True)
    matrix=make_matrix();blocks,pairs,task_rows=matrix_summaries(matrix)
    signals,formal,run_rows,formal_tasks,history=signal_summaries()
    write_table("MODEL_RESULT_MATRIX.csv",matrix)
    write_table("MODEL_TASK_SUMMARY.csv",task_rows)
    write_table("PAIRED_MODEL_COMPARISONS.csv",pairs)
    write_table("TRAIN_SIGNAL_COVERAGE.csv",signals)
    write_table("FORMAL_V1_UPDATE_SIGNAL_PROXY.csv",formal)
    write_table("FORMAL_V1_RUN_SUMMARY.csv",run_rows)
    write_table("FORMAL_V1_TASK_RESULTS.csv",formal_tasks)
    write_table("U4_HISTORICAL_TASK_REFERENCE.csv",history)
    write_table("TASK16_TASK_SUMMARY.csv",pilot_tasks())
    availability=[]
    for (cohort,model),values in blocks.items():
        record=dict(cohort=cohort,model=model,slots=len(values))
        for field in ["turn_count","generation_requests","parser_events","runtime_events","timeout_events"]:
            record[field+"_known_rows"]=sum(r[field]!=NR for r in values)
        availability.append(record)
    write_table("MODEL_FIELD_AVAILABILITY.csv",availability)
    catalog=make_catalog(blocks,run_rows)
    priority=["experiment_id","cohort","record_level","model_or_arm","status","metric_scope","initialization"]
    fields=priority+[k for k in dict.fromkeys(k for r in catalog for k in r) if k not in priority]
    write_table("EXPERIMENT_CATALOG.csv",catalog,fields)
    (HERE/"derived/SLIDE_TEXT_EXTRACT.json").write_text(json.dumps(presentation_text(),ensure_ascii=False,indent=2)+"\n")
    summary=dict(source_files=len(ledger),dev_models=len([x for x in blocks if x[0]==DEV]),
        model_matrix_rows=len(matrix),task_summary_rows=len(task_rows),paired_comparisons=len(pairs),catalog_rows=len(catalog),
        dev_totals={m:sum(r["reward"] for r in v) for (cohort,m),v in blocks.items() if cohort==DEV},
        n20_totals={m:sum(r["reward"] for r in v) for (cohort,m),v in blocks.items() if cohort==N20},
        formal_v1=dict(update_records=len(formal),group_proxy_instances=sum(r["groups"] for r in formal),
            zero_advantage_group_proxy=sum(r["zero_advantage_group_proxy_count"] for r in formal),
            all_zero_proxy_batches=sum(r["full_batch_zero_advantage_proxy"] for r in formal),
            raw_grad_norm_zero_batches=sum(r["raw_grad_norm"]==0 for r in formal),
            raw_reward_group_census="NOT_AVAILABLE;PROXY_DEFINITION_F03"),
        v12=dict(groups=16,distinct_tasks=len({r["task_id"] for r in table("S21")}),
            successes=sum(r["successes"] for r in signals),episodes=64,
            mixed_groups=sum(r["mixed_groups"] for r in signals),nonzero_episodes=sum(r["nonzero_episode_advantages"] for r in signals),
            nonzero_positive_episodes=sum(r["positive_episode_advantages"] for r in signals),
            nonzero_negative_episodes=sum(r["negative_episode_advantages"] for r in signals),
            active_action_tokens=sum(r["active_action_tokens"] for r in signals),action_tokens=sum(r["action_tokens"] for r in signals)),
        failure_census=dict(rows=len(table("X01")),classes=dict(collections.Counter(r["observed_class"] for r in table("X01")))),
        forbidden_operations_executed=[])
    (HERE/"derived/ANALYSIS_SUMMARY.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(summary,ensure_ascii=False))


if __name__ == "__main__":
    main()
