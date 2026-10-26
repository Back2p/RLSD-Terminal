"""Fail-closed metadata guard for exact Task41 candidates; never deletes files."""
from __future__ import annotations
import os, stat
from pathlib import Path
from typing import Iterable, Mapping

def stat_snapshot(path: str) -> dict[str, int | str]:
    st=os.lstat(path)
    kind="file" if stat.S_ISREG(st.st_mode) else "dir" if stat.S_ISDIR(st.st_mode) else "symlink" if stat.S_ISLNK(st.st_mode) else "special"
    return {"path":os.path.abspath(path),"kind":kind,"uid":st.st_uid,"gid":st.st_gid,"mode":stat.S_IMODE(st.st_mode),"size":st.st_size,"blocks":getattr(st,"st_blocks",0),"allocated_bytes":getattr(st,"st_blocks",0)*512,"device":st.st_dev,"inode":st.st_ino,"nlink":st.st_nlink}

def candidate_errors(expected: Mapping[str,object], actual: Mapping[str,object] | None, *, allowed_roots: Iterable[str], expected_uid: int, open_paths: Iterable[str]=(), referenced_paths: Iterable[str]=(), protected_paths: Iterable[str]=()) -> list[str]:
    errors=[]; raw=str(expected.get("path","")); path=os.path.abspath(raw)
    if not os.path.isabs(raw): errors.append("path_not_absolute")
    real=os.path.realpath(path)
    inside=False
    for root in allowed_roots:
        root_abs=os.path.abspath(root)
        root_real=os.path.realpath(root_abs)
        try:
            relative=Path(path).relative_to(Path(root_abs))
        except ValueError:
            continue
        if os.path.commonpath([root_real,real])!=root_real:
            continue
        inside=True
        current=Path(root_abs)
        for part in relative.parts:
            current=current/part
            if current.is_symlink():
                errors.append("path_resolves_through_symlink")
                break
    if not inside: errors.append("outside_allowed_roots")
    protected=[os.path.realpath(os.path.abspath(x)) for x in protected_paths]
    if any(real==p or os.path.commonpath([p,real])==p for p in protected): errors.append("protected_path")
    if actual is None: return errors+["missing_or_unreadable"]
    if actual.get("path")!=path: errors.append("path_identity_mismatch")
    if actual.get("kind")!="file": errors.append("not_regular_file")
    if actual.get("uid")!=expected_uid or actual.get("uid")!=expected.get("uid"): errors.append("owner_mismatch")
    if actual.get("gid")!=expected.get("gid"): errors.append("group_mismatch")
    for field in ("device","inode","size","blocks","nlink"):
        if actual.get(field)!=expected.get(field): errors.append(field+"_drift")
    if actual.get("allocated_bytes")!=expected.get("allocated_bytes"): errors.append("allocated_bytes_drift")
    if actual.get("nlink")!=1: errors.append("hardlink_or_unexpected_link_count")
    if path in {os.path.abspath(x) for x in open_paths}: errors.append("open_file_descriptor")
    if path in {os.path.abspath(x) for x in referenced_paths}: errors.append("active_reference")
    return errors

