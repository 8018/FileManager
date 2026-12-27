# -*- coding: utf-8 -*-
"""W4 pre-execution assertions: read-only checks of the frozen plan.

Checks paths, counts, disjointness, all planned files exist with the exact
relative path/size/mtime recorded in their frozen manifests, and that the
quarantine target is new and on the same drive.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
WS = Path(__file__).resolve().parent.parent
PLAN = json.loads((WS / "02_plan" / "operation_plan.json").read_text(encoding="utf-8"))
SNAP = json.loads((WS / "00_baseline" / "source_snapshot.json").read_text(encoding="utf-8"))
RECHECK = json.loads((WS / "00_baseline" / "source_snapshot_20261225.json").read_text(encoding="utf-8"))
RECS = {r["record_id"]: r for r in SNAP["records"]}
checks = {}


def add(name, value, details=None):
    checks[name] = {"passed": bool(value), "details": details}
    if not value:
        print("FAILED:", name, details)
    return bool(value)


add("baseline_equals_20261225_recheck",
    SNAP["totals"] == RECHECK["totals"] and all(a == b for a, b in zip(SNAP["records"], RECHECK["records"]))
    and SNAP["top_level_files"] == RECHECK["top_level_files"])
keepers = PLAN["keepers"]; removals = PLAN["removals"]; deferred = PLAN["deferred"]
kid = [x["record_id"] for x in keepers]; rid = [x["record_id"] for x in removals]
allids = kid + rid
add("no_duplicate_records_across_keepers_removals", len(allids) == len(set(allids)) and len(kid) == len(set(kid)) and len(rid) == len(set(rid)))
add("keeper_removal_counts", len(keepers) == 74 and len(removals) == 90 and len(deferred) == 9, {"keepers": len(keepers), "removals": len(removals)})
add("summary_counts_consistent",
    PLAN["summary"]["keepers"] == len(keepers) and PLAN["summary"]["removals"] == len(removals)
    and PLAN["summary"]["removal_files"] == sum(x["file_count"] for x in removals)
    and PLAN["summary"]["removal_bytes"] == sum(x["total_bytes"] for x in removals)
    and PLAN["summary"]["keeper_files"] == sum(x["file_count"] for x in keepers)
    and PLAN["summary"]["keeper_bytes"] == sum(x["total_bytes"] for x in keepers))
add("removal_totals_match_snapshot",
    sum(RECS[i]["file_count"] for i in rid) == sum(x["file_count"] for x in removals)
    and sum(RECS[i]["total_bytes"] for i in rid) == sum(x["total_bytes"] for x in removals),
    {"removal_files": sum(x["file_count"] for x in removals), "removal_bytes": sum(x["total_bytes"] for x in removals)})
add("all_keepers_exist", all(os.path.isdir(x["original_path"]) for x in keepers))
add("all_removals_exist", all(os.path.isdir(x["original_path"]) for x in removals))
add("original_paths_unique", len({x["original_path"].casefold() for x in keepers + removals}) == len(allids))
qroot = PLAN["quarantine_root"]
add("quarantine_root_absent", not os.path.exists(qroot), qroot)
add("quarantine_parent_absent", not os.path.exists(os.path.dirname(qroot)), os.path.dirname(qroot))
add("quarantine_same_drive", os.path.splitdrive(qroot)[0].lower() == os.path.splitdrive(PLAN["source"])[0].lower(), {"q": os.path.splitdrive(qroot)[0], "src": os.path.splitdrive(PLAN["source"])[0]})
targets = [x["quarantine_target"] for x in removals]
add("all_quarantine_targets_absent", all(not os.path.exists(t) for t in targets))
add("quarantine_targets_inside_new_root", all(os.path.dirname(t) == qroot for t in targets))
# Manifest/file-tree exact checks.
mismatch = [] ; checked_records = 0; checked_files = 0
for action_list, label in ((keepers, "keeper"), (removals, "removal")):
    for item in action_list:
        m = json.loads((WS / item["pre_manifest"]).read_text(encoding="utf-8"))
        top = item["original_path"]
        seen = {}
        for cur, dirs, files in os.walk(top, followlinks=False):
            for fn in files:
                p = os.path.join(cur, fn); rel = os.path.relpath(p, top).replace("\\", "/")
                st = os.stat(p, follow_symlinks=False)
                seen[rel] = (st.st_size, st.st_mtime_ns)
        expected = {f["relative_path"]: (f["size_bytes"], f["mtime_ns"]) for f in m["files"]}
        if seen != expected:
            extra = sorted(set(seen) - set(expected))[:5]; missing = sorted(set(expected) - set(seen))[:5]
            diff = [(k, expected[k], seen[k]) for k in sorted(set(expected) & set(seen)) if expected[k] != seen[k]][:5]
            mismatch.append({"record_id": item["record_id"], "extra": extra, "missing": missing, "diff": diff})
        checked_records += 1; checked_files += len(seen)
add("metadata_stat_matches_frozen_manifests", not mismatch, {"records_checked": checked_records, "files_checked": checked_files, "mismatch": mismatch[:10]})
add("no_rename_actions", PLAN["allow_rename"] is False and all(x["renamed"] is False for x in keepers) and all(x["original_name"] == RECS[x["record_id"]]["original_name"] for x in keepers + removals))
add("source_file_count_765_still", len([x for x in os.listdir(PLAN["source"]) if os.path.isdir(os.path.join(PLAN["source"], x))]) == 765)

summary = {"all_passed": all(v["passed"] for v in checks.values()), "checked_at": __import__("datetime").datetime.now(__import__("datetime").timezone(__import__("datetime").timedelta(hours=8))).isoformat(timespec="seconds"), "checks": checks}
(WS / "02_plan" / "plan_validation_precheck.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"all_passed": summary["all_passed"], "checks": {k: v["passed"] for k, v in checks.items()}}, ensure_ascii=False, indent=1))
if not summary["all_passed"]:
    raise SystemExit(1)
