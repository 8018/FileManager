# -*- coding: utf-8 -*-
"""W2 name-based candidate discovery for 杨晨晨.

Naming conventions in this library differ from other libraries.  The parser
below only proposes candidate groups from the folder name; it never proves
identity or duplicate content.  Content evidence is built separately.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
WS = Path(__file__).resolve().parent.parent
SNAP = json.loads((WS / "00_baseline" / "source_snapshot.json").read_text(encoding="utf-8"))
RECS = SNAP["records"]
BY_ID = {r["record_id"]: r for r in RECS}

FILES = defaultdict(list)
for line in (WS / "01_evidence" / "all_files_metadata.jsonl").open(encoding="utf-8"):
    o = json.loads(line)
    FILES[o["record_id"]].append(o)


def is_media(rel_path: str) -> bool:
    b = os.path.basename(rel_path)
    if b.startswith("._"):
        return False
    return os.path.splitext(b)[1].lower() in (".jpg", ".jpeg", ".png", ".mp4", ".mov")


def family(rec: dict) -> str:
    n = rec["original_name"]
    low = n.lower()
    if "内购无水印" in n:
        return "XIUREN_NG"
    if "内购" in n:
        return "NEIGOU_VOL"
    if "美媛馆" in n:
        return "MEIYUAN"
    if any(x in low for x in ("xiaoyu", "xiao yu")) or "语画界" in n or "画语界" in n:
        return "XIAOYU"
    if "imiss" in low or "爱蜜社" in n:
        return "IMISS"
    if "mistar" in low or "魅妍社" in n:
        return "MISTAR"
    if "candy" in low or "网红馆" in n:
        return "CANDY"
    if "leyuan" in low or "星乐园" in n:
        return "LEYUAN"
    if ("秀人网" in n or "xiuren" in low or "xr20" in low
            or re.search(r"^\d{4}\.\d{2}\.\d{2}\s+(?:No|NO)\.\s*\d+", n)
            or re.search(r"^No\.\s*\d+", n, re.I)):
        return "XIUREN"
    return "OTHER"


def main_id(rec: dict, fam: str | None = None):
    n = rec["original_name"]
    fam = fam or family(rec)
    if fam == "XIUREN_NG":
        m = re.search(r"内购无水印\s+(\d{3,5})", n)
        return int(m.group(1)) if m else None
    if fam == "NEIGOU_VOL":
        m = re.search(r"(?i)VOL\.?\s*(\d+)", n)
        return int(m.group(1)) if m else None
    if fam in ("XIAOYU", "IMISS", "MISTAR", "CANDY", "LEYUAN", "MEIYUAN"):
        m = re.search(r"(?i)VOL\.?\s*0*(\d+)", n)
        return int(m.group(1)) if m else None
    if fam == "XIUREN":
        m = re.search(r"(?i)N0+(\d{3,5})", n)
        if m:
            return int(m.group(1))
        m = re.search(r"(?i)\bNO\.?\s*(\d+)", n)
        return int(m.group(1)) if m else None
    return None


rows = []
for rec in RECS:
    fam = family(rec)
    mid = main_id(rec, fam)
    rec["_family"] = fam
    rec["_main_id"] = mid
    rows.append(rec)

# Same-namespace candidate keys.  内购无水印 <id> uses the XiuRen issue number
# range and is grouped provisionally with XiuRen for candidate review only.
group_key_to_records = defaultdict(list)
for rec in RECS:
    fam, mid = rec["_family"], rec["_main_id"]
    if mid is None:
        continue
    if fam in ("XIUREN", "XIUREN_NG"):
        key = ("XiuRen", str(mid))
    elif fam == "NEIGOU_VOL":
        key = ("NeigouVol", str(mid))
    elif fam == "MEIYUAN":
        key = ("Meiyuan", str(mid))
    else:
        key = (fam, str(mid))
    group_key_to_records[key].append(rec)

multi = {k: v for k, v in group_key_to_records.items() if len(v) > 1}
# Stable group ids: order families and numeric ids.
FAM_ORDER = {"XiuRen": 0, "Xiaoyu": 1, "IMISS": 2, "MISTAR": 3, "CANDY": 4,
             "NeigouVol": 5, "Meiyuan": 6, "LEYUAN": 7}
def sort_key(item):
    k = item[0]
    fam = {"XIAOYU": "Xiaoyu"}.get(k[0], k[0])
    return (FAM_ORDER.get(fam, 99), int(k[1]) if k[1].isdigit() else 0)
ordered = sorted(multi.items(), key=sort_key)

def media(rec):
    return [o for o in FILES[rec["record_id"]] if is_media(o["relative_path"])]


def media_size_sig(rec):
    return tuple(sorted(o["size_bytes"] for o in media(rec)))


def common_prefix(a: str, b: str) -> str:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return a[:n]


out_groups = []
by_record_group = {}
for i, (k, recs) in enumerate(ordered, 1):
    gid = f"YCC-G{i:03d}"
    # sort records by record_id for deterministic display
    recs = sorted(recs, key=lambda r: r["record_id"])
    media_sigs = {media_size_sig(r) for r in recs}
    same_size_multiset = len(media_sigs) == 1
    # initial reason: list common name tokens (short name-level basis only)
    family_display = k[0]
    if family_display == "XiuRen":
        anchor = f"秀人网主编号 {k[1]}"
        if any(r["_family"] == "XIUREN_NG" for r in recs):
            anchor += "；含『内购无水印』同名期号（候选，不当作已确认同版）"
    elif family_display == "NeigouVol":
        anchor = f"内购 VOL.{k[1]}"
    elif family_display == "Xiaoyu":
        anchor = f"语画界 Vol.{k[1]}"
    elif family_display == "IMISS":
        anchor = f"爱蜜社 Vol.{k[1]}"
    elif family_display == "MISTAR":
        anchor = f"魅妍社 Vol.{k[1]}"
    elif family_display == "CANDY":
        anchor = f"CANDY Vol.{k[1]}"
    elif family_display == "Meiyuan":
        anchor = f"美媛馆（含秀人网副牌）Vol.{k[1]}"
    else:
        anchor = f"{family_display} {k[1]}"
    status = "同标识异版候选（待逐字节核验）"
    if same_size_multiset:
        status = "高可信重复线索（媒体size多重集一致；待哈希核验）"
    g = {
        "group_id": gid,
        "identity_key": f"{k[0]}:{k[1]}",
        "identity_family": k[0],
        "identity_number": k[1],
        "identity_type": "同系列主编号（名称候选）" + ("；含内购无水印同号" if any(r["_family"] == "XIUREN_NG" for r in recs) else ""),
        "directory_ids": ";".join(r["record_id"] for r in recs),
        "original_names": " || ".join(r["original_name"] for r in recs),
        "initial_reason": anchor,
        "status": status,
        "record_count": len(recs),
        "file_counts": ";".join(str(r["file_count"]) for r in recs),
        "total_bytes": ";".join(str(r["total_bytes"]) for r in recs),
        "media_counts": ";".join(str(len(media(r))) for r in recs),
        "media_bytes": ";".join(str(sum(o["size_bytes"] for o in media(r))) for r in recs),
        "media_size_multiset_identical": same_size_multiset,
        "evidence_file": "待 W3 生成",
    }
    out_groups.append(g)
    for r in recs:
        by_record_group[r["record_id"]] = gid

# Cross-namespace numeric collisions (names only) - documented as NOT auto candidates.
cross = defaultdict(set)
for rec in RECS:
    if rec["_main_id"] is not None:
        fam = rec["_family"]
        ff = "XiuRen" if fam in ("XIUREN", "XIUREN_NG") else fam
        cross[rec["_main_id"]].add(ff)
cross_rows = []
for num, fams in sorted(cross.items()):
    if len(fams) > 1:
        members = [(r["record_id"], r["_family"], r["original_name"]) for r in RECS if r["_main_id"] == num]
        cross_rows.append({"number": num, "families": ";".join(sorted(fams)),
                           "members": " || ".join(f"{a}[{b}]{c}" for a, b, c in members)})

with (WS / "01_evidence" / "candidate_groups.csv").open("w", encoding="utf-8-sig", newline="") as f:
    cols = ["group_id", "identity_key", "identity_family", "identity_number", "identity_type",
            "directory_ids", "original_names", "initial_reason", "status", "record_count",
            "file_counts", "total_bytes", "media_counts", "media_bytes",
            "media_size_multiset_identical", "evidence_file"]
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    for g in out_groups:
        w.writerow(g)

with (WS / "01_evidence" / "candidate_groups.json").open("w", encoding="utf-8") as f:
    json.dump({"schema": "yangchenchen-candidate-groups-v1", "groups": out_groups,
               "record_to_group": by_record_group}, f, ensure_ascii=False, indent=1)

with (WS / "01_evidence" / "cross_namespace_numeric_collisions.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["number", "families", "members"])
    w.writeheader()
    w.writerows(cross_rows)

# classification summary
fam_counts = Counter(r["_family"] for r in RECS)
print("family counts", dict(fam_counts))
print("candidate groups", len(out_groups), "records", sum(len(v) for _, v in ordered))
print("groups by family", Counter(g["identity_family"] for g in out_groups))
print("same media-size-multiset groups:", sum(g["media_size_multiset_identical"] for g in out_groups))
print("cross-namespace numeric collisions:", len(cross_rows))
print("candidate bytes approx:", sum(r["total_bytes"] for _, v in ordered for r in v) / 2**30, "GiB")
print("candidate records lacking media:", [r["record_id"] for _, v in ordered for r in v if not media(r)])
# write candidate record ids list for hashing step
with (WS / "01_evidence" / "candidate_record_ids.json").open("w", encoding="utf-8") as f:
    json.dump(sorted(by_record_group), f, ensure_ascii=False)
