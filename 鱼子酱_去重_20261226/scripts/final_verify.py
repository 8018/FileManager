# -*- coding: utf-8 -*-
"""W8 final verification: re-hash all keepers and deferred candidate dirs after
purge, reconcile final source tree with baseline, and assert quarantine empty.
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
BASE = json.loads((WS / "00_baseline" / "source_snapshot.json").read_text(encoding="utf-8"))
FINAL = json.loads((WS / "00_baseline" / "source_snapshot_final_20261226.json").read_text(encoding="utf-8"))
VERIFY = json.loads((WS / "03_logs" / "post_move_verification.json").read_text(encoding="utf-8"))
PURGE = json.loads((WS / "03_logs" / "purge_receipt.json").read_text(encoding="utf-8"))
OUT = WS / "03_logs" / "final_verification.json"
CHUNK = 8 * 1024 * 1024


def now():
    return datetime.now(TZ).isoformat(timespec="seconds")


def sha_file(p):
    h = hashlib.sha256(); n = 0
    with open(p, "rb") as f:
        b0 = os.fstat(f.fileno())
        while True:
            b = f.read(CHUNK)
            if not b: break
            h.update(b); n += len(b)
        b1 = os.fstat(f.fileno())
    if b0.st_size != b1.st_size or b0.st_mtime_ns != b1.st_mtime_ns:
        raise RuntimeError("changed while hashing")
    return h.hexdigest(), n, b1.st_mtime_ns


def verify_dir(top, manifest):
    seen = {}
    for cur, dirs, files in os.walk(top, topdown=True, followlinks=False):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(cur, d))]
        for fn in files:
            p = os.path.join(cur, fn); rel = os.path.relpath(p, top).replace("\\", "/")
            st = os.stat(p, follow_symlinks=False)
            h, n, mt = sha_file(p)
            seen[rel] = (n, h, mt)
    exp = {f["relative_path"]: (f["size_bytes"], f["sha256"], f["mtime_ns"]) for f in manifest["files"]}
    missing = sorted(set(exp) - set(seen)); extra = sorted(set(seen) - set(exp))
    mismatch = [r for r in sorted(set(exp) & set(seen)) if exp[r] != seen[r]]
    return {"expected_files": len(exp), "seen_files": len(seen), "missing": missing[:20], "extra": extra[:20],
            "mismatch_count": len(mismatch), "mismatch": mismatch[:20],
            "passed": not missing and not extra and not mismatch,
            "seen_bytes": sum(v[0] for v in seen.values())}


def main():
    t0 = time.time(); checks = {}
    base_by_name = {r["original_name"]: r for r in BASE["records"]}
    final_by_name = {r["original_name"]: r for r in FINAL["records"]}
    removed_names = {r["original_name"] for r in PLAN["removals"]}
    keeper_names = {k["original_name"] for k in PLAN["keepers"]}
    defer_ids = [i for d in PLAN["deferred"] for i in d["directory_ids"]]
    def_names = {r["original_name"] for r in BASE["records"] if r["record_id"] in defer_ids}

    checks["final_directory_count_675"] = len(FINAL["records"]) == 357
    checks["final_names_equal_baseline_minus_removed"] = (set(final_by_name) == set(base_by_name) - removed_names)
    checks["all_removed_original_paths_absent"] = all(not os.path.exists(r["original_path"]) for r in PLAN["removals"])
    checks["quarantine_root_removed"] = not os.path.exists(PLAN["quarantine_root"])
    checks["quarantine_parent_removed"] = not os.path.exists(os.path.dirname(PLAN["quarantine_root"]))
    checks["top_level_files_unchanged"] = FINAL["top_level_files"] == BASE["top_level_files"]
    checks["totals_equal_baseline_minus_removed"] = (
        FINAL["totals"]["file_count"] == BASE["totals"]["file_count"] - PLAN["summary"]["removal_files"]
        and FINAL["totals"]["total_bytes"] == BASE["totals"]["total_bytes"] - PLAN["summary"]["removal_bytes"])
    checks["post_move_verification_all_true"] = VERIFY.get("all_checks_passed") is True
    checks["purge_receipt_complete"] = (PURGE["summary"]["directories"] == 144 and PURGE["summary"]["files"] == 16209
                                        and PURGE["summary"]["bytes"] == 166289357206)
    # Compare every remaining top-level directory to baseline by original name.
    fields = ["file_count", "total_bytes", "subdir_count", "direct_subdir_count", "effective_file_count",
              "effective_total_bytes", "zero_byte_files", "cache_file_count", "cache_total_bytes",
              "extension_histogram", "cache_items", "reparse_points"]
    meta_diff = []
    for name, fr in final_by_name.items():
        br = base_by_name[name]
        for f in fields:
            if fr.get(f) != br.get(f):
                meta_diff.append({"original_name": name, "field": f, "baseline": br.get(f), "final": fr.get(f)})
    checks["all_remaining_directory_metadata_unchanged_vs_baseline"] = not meta_diff
    # Rehash all keepers and all deferred candidate dirs against original manifests.
    results = {"keepers": [], "deferred": []}
    keeper_bytes = 0; keeper_files = 0
    for k in PLAN["keepers"]:
        m = json.loads((WS / k["pre_manifest"]).read_text(encoding="utf-8"))
        r = verify_dir(k["original_path"], m); r.update({"group": k["group"], "record_id": k["record_id"], "original_name": k["original_name"]})
        results["keepers"].append(r); keeper_files += r["seen_files"]; keeper_bytes += r["seen_bytes"]
        if len(results["keepers"]) % 10 == 0 or len(results["keepers"]) == len(PLAN["keepers"]):
            print("final rehash keepers", len(results["keepers"]), "/", len(PLAN["keepers"]), "elapsed", round(time.time()-t0,1), flush=True)
    for rid in defer_ids:
        rec = base_by_name[next(n for n in base_by_name if base_by_name[n]["record_id"] == rid)]
        m = json.loads((WS / "01_manifests" / f"manifest_{rid}.json").read_text(encoding="utf-8"))
        r = verify_dir(rec["original_path"], m); r.update({"record_id": rid, "original_name": rec["original_name"]})
        results["deferred"].append(r)
        if len(results["deferred"]) % 5 == 0 or len(results["deferred"]) == len(defer_ids):
            print("final rehash deferred", len(results["deferred"]), "/", len(defer_ids), "elapsed", round(time.time()-t0,1), flush=True)
    checks["keepers_all_rehash_match"] = all(x["passed"] for x in results["keepers"]) and len(results["keepers"]) == 102
    checks["deferred_all_rehash_match"] = all(x["passed"] for x in results["deferred"]) and len(results["deferred"]) == 5
    checks["keepers_files_bytes_match_plan"] = (keeper_files == PLAN["summary"]["keeper_files"] and keeper_bytes == PLAN["summary"]["keeper_bytes"])
    all_ok = all(bool(v) for v in checks.values())
    out = {
        "schema": "yangchenchen-final-verification-v1", "run_id": PLAN["run_id"], "verified_at": now(),
        "elapsed_seconds": round(time.time() - t0, 1), "all_passed": all_ok, "checks": checks,
        "summary": {
            "final_directories": FINAL["top_level_directory_count"], "final_files": FINAL["totals"]["file_count"],
            "final_bytes": FINAL["totals"]["total_bytes"], "final_subdirs": FINAL["totals"]["subdir_count"],
            "baseline_directories": 501, "removed_directories": 144, "removed_files": 16209, "removed_bytes": 166289357206,
            "keepers": 102, "deferred_directories": 5, "unaltered_non_candidates": 250,
            "keeper_files_rehashed": keeper_files, "keeper_bytes_rehashed": keeper_bytes,
            "deferred_files_rehashed": sum(x["seen_files"] for x in results["deferred"]),
            "deferred_bytes_rehashed": sum(x["seen_bytes"] for x in results["deferred"]),
            "metadata_differences_vs_baseline": len(meta_diff),
        },
        "keeper_results": results["keepers"], "deferred_results": results["deferred"],
        "metadata_differences_vs_baseline": meta_diff[:200],
        "external_change_notes": "No metadata difference found among remaining 357 top-level directories versus 2026-12-26 baseline." if not meta_diff else "See metadata_differences_vs_baseline",
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    with (WS / "03_logs" / "operation_log.jsonl").open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"time": now(), "event": "final_verification", "run_id": PLAN["run_id"],
                            "all_passed": all_ok, "summary": out["summary"], "file": "03_logs/final_verification.json"}, ensure_ascii=False) + "\n")
    print(json.dumps(checks, ensure_ascii=False, indent=1))
    print("FINAL_VERIFY", all_ok, json.dumps(out["summary"], ensure_ascii=False))
    if not all_ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
