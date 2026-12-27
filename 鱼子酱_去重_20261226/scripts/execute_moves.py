# -*- coding: utf-8 -*-
"""W5: same-volume rename of the 90 non-keepers into a new quarantine root.

This stage does NOT delete anything.  Each move is logged; on any exception,
all moves made in this run are rolled back in reverse order and the process
stops with a failure record.  The run is designed to be executed once.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
WS = Path(__file__).resolve().parent.parent
TZ = timezone(timedelta(hours=8))
PLAN = json.loads((WS / "02_plan" / "operation_plan.json").read_text(encoding="utf-8"))
PRECHECK = json.loads((WS / "02_plan" / "plan_validation_precheck.json").read_text(encoding="utf-8"))
LOG = WS / "03_logs" / "operation_log.jsonl"
RUN = PLAN["run_id"]
QROOT = Path(PLAN["quarantine_root"])
STATE = WS / "03_logs" / "move_execution_summary.json"


def now():
    return datetime.now(TZ).isoformat(timespec="seconds")


def log(event, **kw):
    rec = {"time": now(), "event": event, "run_id": RUN}
    rec.update(kw)
    with LOG.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    assert PRECHECK["all_passed"], "precheck not passed"
    assert not QROOT.exists(), "quarantine root already exists"
    assert len(PLAN["removals"]) == 144
    assert not STATE.exists(), "move execution summary already exists (run once)"
    log("plan_validated", keepers=len(PLAN["keepers"]), removals=len(PLAN["removals"]),
        removal_files=PLAN["summary"]["removal_files"], removal_bytes=PLAN["summary"]["removal_bytes"],
        plan="02_plan/operation_plan.json", validation="02_plan/plan_validation_precheck.json")
    parent = QROOT.parent
    created_parent = False
    if not parent.exists():
        parent.mkdir(parents=False, exist_ok=False)
        created_parent = True
    QROOT.mkdir(parents=False, exist_ok=False)
    log("created_quarantine_run", root=str(QROOT), parent_created=created_parent)

    moved = []
    try:
        for i, r in enumerate(PLAN["removals"], 1):
            src = Path(r["original_path"]); dst = Path(r["quarantine_target"])
            if not src.is_dir() or src.is_symlink():
                raise RuntimeError(f"source not a normal directory: {src}")
            if dst.exists():
                raise RuntimeError(f"target exists: {dst}")
            if dst.parent != QROOT:
                raise RuntimeError("target not directly in current quarantine root")
            if os.path.splitdrive(str(src))[0].lower() != os.path.splitdrive(str(dst))[0].lower():
                raise RuntimeError("cross-volume move refused")
            os.rename(src, dst)
            moved.append(r)
            log("moved_to_quarantine", group=r["group"], record_id=r["record_id"], **{"from": str(src), "to": str(dst)},
                files=r["file_count"], bytes=r["total_bytes"], result="success")
            if i % 10 == 0 or i == len(PLAN["removals"]):
                print(f"moved {i}/{len(PLAN['removals'])} last={r['record_id']}", flush=True)
        log("awaiting_post_move_verification", moved_directories=len(moved),
            moved_files=sum(x["file_count"] for x in moved), moved_bytes=sum(x["total_bytes"] for x in moved))
        STATE.write_text(json.dumps({
            "run_id": RUN, "status": "awaiting_post_move_verification", "finished_at": now(),
            "quarantine_root": str(QROOT), "moved_count": len(moved),
            "moved_record_ids": [x["record_id"] for x in moved],
            "moved_files": sum(x["file_count"] for x in moved),
            "moved_bytes": sum(x["total_bytes"] for x in moved),
            "source_writes": "rename only; no delete",
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        print("MOVE_OK", len(moved), sum(x["file_count"] for x in moved), sum(x["total_bytes"] for x in moved))
    except Exception as exc:
        log("move_error_rollback_started", error=repr(exc), moved_before_error=len(moved))
        rollback_errors = []
        for r in reversed(moved):
            try:
                os.rename(r["quarantine_target"], r["original_path"])
                log("rollback_moved_back", group=r["group"], record_id=r["record_id"], **{"from": r["quarantine_target"], "to": r["original_path"]}, result="success")
            except Exception as re:
                rollback_errors.append({"record_id": r["record_id"], "error": repr(re)})
                log("rollback_failed", record_id=r["record_id"], error=repr(re))
        STATE.write_text(json.dumps({"run_id": RUN, "status": "failed_rolled_back" if not rollback_errors else "failed_rollback_incomplete",
                                     "error": repr(exc), "moved_before_error": len(moved), "rollback_errors": rollback_errors,
                                     "finished_at": now()}, ensure_ascii=False, indent=1), encoding="utf-8")
        print("MOVE_FAILED", repr(exc), "moved_before_error", len(moved), "rollback_errors", rollback_errors)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
