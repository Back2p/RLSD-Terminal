"""CPU data-contract regressions; no model, training, or environment calls."""
import hashlib
import copy
import pathlib
import random
import tempfile
import unittest
from unittest.mock import patch
import analyze as a


class HistoricalDataContracts(unittest.TestCase):
    def test_duplicate_identity_rejected(self):
        row={"task_id":"synthetic","eval_seed":"1","eval_slot":"0"}
        with self.assertRaises(ValueError): a.keyed([row,row])

    def test_mismatched_cohorts_not_force_joined(self):
        with self.assertRaises(ValueError): a.paired({("x",1,0):1},{("y",1,0):1})

    def test_nonbinary_outcomes_rejected(self):
        for value in ["UNKNOWN", "", "0.5", 2, -1]:
            with self.assertRaises(ValueError): a.binary(value)

    def test_csv_order_does_not_define_pairing(self):
        rows=a.table("S05"); shuffled=list(rows);random.Random(17).shuffle(shuffled)
        self.assertEqual(a.keyed(rows),a.keyed(shuffled))

    def test_partial_task_score_cannot_invent_slots(self):
        original=a.sources["S08"]
        with tempfile.TemporaryDirectory() as root:
            f=pathlib.Path(root)/"synthetic_partial_task.md"
            f.write_text(original.read_text().replace("| 4/4 |","| 2/4 |",1))
            with patch.dict(a.sources,{"S08":f}):
                with self.assertRaises(ValueError): a.make_matrix()

    def test_published_fifteen_pairs(self):
        matrix=a.make_matrix();_,pairs,_=a.matrix_summaries(matrix)
        self.assertEqual(len(a.table("X02")),15)
        self.assertEqual(len(pairs),76)
        self.assertEqual(len(matrix),680)

    def test_formal_proxy_reconciles_independent_run_fields(self):
        for run in a.obj("F01")["runs"]:
            values=run["training_updates"]
            self.assertEqual([r["step"] for r in values],list(range(1,21)))
            self.assertAlmostEqual(sum(r["homogeneous_group_fraction"] for r in values)/20,
                                   run["homogeneous_group_fraction"])
        _,formal,_,_,_=a.signal_summaries()
        self.assertEqual(sum(r["groups"] for r in formal),800)
        self.assertTrue(all("NOT_RAW_REWARD_CENSUS" in r["metric_definition"] for r in formal))

    def test_formal_endpoints_match_separate_frozen_analysis(self):
        analysis=a.obj("F02")
        for run in a.obj("F01")["runs"]:
            score=sum(t["successes"] for t in run["heldout_tasks"].values())/64
            field="baseline_primary_scores" if run["method"]=="baseline" else "rlsd_primary_scores"
            self.assertEqual(score,analysis[field][str(run["seed"])] )

    def test_n20_same_key_conflicting_sif_is_rejected(self):
        original=a.obj;synthetic=copy.deepcopy(original("N02"))
        synthetic["records"][-1]["sif_sha256"]="SYNTHETIC_MISMATCH"
        with patch.object(a,"obj",side_effect=lambda sid:synthetic if sid=="N02" else original(sid)):
            with self.assertRaises(ValueError):a.make_matrix()

    def test_training_or_blocked_rows_have_no_evaluation_score(self):
        matrix=a.make_matrix();blocks,_,_=a.matrix_summaries(matrix)
        _,_,runs,_,_=a.signal_summaries()
        for row in a.make_catalog(blocks,runs):
            if row["metric_scope"] != "EVALUATION":
                self.assertEqual(row["evaluation_successes"],"NOT_EVALUATED")

    def test_failure_census_is_not_exhaustive_parser_causality(self):
        rows=a.table("X01")
        self.assertEqual(len(rows),104)
        self.assertEqual(sum(r["observed_class"]=="parser_event" for r in rows),45)
        self.assertTrue(all(r["causal_status"]=="UNKNOWN" for r in rows))

    def test_archived_sources_unchanged_and_task39_runtime_excluded(self):
        self.assertTrue({"S15","S16","S34","L01","L02","L03"}.isdisjoint(a.sources))
        for row in a.ledger:
            self.assertEqual(hashlib.sha256((a.HERE/row["archive"]).read_bytes()).hexdigest(),row["sha256"])


if __name__=="__main__": unittest.main()
