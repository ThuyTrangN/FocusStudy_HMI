"""Offline, report-first storage reconciliation. Never changes SQLite or unlinks PDFs.

Apply requires explicit confirmation of ALL writers stopped and stopped process IDs.
PID checks supplement operator confirmation; they cannot discover remote workers.
"""
from contextlib import closing
import argparse
import ctypes
import hashlib
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from uuid import uuid4
from .file_storage import FileStorage, move_no_replace

KEY = re.compile(r"[0-9a-f]{32}\.pdf$")


def process_alive(pid):
    if pid <= 0:
        raise ValueError("PID must be positive")
    if os.name == "nt":
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE only
        if not handle:
            if ctypes.get_last_error() == 87:  # ERROR_INVALID_PARAMETER: PID absent
                return False
            raise RuntimeError("Cannot verify process; apply refused")
        try:
            return kernel.WaitForSingleObject(handle, 0) != 0
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)  # POSIX existence check; never used on Windows
        return True
    except ProcessLookupError:
        return False


def require_offline(confirmed, pids):
    if not confirmed or not pids:
        raise ValueError("Apply requires --confirm-all-writers-stopped and --stopped-pid")
    if any(process_alive(pid) for pid in pids):
        raise ValueError("A supplied backend/upload process is still alive; apply refused")


def inspect_storage(conn, storage, min_age=86400, now=None):
    now = time.time() if now is None else now
    rows = {r[0]: (r[1], r[2]) for r in conn.execute(
        "SELECT storage_key,file_size,sha256 FROM documents")}
    issues = []

    def issue(kind, key, path=None):
        item = {"kind": kind, "key": key}
        if path is not None:
            info = path.lstat()
            item.update(bytes=info.st_size, modified_at=info.st_mtime,
                        age_seconds=max(0, int(now-info.st_mtime)))
        issues.append(item)

    for key in rows:
        try:
            if not KEY.fullmatch(key):
                raise ValueError("Invalid key")
            main, trash = storage.path(key), storage.path(key+".deleting")
            if any(p.exists() and not p.is_file() for p in (main, trash)):
                raise ValueError("Not regular file")
            if main.exists() and trash.exists():
                issue("conflict", key, trash)
            elif not main.exists():
                if trash.exists():
                    issue("restore_candidate", key, trash)
                else:
                    issue("missing", key)
        except (ValueError, OSError):
            # Do not echo corrupt keys that might contain unrelated personal paths.
            issue("invalid_metadata_key", hashlib.sha256(key.encode()).hexdigest()[:16])
    for path in sorted(storage.root.iterdir()):
        name=path.name
        if name == ".quarantine":
            if path.is_symlink() or not path.is_dir(): issue("invalid_quarantine", name)
            continue
        try:
            storage.path(name)
            if not path.is_file():
                issue("invalid_entry", hashlib.sha256(name.encode()).hexdigest()[:16])
                continue
            if KEY.fullmatch(name) and name not in rows:
                issue("orphan_pdf", name, path)
            elif name.endswith(".deleting") and KEY.fullmatch(name[:-9]) and name[:-9] not in rows:
                issue("orphan_deleting", name, path)
            elif re.fullmatch(r"[0-9a-f]{32}\.part", name):
                issue("stale_part" if now-path.stat().st_mtime >= min_age else "recent_part", name, path)
            elif not KEY.fullmatch(name) and not (name.endswith(".deleting") and name[:-9] in rows):
                issue("unknown_entry", hashlib.sha256(name.encode()).hexdigest()[:16])
        except (OSError, ValueError):
            issue("invalid_entry", hashlib.sha256(name.encode()).hexdigest()[:16])
    return rows, issues


def reconcile(db_path, root, *, apply=False, action=None, keys=(),
              confirmed=False, pids=(), min_age=86400):
    if min_age < 3600:
        raise ValueError("Minimum part age is one hour")
    if apply:
        require_offline(confirmed, pids)
        if action not in ("restore", "quarantine-orphans", "quarantine-parts") or not keys:
            raise ValueError("Apply requires one explicit action and at least one --key")
    storage=FileStorage(root)
    if not storage.root.is_dir():
        raise ValueError("Storage directory must already exist")
    uri=Path(db_path).resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")  # Stable metadata snapshot; no schema/data writes.
        rows, issues=inspect_storage(conn, storage, min_age)
        report={"mode": "apply" if apply else "dry-run", "issues": issues,
                "issue_count": len(issues), "bytes": sum(i.get("bytes",0) for i in issues), "actions": []}
        if not apply:
            return report
        if any(i["kind"].startswith("invalid_") for i in issues):
            raise ValueError("Invalid storage/metadata entries; apply refused")
        allowed={"restore": {"restore_candidate"},
                 "quarantine-orphans": {"orphan_pdf","orphan_deleting"},
                 "quarantine-parts": {"stale_part"}}[action]
        for key in dict.fromkeys(keys):
            found=next((i for i in issues if i["key"]==key), None)
            if found is None:
                report["actions"].append({"key": key,"result":"no_candidate"})
                continue
            if found["kind"] not in allowed:
                report["actions"].append({"key": key,"result":"refused","reason":"incompatible_state"})
                continue
            try:
                if action=="restore":
                    source, target=storage.path(key+".deleting"), storage.path(key)
                    expected_size, expected_hash=rows[key]
                    digest=hashlib.sha256()
                    with source.open("rb") as stream:
                        while chunk:=stream.read(1024*1024): digest.update(chunk)
                    if source.stat().st_size!=expected_size or digest.hexdigest()!=expected_hash:
                        raise ValueError("Recovery file does not match metadata")
                else:
                    source=storage.path(key)
                    quarantine=storage.root/".quarantine"
                    if quarantine.is_symlink(): raise ValueError("Unsafe quarantine")
                    quarantine.mkdir(exist_ok=True)
                    target=quarantine/(key+"."+uuid4().hex+".quarantined")
                move_no_replace(source,target)
                report["actions"].append({"key":key,"result":"moved","destination":target.name})
            except (OSError, ValueError) as exc:
                report["actions"].append({"key":key,"result":"error","error_type":type(exc).__name__})
        return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    parser.add_argument("--storage",required=True)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--action",choices=("restore","quarantine-orphans","quarantine-parts"))
    parser.add_argument("--key",action="append",default=[])
    parser.add_argument("--min-part-age-hours",type=float,default=24)
    parser.add_argument("--confirm-all-writers-stopped",action="store_true")
    parser.add_argument("--stopped-pid",type=int,action="append",default=[])
    args=parser.parse_args(argv)
    try:
        report=reconcile(args.db,args.storage,apply=args.apply,action=args.action,keys=args.key,
            confirmed=args.confirm_all_writers_stopped,pids=args.stopped_pid,
            min_age=args.min_part_age_hours*3600)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        print(json.dumps({"error_type":type(exc).__name__,"result":"refused",
                          "reason":str(exc) if isinstance(exc,(ValueError,RuntimeError)) else "Cannot read database/storage or verify maintenance conditions"}))
        return 2
    print(json.dumps(report,ensure_ascii=True,indent=2))
    return 1 if any(a["result"] in ("error","refused") for a in report["actions"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
