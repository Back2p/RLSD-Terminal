import copy, importlib.util, json, math, tempfile, unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('audit',P/'scripts/analyze.py'); a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
class AuditTests(unittest.TestCase):
    def test_uniform_groups(self):
        for sample in (True,False):
            for r in ([0]*4,[1]*4):self.assertEqual(a.normalized(r,sample),[0]*4)
    def test_mixed_group(self):
        for sample in (True,False):
            values=a.normalized([1,0,0,0],sample)
            self.assertGreater(values[0],0);self.assertTrue(all(v<0 for v in values[1:]));self.assertAlmostEqual(sum(values),0)
    def test_zero_preserved_and_positive_bounds(self):
        for z in range(-100,101):
            for delta in (-1e6,-100,-1,0,1,100,1e6):
                self.assertEqual(a.token(a.turn(0,z),delta),0)
                for v in (-2,2):
                    t=a.turn(v,z);self.assertGreaterEqual(t/v,0.5);self.assertLessEqual(t/v,1.5)
                    self.assertGreaterEqual(a.token(t,delta)/t,0.9-1e-12);self.assertLessEqual(a.token(t,delta)/t,1.1+1e-12)
    def test_without_epsilon_zero_std_is_undefined(self):
        with self.assertRaises(ZeroDivisionError):a.normalized([0]*4,eps=0)
    def test_sample_population_are_distinct(self):
        self.assertNotAlmostEqual(a.normalized([1,0,0,0],True)[0],a.normalized([1,0,0,0],False)[0])
    def test_bad_turn_rejected(self):
        t={'episode_advantage':0,'critic_z':1,'turn_advantage':0.1}
        with self.assertRaises(ValueError):a.validate_turn(t)
    def test_source_integrity(self):self.assertGreaterEqual(a.verify_sources(),22)
    def test_corrupt_source_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'evidence').mkdir();(root/'x').write_text('tampered')
            (root/'evidence/SOURCE_LEDGER.json').write_text(json.dumps([{'snapshot':'x','sha256':'0'*64}]))
            with self.assertRaises(ValueError):a.verify_sources(root)
    def test_production_matches_run_manifest(self):
        import hashlib
        manifest=json.loads((P/'evidence/task35/TASK117_REBUILD_C_V12_CONFIG_MANIFEST.json').read_text())['source_file_sha256']
        mapping={'task159_runner':'scripts/turn_credit_pilot_train.py','task159_advantages':'src/terminal_rlsd/advantages.py','task159_smoke':'src/terminal_rlsd/task159_smoke.py','task86_turnwise':'src/terminal_rlsd/task86_turnwise.py'}
        for key,path in mapping.items():
            self.assertEqual(hashlib.sha256((P/'evidence/production'/path).read_bytes()).hexdigest(),manifest[key])
    def test_complete_pair_keys_and_unknown_causes(self):
        rows=a.readcsv(P/'TASK_FAILURE_CASEBOOK.csv')
        keys={(r['task_id_short'],r['model'],r['eval_seed'],r['eval_slot']) for r in rows}
        self.assertEqual(len(keys),240);self.assertEqual(sum(r['final_reward']=='0' for r in rows),104)
        self.assertTrue(all(r['causal_status']=='UNKNOWN' for r in rows))
    def test_no_u4_synthetic_groups(self):
        rows=a.readcsv(P/'SIGNAL_COVERAGE.csv')
        self.assertEqual(len([r for r in rows if r['scope']=='TASK_GROUP']),12)
        self.assertFalse(any(r['update']=='4' and r['scope']=='TASK_GROUP' for r in rows))
if __name__=='__main__':unittest.main()
