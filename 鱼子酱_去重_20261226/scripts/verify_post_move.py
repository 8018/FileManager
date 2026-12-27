# -*- coding: utf-8 -*-
"""W6 post-move verification (hard gate before any permanent deletion).

Re-hash every file of every keeper and every quarantined directory and compare
against that directory's own pre-move manifest.  Also verify source tree
reconciliation: baseline - moved names = current top-level dirs.
"""
from __future__ import annotations

import hashlib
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
SNAP = json.loads((WS / "00_baseline" / "source_snapshot.json").read_text(encoding="utf-8"))
QROOT = PLAN["quarantine_root"]
CHUNK = 8 * 1024 * 1024
OUT = WS / "03_logs" / "post_move_verification.json"


def now():
    return datetime.now(TZ).isoformat(timespec="seconds")


def sha256_file(path):
    h = hashlib.sha256(); n = 0
    with open(path, "rb") as f:
        before = os.fstat(f.fileno())
        while True:
            b = f.read(CHUNK)
            if not b: break
            h.update(b); n += len(b)
        after = os.fstat(f.fileno())
    if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
        raise RuntimeError("file changed while hashing")
    if n != after.st_size:
        raise RuntimeError("byte count mismatch")
    return h.hexdigest(), n, after.st_mtime_ns


def verify_dir(item_path, manifest, label):
    top = Path(item_path); out = {"label": label, "path": str(top), "exists": top.is_dir() and not top.is_symlink()}
    if not out["exists"]:
        out.update({"passed": False, "error": "directory missing"}); return out
    seen = {}
    reparse = []
    for cur, dirs, files in os.walk(top, topdown=True, followlinks=False):
        # symlink/reparse check for directories
        for d in list(dirs):
            p = os.path.join(cur, d)
            try:
                st = os.stat(p, follow_symlinks=False)
                if getattr(st, "st_file_attributes", 0) & 0x400:
                    reparse.append(os.path.relpath(p, top))
            except OSError:
                pass
        for fn in files:
            p = os.path.join(cur, fn); rel = os.path.relpath(p, top).replace("\\", "/")
            try:
                st = os.stat(p, follow_symlinks=False)
                digest, n, mt = sha256_file(p)
                seen[rel] = {"size_bytes": n, "sha256": digest, "mtime_ns": mt}
            except Exception as e:
                seen[rel] = {"error": repr(e)}
    expected = {f["relative_path"]: f for f in manifest["files"]}
    missing = [r for r in expected if r not in seen]
    extra = [r for r in seen if r not in expected]
    mismatch = []
    for r in sorted(set(expected) & set(seen)):
        e = expected[r]; s = seen[r]
        if "error" in s or s["size_bytes"] != e["size_bytes"] or s["sha256"] != e["sha256"] or s["mtime_ns"] != e["mtime_ns"]:
            mismatch.append({"relative_path": r, "expected": e, "got": s})
    out.update({"expected_files": len(expected), "seen_files": len(seen), "expected_bytes": sum(x["size_bytes"] for x in expected.values()),
                "seen_bytes": sum(s.get("size_bytes", 0) for s in seen.values()), "missing": missing[:20], "extra": extra[:20],
                "missing_count": len(missing), "extra_count": len(extra), "mismatch": mismatch[:20], "mismatch_count": len(mismatch),
                "reparse": reparse, "passed": not (missing or extra or mismatch or reparse)})
    return out


def main():
    t0 = time.time()
    all_ok = True
    keep_results = []; quar_results = []
    log = (WS / "03_logs" / "operation_log.jsonl")
    # Global state checks first.
    top_items = sorted(os.listdir(PLAN["source"]))
    cur_dirs = sorted(n for n in top_items if os.path.isdir(os.path.join(PLAN["source"], n)))
    cur_files = sorted(n for n in top_items if os.path.isfile(os.path.join(PLAN["source"], n)))
    base_dirs = sorted(r["original_name"] for r in SNAP["records"])
    removed_names = sorted(r["original_name"] for r in PLAN["removals"])
    expected_dirs = sorted(set(base_dirs) - set(removed_names))
    base_top_files = sorted(f["name"] for f in SNAP["top_level_files"])
    global_checks = {
        "source_directory_count_expected_675": len(cur_dirs) == 357,
        "source_directory_names_equal_baseline_minus_removed": cur_dirs == expected_dirs,
        "source_top_level_files_unchanged": cur_files == base_top_files,
        "quarantine_root_exists": os.path.isdir(QROOT),
        "quarantine_direct_child_names_equal_removed": os.path.isdir(QROOT) and sorted(os.listdir(QROOT)) == removed_names,
        "all_removed_original_paths_absent": all(not os.path.exists(r["original_path"]) for r in PLAN["removals"]),
        "all_removed_quarantine_targets_exist": all(os.path.isdir(r["quarantine_target"]) for r in PLAN["removals"]),
        "all_keepers_original_paths_exist": all(os.path.isdir(k["original_path"]) for k in PLAN["keepers"]),
        "quarantine_has_only_expected_dirs": os.path.isdir(QROOT) and len(os.listdir(QROOT)) == 144,
    }
    print("global checks", global_checks, flush=True)
    all_ok = all(global_checks.values())

    for i, k in enumerate(PLAN["keepers"], 1):
        manifest = json.loads((WS / k["pre_manifest"]).read_text(encoding="utf-8"))
        res = verify_dir(k["original_path"], manifest, "keeper")
        res.update({"group": k["group"], "record_id": k["record_id"], "original_name": k["original_name"]})
        keep_results.append(res); all_ok = all_ok and res["passed"]
        if i % 10 == 0 or i == len(PLAN["keepers"]):
            print(f"keeper {i}/{len(PLAN['keepers'])} all_ok={all_ok} elapsed={round(time.time()-t0,1)}s", flush=True)
    for i, r in enumerate(PLAN["removals"], 1):
        manifest = json.loads((WS / r["pre_manifest"]).read_text(encoding="utf-8"))
        res = verify_dir(r["quarantine_target"], manifest, "quarantine")
        res.update({"group": r["group"], "record_id": r["record_id"], "original_name": r["original_name"]})
        quar_results.append(res); all_ok = all_ok and res["passed"]
        if i % 10 == 0 or i == len(PLAN["removals"]):
            print(f"quarantine {i}/{len(PLAN['removals'])} all_ok={all_ok} elapsed={round(time.time()-t0,1)}s", flush=True)

    result = {
        "schema": "yangchenchen-post-move-verification-v1", "run_id": PLAN["run_id"], "verified_at": now(),
        "elapsed_seconds": round(time.time() - t0, 1), "all_checks_passed": bool(all_ok),
        "global_checks": global_checks,
        "keeper_directories": keep_results, "quarantined_directories": quar_results,
        "summary": {"keepers_checked": len(keep_results), "keepers_passed": sum(x["passed"] for x in keep_results),
                    "quarantine_checked": len(quar_results), "quarantine_passed": sum(x["passed"] for x in quar_results),
                    "keeper_files_hashed": sum(x.get("seen_files", 0) for x in keep_results),
                    "keeper_bytes_hashed": sum(x.get("seen_bytes", 0) for x in keep_results),
                    "quarantine_files_hashed": sum(x.get("seen_files", 0) for x in quar_results),
                    "quarantine_bytes_hashed": sum(x.get("seen_bytes", 0) for x in quar_results)},
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    with log.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"time": now(), "event": "post_move_verification", "run_id": PLAN["run_id"],
                            "all_checks_passed": bool(all_ok), "keepers_checked": len(keep_results),
                            "quarantine_checked": len(quar_results), "file": "03_logs/post_move_verification.json"}, ensure_ascii=False) + "\n")
    print("W6_RESULT", json.dumps(result["summary"], ensure_ascii=False), "all_checks_passed", all_ok, "elapsed", result["elapsed_seconds"], flush=True)
    if not all_ok:
        bad = [x for x in keep_results + quar_results if not x["passed"]][:5]
        print(json.dumps(bad, ensure_ascii=False)[:3000], flush=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
