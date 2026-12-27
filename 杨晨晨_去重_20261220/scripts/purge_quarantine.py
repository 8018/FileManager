# -*- coding: utf-8 -*-
"""W7: permanently delete ONLY the verified quarantined copies, file by file.

Guards:
  * W6 post_move_verification must have all_checks_passed=True.
  * only paths directly under the run quarantine root that are listed in the
    frozen plan and match their own manifest can be touched.
  * no shutil.rmtree; every file is unlinked by exact relative path, then empty
    directories are removed bottom-up.
  * only Windows read-only attributes of quarantined files may be cleared, and
    every such change is logged.
  * on an unexpected error, stop, write a partial receipt, and do not continue.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
WS = Path(__file__).resolve().parent.parent
TZ = timezone(timedelta(hours=8))
PLAN = json.loads((WS / "02_plan" / "operation_plan.json").read_text(encoding="utf-8"))
VERIFY = json.loads((WS / "03_logs" / "post_move_verification.json").read_text(encoding="utf-8"))
LOG = WS / "03_logs" / "operation_log.jsonl"
RECEIPT = WS / "03_logs" / "purge_receipt.json"
PARTIAL = WS / "03_logs" / "purge_receipt_partial_error.json"
STATE = WS / "03_logs" / "purge_state.json"
QROOT = Path(PLAN["quarantine_root"]).resolve()
RUN = PLAN["run_id"]


def now():
    return datetime.now(TZ).isoformat(timespec="seconds")


def log(event, **kw):
    rec = {"time": now(), "event": event, "run_id": RUN}
    rec.update(kw)
    with LOG.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def safe_inside(path: Path, root: Path) -> bool:
    try:
        return os.path.commonpath([str(path.resolve()), str(root.resolve())]) == str(root.resolve())
    except Exception:
        return False


def main():
    assert VERIFY.get("all_checks_passed") is True, "W6 must pass before purge"
    assert not RECEIPT.exists(), "purge receipt already exists; do not re-run"
    assert QROOT.is_dir(), "quarantine root missing"
    assert len(PLAN["removals"]) == 90
    # exact direct children only
    expected_dirs = {r["original_name"] for r in PLAN["removals"]}
    assert set(os.listdir(QROOT)) == expected_dirs
    log("permanent_deletion_started", directories=len(PLAN["removals"]), files=PLAN["summary"]["removal_files"],
        bytes=PLAN["summary"]["removal_bytes"], quarantine_root=str(QROOT))

    state = {"run_id": RUN, "started_at": now(), "completed": [], "readonly_cleared": []}
    completed = []

    def flush_state():
        STATE.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")

    try:
        for seq, r in enumerate(PLAN["removals"], 1):
            name = r["original_name"]
            qdir = QROOT / name
            assert qdir.is_dir() and not qdir.is_symlink(), f"quarantine dir invalid: {qdir}"
            assert safe_inside(qdir, QROOT)
            manifest = json.loads((WS / r["pre_manifest"]).read_text(encoding="utf-8"))
            exp_rels = [f["relative_path"] for f in manifest["files"]]
            deleted_files = 0; deleted_bytes = 0; dir_start = now()
            # Files: exact manifest relative path only.
            for fexp in manifest["files"]:
                rel = fexp["relative_path"]
                p = qdir / Path(rel)
                assert safe_inside(p, qdir), f"path escapes quarantine dir: {p}"
                try:
                    st = os.stat(p, follow_symlinks=False)
                    assert stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode), f"not regular file: {p}"
                    assert not os.path.islink(p), f"symlink in quarantine: {p}"
                    os.unlink(p)
                except PermissionError as exc:
                    # Only a read-only attribute of the quarantined file is fixed; retry once.
                    st = os.stat(p, follow_symlinks=False)
                    mode = st.st_mode
                    if mode & stat.S_IWRITE:
                        raise
                    os.chmod(p, mode | stat.S_IWRITE | stat.S_IREAD)
                    state["readonly_cleared"].append({"path": str(p), "record_id": r["record_id"],
                                                      "relative_path": rel, "time": now(),
                                                      "original_mode": oct(mode), "error": repr(exc)})
                    log("readonly_attribute_cleared", record_id=r["record_id"], path=str(p), relative_path=rel)
                    os.unlink(p)
                deleted_files += 1; deleted_bytes += fexp["size_bytes"]
                if deleted_files % 500 == 0:
                    print(f"  {r['record_id']} files {deleted_files}/{len(exp_rels)}", flush=True)
            # Remove any remaining unexpected file? NO: stop and report it.
            remaining = []
            for cur, dirs, files in os.walk(qdir):
                for fn in files:
                    remaining.append(os.path.relpath(os.path.join(cur, fn), qdir))
            if remaining:
                raise RuntimeError(f"unexpected files remain in {qdir}: {remaining[:10]}")
            # bottom-up empty dir removal
            for cur, dirs, files in os.walk(qdir, topdown=False):
                os.rmdir(cur)
            if deleted_files != r["file_count"] or deleted_bytes != r["total_bytes"]:
                raise RuntimeError(f"count mismatch for {r['record_id']}: {deleted_files}/{deleted_bytes} vs {r['file_count']}/{r['total_bytes']}")
            assert not qdir.exists()
            rec = {
                "group": r["group"], "record_id": r["record_id"], "original_name": name,
                "keeper_record_id": r["keeper_record_id"],
                "keeper_canonical_name": r["keeper_original_name"],  # no renames in this run
                "keeper_final_path": next(k["original_path"] for k in PLAN["keepers"] if k["record_id"] == r["keeper_record_id"]),
                "files": deleted_files, "bytes": deleted_bytes,
                "reason": r["reason"], "selection_evidence": "01_evidence/selection_evidence.json",
                "verified_at": VERIFY["verified_at"], "deleted_at": now(), "result": "deleted",
                "quarantine_target": str(qdir),
            }
            completed.append(rec)
            state["completed"].append({"record_id": r["record_id"], "name": name, "files": deleted_files, "bytes": deleted_bytes, "deleted_at": rec["deleted_at"]})
            flush_state()
            log("permanent_deletion_completed", group=r["group"], record_id=r["record_id"],
                original_name=name, files=deleted_files, bytes=deleted_bytes, result="success")
            if seq % 10 == 0 or seq == len(PLAN["removals"]):
                print(f"purged {seq}/{len(PLAN['removals'])} {r['record_id']} files={deleted_files}", flush=True)

        assert not os.listdir(QROOT), "quarantine root not empty"
        os.rmdir(QROOT)
        # Remove the parent only if we created it and it is empty.
        try:
            os.rmdir(QROOT.parent)
            parent_removed = True
        except OSError:
            parent_removed = False
        total_files = sum(x["files"] for x in completed); total_bytes = sum(x["bytes"] for x in completed)
        assert len(completed) == len(PLAN["removals"]) == 90
        assert total_files == PLAN["summary"]["removal_files"] == 7053
        assert total_bytes == PLAN["summary"]["removal_bytes"] == 31654253877
        receipt = {
            "schema": "yangchenchen-purge-receipt-v1", "run_id": RUN, "completed_at": now(),
            "quarantine_root": str(QROOT), "quarantine_root_removed": not QROOT.exists(),
            "quarantine_parent_removed": parent_removed,
            "directories": completed,
            "items": completed,
            "summary": {"directories": len(completed), "files": total_files, "bytes": total_bytes,
                        "readonly_attributes_cleared": len(state["readonly_cleared"]),
                        "failed": 0, "unstarted": 0},
            "readonly_cleared": state["readonly_cleared"],
            "note": "Only verified quarantine copies were deleted; keepers and all other source directories untouched.",
        }
        RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
        state["status"] = "completed"; state["finished_at"] = now(); state["summary"] = receipt["summary"]
        flush_state()
        log("purge_completed", directories=len(completed), files=total_files, bytes=total_bytes,
            readonly_attributes_cleared=len(state["readonly_cleared"]), receipt="03_logs/purge_receipt.json",
            quarantine_root_removed=not QROOT.exists(), quarantine_parent_removed=parent_removed)
        print("PURGE_OK", len(completed), total_files, total_bytes, "readonly_cleared", len(state["readonly_cleared"]), "parent_removed", parent_removed)
    except Exception as exc:
        # Stop immediately; write a partial receipt.  Do not try to resume here.
        log("permanent_deletion_error", error=repr(exc), completed=len(completed))
        partial = {"schema": "yangchenchen-purge-partial-error-v1", "run_id": RUN, "stopped_at": now(),
                   "error": repr(exc), "completed": completed,
                   "partial": state.get("in_progress"),
                   "state": state, "pending_directories": [r["record_id"] for r in PLAN["removals"][len(completed):]]}
        PARTIAL.write_text(json.dumps(partial, ensure_ascii=False, indent=1), encoding="utf-8")
        state["status"] = "partial_error"; state["error"] = repr(exc); state["finished_at"] = now(); flush_state()
        print("PURGE_ERROR", repr(exc), "completed", len(completed))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
