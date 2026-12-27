# -*- coding: utf-8 -*-
"""W8: final ledgers / CSVs / summary for the completed cleanup."""
from __future__ import annotations

import collections
import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

WS = Path(__file__).resolve().parent.parent
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ).isoformat(timespec="seconds")
PLAN = json.loads((WS / "02_plan" / "operation_plan.json").read_text(encoding="utf-8"))
FINALG = json.loads((WS / "01_evidence/final_candidate_groups.json").read_text(encoding="utf-8"))
SEL = json.loads((WS / "01_evidence/selection_evidence.json").read_text(encoding="utf-8"))
BASE = json.loads((WS / "00_baseline/source_snapshot.json").read_text(encoding="utf-8"))
FV = json.loads((WS / "03_logs/final_verification.json").read_text(encoding="utf-8"))
PURGE = json.loads((WS / "03_logs/purge_receipt.json").read_text(encoding="utf-8"))
RECS = {r["record_id"]: r for r in BASE["records"]}
GROUPS = {g["group_id"]: g for g in FINALG["groups"]}
GRP_OF = FINALG["record_to_group"]
KEEP = {k["record_id"]: k for k in PLAN["keepers"]}
REM = {r["record_id"]: r for r in PLAN["removals"]}
DEFER = {i: d for d in PLAN["deferred"] for i in d["directory_ids"]}
SEL_BY_GID = {g["group_id"]: g for g in SEL["groups"]}
BATCH = PLAN["run_id"]
RUN = PLAN["run_id"]

# Basic statistical assertions before writing.
assert len(RECS) == 765 and len(KEEP) == 74 and len(REM) == 90 and len(DEFER) == 18
assert set(KEEP) | set(REM) | set(DEFER) == set(GRP_OF) and not (set(KEEP) & set(REM))
assert len(KEEP) + len(REM) + len(DEFER) == 182
assert len(set(GRP_OF) - set(KEEP) - set(REM) - set(DEFER)) == 0
assert sum(RECS[i]["file_count"] for i in REM) == 7053
assert sum(RECS[i]["total_bytes"] for i in REM) == 31654253877

# -------------------------- final decision ledger --------------------------
ledger_cols = ["record_id", "group_id", "identity_key", "identity_type", "original_directory_name", "original_path",
               "original_file_count", "original_total_bytes", "final_status", "current_directory_name", "batch_id",
               "action", "keeper_record_id", "reason", "verification_file", "timestamp", "pre_manifest"]
ledger = []
for rec in BASE["records"]:
    rid = rec["record_id"]; gid = GRP_OF.get(rid, "")
    g = GROUPS.get(gid)
    base = {"record_id": rid, "group_id": gid, "identity_key": g["identity_key"] if g else "",
            "identity_type": g["identity_type"] if g else "",
            "original_directory_name": rec["original_name"], "original_path": rec["original_path"],
            "original_file_count": rec["file_count"], "original_total_bytes": rec["total_bytes"],
            "timestamp": NOW, "batch_id": RUN}
    if rid in KEEP:
        k = KEEP[rid]; sel = SEL_BY_GID[gid]
        base.update({"final_status": "保留主目录（原名未改）", "current_directory_name": rec["original_name"],
                     "action": "KEEP", "keeper_record_id": rid,
                     "reason": f"保留件：{sel['basis']}",
                     "verification_file": "03_logs/final_verification.json",
                     "pre_manifest": f"01_manifests/manifest_{rid}.json"})
    elif rid in REM:
        r = REM[rid]; sel = SEL_BY_GID[gid]
        base.update({"final_status": "已由本批永久清理", "current_directory_name": "", "action": "QUARANTINE_THEN_PURGE",
                     "keeper_record_id": r["keeper_record_id"],
                     "reason": f"淘汰：{sel['basis']} 与保留件{r['keeper_record_id']}同属{gid}；详见 final_cleanup_removals.csv。",
                     "verification_file": "03_logs/purge_receipt.json",
                     "pre_manifest": f"01_manifests/manifest_{rid}.json"})
    elif rid in DEFER:
        d = DEFER[rid]; sel = SEL_BY_GID[gid]
        base.update({"final_status": "待用户确认，保留未处理", "current_directory_name": rec["original_name"],
                     "action": "DEFER_KEEP", "keeper_record_id": "",
                     "reason": f"待确认，保留未动：{sel['basis']}",
                     "verification_file": "03_logs/final_verification.json",
                     "pre_manifest": f"01_manifests/manifest_{rid}.json"})
    else:
        base.update({"final_status": "未列入范围/未命中候选，保留未动", "current_directory_name": rec["original_name"],
                     "action": "NONE", "keeper_record_id": "", "reason": "未命中同主编号/同图集候选证据，保持原样。",
                     "verification_file": "00_baseline/source_snapshot_final_20261225.json", "pre_manifest": ""})
    ledger.append(base)
with (WS / "04_reports" / "final_decision_ledger.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=ledger_cols); w.writeheader(); w.writerows(ledger)

# -------------------------- cleanup mapping table --------------------------
cols = ["group_id", "removed_record_id", "removed_original_name", "removed_file_count", "removed_total_bytes",
        "keeper_record_id", "keeper_original_name", "keeper_canonical_name", "identity_basis", "keeper_selection_reason",
        "removed_why", "pre_move_manifest", "post_move_verification", "deletion_receipt"]
clean = []
for r in PLAN["removals"]:
    gid = r["group"]; sel = SEL_BY_GID[gid]; g = GROUPS[gid]
    clean.append({"group_id": gid, "removed_record_id": r["record_id"], "removed_original_name": r["original_name"],
                  "removed_file_count": r["file_count"], "removed_total_bytes": r["total_bytes"],
                  "keeper_record_id": r["keeper_record_id"], "keeper_original_name": r["keeper_original_name"],
                  "keeper_canonical_name": r["keeper_original_name"],
                  "identity_basis": f"{g['identity_key']}；{g['final_relation_class']}",
                  "keeper_selection_reason": sel["basis"], "removed_why": r["reason"],
                  "pre_move_manifest": r["pre_manifest"], "post_move_verification": "03_logs/post_move_verification.json",
                  "deletion_receipt": f"03_logs/purge_receipt.json#{r['record_id']}"})
with (WS / "04_reports" / "final_cleanup_removals.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(clean)

keep_cols = ["group_id", "record_id", "original_name", "original_path", "file_count", "total_bytes", "identity_key",
             "relation_class", "selection_reason", "final_status", "verification_file"]
keeprows = []
for k in PLAN["keepers"]:
    gid = k["group"]; sel = SEL_BY_GID[gid]
    keeprows.append({"group_id": gid, "record_id": k["record_id"], "original_name": k["original_name"],
                     "original_path": k["original_path"], "file_count": k["file_count"], "total_bytes": k["total_bytes"],
                     "identity_key": k["identity_key"], "relation_class": GROUPS[gid]["final_relation_class"],
                     "selection_reason": sel["basis"], "final_status": "保留主目录（原名未改）",
                     "verification_file": "03_logs/final_verification.json"})
with (WS / "04_reports" / "final_keepers.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=keep_cols); w.writeheader(); w.writerows(keeprows)

with (WS / "04_reports" / "deferred_after_cleanup.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["group_id", "identity_key", "directory_ids", "original_names", "reason"]); w.writeheader()
    for d in PLAN["deferred"]:
        w.writerow({"group_id": d["group_id"], "identity_key": d["identity_key"],
                    "directory_ids": ";".join(d["directory_ids"]), "original_names": " || ".join(d["original_names"]),
                    "reason": d["reason"]})

stats = {
    "generated_at": NOW, "run_id": RUN, "source": PLAN["source"],
    "baseline": {"directories": 765, "files": 63495, "bytes": 356112243602},
    "final": {"directories": 675, "files": 56442, "bytes": 324457989725},
    "removed": {"directories": 90, "files": 7053, "bytes": 31654253877, "GiB": round(31654253877 / 2**30, 3)},
    "keepers": {"directories": 74, "files": 6021, "bytes": 40290033606, "GiB": round(40290033606 / 2**30, 3)},
    "deferred": {"groups": 9, "directories": 18, "files": 1527, "bytes": 7295739118},
    "non_candidates": {"directories": 583},
    "groups": {k: sum(1 for g in FINALG["groups"] if g["group_id"] in set(x["group_id"] for x in d))
               for k in []},
    "candidate_groups": 83, "decided_groups": 74,
    "decision_class_counts": dict(collections.Counter(SEL_BY_GID[g["group_id"]]["decision"] for g in FINALG["groups"])),
    "processed_relation_class_counts": dict(collections.Counter(GROUPS[k["group"]]["final_relation_class"] for k in PLAN["keepers"])),
    "deferred_group_ids": [d["group_id"] for d in PLAN["deferred"]],
    "all_final_verification_passed": FV["all_passed"],
    "notes": ["No renames were performed (allow_rename=false).", "Only quarantined copies were deleted.",
              "103 read-only attributes were cleared on excluded copies only; recorded in purge_receipt.json."],
}
(WS / "04_reports" / "final_summary.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(stats, ensure_ascii=False, indent=1))
