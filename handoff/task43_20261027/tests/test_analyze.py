import unittest,json,copy,importlib.util
from pathlib import Path
R=Path(__file__).resolve().parents[1];s=importlib.util.spec_from_file_location('audit',R/'scripts/analyze.py');a=importlib.util.module_from_spec(s);s.loader.exec_module(a)
class Tests(unittest.TestCase):
 def setUp(self):self.d=json.loads((R/'evidence/REMOTE_METADATA.json').read_text())
 def test_identity(self):self.assertEqual(len(a.validate(self.d)),64)
 def test_duplicate_rejected(self):
  self.d['runtime_rows'][0]=self.d['runtime_rows'][1]
  with self.assertRaises(ValueError):a.validate(self.d)
 def test_missing_reward_rejected(self):
  del self.d['runtime_rows'][0]['episodes'][0]['reward']
  with self.assertRaises(ValueError):a.validate(self.d)
 def test_journal_identity_rejected(self):
  row=next(r for r in self.d['runtime_rows'] if r['journal_rows']);row['journal_rows'][0]['task_id']='wrong'
  with self.assertRaises(ValueError):a.validate(self.d)
 def test_u4_files(self):
  rs=[r for r in a.validate(self.d) if r['update']==4];self.assertEqual(len(rs),16);self.assertTrue(all(r['episodes'][0]['reward']==0 for r in rs));self.assertEqual(sum(r['journal_present'] for r in rs),14)
 def test_task_repeats(self):
  ts={u:{r['task_id'] for r in self.d['runtime_rows'] if r['update']==u} for u in (1,2,3,4)};self.assertEqual(len(ts[3]&ts[4]),2);self.assertEqual(len(ts[4]-set.union(ts[1],ts[2],ts[3])),2)
if __name__=='__main__':unittest.main()
