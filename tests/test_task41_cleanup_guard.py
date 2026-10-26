from __future__ import annotations
import os,tempfile,unittest
from pathlib import Path
from scripts.task41_cleanup_guard import candidate_errors,stat_snapshot

class CleanupGuardTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); self.path=self.root/"candidate.bin"; self.path.write_bytes(b"checkpoint intermediate"); self.expected=stat_snapshot(str(self.path))
 def tearDown(self): self.tmp.cleanup()
 def check(self,**kw):
  actual=stat_snapshot(str(self.path)) if self.path.exists() or self.path.is_symlink() else None
  return candidate_errors(self.expected,actual,allowed_roots=[str(self.root)],expected_uid=os.getuid(),**kw)
 def test_exact_file_eligible(self): self.assertEqual(self.check(),[])
 def test_symlink_rejected(self):
  target=self.root/"target"; target.write_bytes(b"x"); self.path.unlink(); self.path.symlink_to(target); e=self.check(); self.assertIn("not_regular_file",e); self.assertIn("path_resolves_through_symlink",e)
 def test_foreign_uid_rejected(self): self.assertIn("owner_mismatch",candidate_errors(self.expected,stat_snapshot(str(self.path)),allowed_roots=[str(self.root)],expected_uid=os.getuid()+1))
 def test_hardlink_rejected(self):
  os.link(self.path,self.root/"link"); e=self.check(); self.assertIn("nlink_drift",e); self.assertIn("hardlink_or_unexpected_link_count",e)
 def test_open_fd_rejected(self): self.assertIn("open_file_descriptor",self.check(open_paths=[str(self.path)]))
 def test_reference_rejected(self): self.assertIn("active_reference",self.check(referenced_paths=[str(self.path)]))
 def test_protected_rejected(self): self.assertIn("protected_path",self.check(protected_paths=[str(self.path)]))
 def test_outside_root_rejected(self):
  p=str(self.root.parent/"other"); e=dict(self.expected,path=p); a=dict(self.expected,path=p); r=candidate_errors(e,a,allowed_roots=[str(self.root)],expected_uid=os.getuid()); self.assertIn("outside_allowed_roots",r)
 def test_identity_drift_rejected(self):
  old=dict(self.expected); self.path.write_bytes(b"new size and identity"); e=candidate_errors(old,stat_snapshot(str(self.path)),allowed_roots=[str(self.root)],expected_uid=os.getuid()); self.assertTrue({"inode_drift","size_drift"}&set(e))
 def test_directory_rejected(self):
  p=self.root/"dir"; p.mkdir(); s=stat_snapshot(str(p)); self.assertIn("not_regular_file",candidate_errors(s,s,allowed_roots=[str(self.root)],expected_uid=os.getuid()))
 def test_missing_rejected(self):
  e=dict(self.expected,path=str(self.root/"missing")); self.assertIn("missing_or_unreadable",candidate_errors(e,None,allowed_roots=[str(self.root)],expected_uid=os.getuid()))
 def test_second_pass_missing_after_unlink_rejected(self):
  self.path.unlink(); self.assertIn("missing_or_unreadable",self.check())
if __name__=="__main__": unittest.main()

