# -*- coding: utf-8 -*-
"""Merge the name-based W2 groups with W3 content-evidence discoveries into
the final candidate-group table (still read-only analysis; no source change)."""
from __future__ import annotations

import collections
import csv
import json
import os
from pathlib import Path

import numpy as np

WS = Path(__file__).resolve().parent.parent
SNAP = json.loads((WS / "00_baseline/source_snapshot.json").read_text(encoding="utf-8"))
RECS = {r["record_id"]: r for r in SNAP["records"]}
orig = json.loads((WS / "01_evidence/candidate_groups.json").read_text(encoding="utf-8"))
groups = [dict(g) for g in orig["groups"]]
bykey = {g["identity_key"]: g for g in groups}


def ids_of(g):
    return [x for x in g["directory_ids"].split(";") if x]


def add_to(key, rid):
    g = bykey[key]
    if rid not in ids_of(g):
        g["directory_ids"] = ";".join(sorted(ids_of(g) + [rid]))


def replace_group(key, newkey, ids, family, number, reason):
    g = bykey.pop(key)
    g.update({"identity_key": newkey, "identity_family": family, "identity_number": str(number),
              "directory_ids": ";".join(sorted(ids)), "initial_reason": reason})
    bykey[newkey] = g


# W3 content-evidence corrections / additions (all based on dHash probes).
add_to("XIAOYU:1227", "0754")   # 内购无水印 1227 <- 0669/0682
add_to("XIAOYU:1233", "0756")   # 内购 VOL.1233 <- 0671/0684
replace_group("NeigouVol:1184", "XIAOYU:1184", ["0002", "0660", "0755"], "XIAOYU", 1184,
              "语画界 Vol.1184 / 内购扩展版：内容 dHash 证实同图集")
add_to("XIAOYU:1227", "0754")

new_groups_raw = [
    ("XiuRen:1743", "XiuRen", "1743", ["0066", "0727"], "同编号1743；0066 与 [秀人网]美媛馆 Vol.1743 内容 dHash 匹配"),
    ("XiuRen:7934", "XiuRen", "7934", ["0258", "0762"], "0762（无主编号名）的抽样命中 0258，全量 dHash 证实为其65张子集"),
    ("XiuRen:9984", "XiuRen", "9984", ["0304", "0732"], "0732（无主编号名）的抽样命中 0304，全量 dHash 证实同图集"),
    ("TITLE:黑色OL", "TITLE", "黑色OL", ["0316", "0731"], "两目录同题 黑色OL、同131张照片；全量 dHash 100%互覆盖"),
    ("XIAOYU:1220", "XIAOYU", "1220", ["0667", "0751"], "内购无水印1220 与 [XIAOYU]2024.03.15 VOL.1220 全量 dHash 证实同图集"),
    ("TITLE:顾欣欣2015.11.12", "TITLE", "顾欣欣2015.11.12", ["0757", "0760"], "0757 无圣光-1 与 0760 顾欣欣双模2015.11.12 全量 dHash 近全互覆盖"),
    ("TITLE:顾欣欣2015.07.25", "TITLE", "顾欣欣2015.07.25", ["0758", "0761"], "0758 无圣光-2 与 0761 顾欣欣2015.07.25 全量 dHash 近全互覆盖"),
]
next_gid = max(int(g["group_id"].split("G")[1]) for g in groups) + 1
for key, fam, num, ids, reason in new_groups_raw:
    gid = f"YCC-G{next_gid:03d}"; next_gid += 1
    g = {"group_id": gid, "identity_key": key, "identity_family": fam, "identity_number": num,
         "identity_type": "内容证据补充候选（非纯名称分组）", "directory_ids": ";".join(sorted(ids)),
         "original_names": "", "initial_reason": reason, "status": "同标识异版候选（待用户确认）",
         "record_count": 0, "file_counts": "", "total_bytes": "", "media_counts": "", "media_bytes": "",
         "media_size_multiset_identical": False, "evidence_file": "01_evidence/final_candidate_groups.csv"}
    groups.append(g); bykey[key] = g

# Load dHash for all full-probed records (original candidates + focus extras + followup).
def load_dh(path):
    d = collections.defaultdict(list)
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            d[row["record_id"]].append(int(row["dhash64"], 16))
    return d

DH = collections.defaultdict(list)
for fn in ["dhash_candidate.csv", "dhash_focus_extra.csv", "dhash_followup_0258_0304.csv"]:
    for k, v in load_dh(WS / "01_evidence" / fn).items():
        DH[k].extend(v)
# dHash source files are distinct record sets; assert one source per id (no concatenation of duplicate runs)
# Only 0386 is fully probed but not in a final group.
M = {}
for g in groups:
    for rid in ids_of(g):
        m = json.loads((WS / "01_manifests" / f"manifest_{rid}.json").read_text(encoding="utf-8"))
        M[rid] = m


def kind(rel):
    b = os.path.basename(rel); ext = os.path.splitext(b)[1].lower()
    if b.startswith("._"): return "appledouble"
    if ext in (".jpg", ".jpeg"): return "image"
    if ext in (".mp4", ".mov"): return "video"
    if ext == ".png": return "png"
    if ext in (".txt", ".url"): return "promo"
    return "cache"


def media_files(m):
    return [f for f in m["files"] if kind(f["relative_path"]) in ("image", "video")]


DHPY = {k: np.array(v, dtype=np.uint64) for k, v in DH.items()}
pair_cache = {}


def cov(a, b):
    k = (a, b)
    if k in pair_cache: return pair_cache[k]
    x = DHPY[a][:, None] ^ DHPY[b][None, :]
    d = np.bitwise_count(x)
    m = d.min(axis=1)
    r = int((m <= 6).sum()) / len(m)
    pair_cache[k] = r
    return r


# Fill record-level and group-level fields.
row_out = []
for g in groups:
    ids = sorted(ids_of(g))
    ms = [M[i] for i in ids]
    g["directory_ids"] = ";".join(ids)
    g["original_names"] = " || ".join(RECS[i]["original_name"] for i in ids)
    g["record_count"] = len(ids)
    g["file_counts"] = ";".join(str(RECS[i]["file_count"]) for i in ids)
    g["total_bytes"] = ";".join(str(RECS[i]["total_bytes"]) for i in ids)
    g["media_counts"] = ";".join(str(len(media_files(m))) for m in ms)
    g["media_bytes"] = ";".join(str(sum(f["size_bytes"] for f in media_files(m))) for m in ms)
    g["media_size_multiset_identical"] = len({tuple(sorted(f["sha256"] for f in media_files(m))) for m in ms}) == 1
    raw_sig = {tuple(sorted((f["relative_path"], f["sha256"]) for f in m["files"])) for m in ms}
    raw_exact = len(raw_sig) == 1
    sha_eq = len({tuple(sorted(f["sha256"] for f in media_files(m))) for m in ms}) == 1
    c = {(a, b): cov(a, b) for a in ids for b in ids if a != b}
    allfull = all(v >= 0.95 for v in c.values())
    anyzero = any(v == 0 for v in c.values())
    cover_ids = [i for i in ids if all(c[(j, i)] >= 0.95 for j in ids if j != i)]
    if raw_exact: cls = "整目录逐字节完全相同"
    elif sha_eq: cls = "有效媒体SHA-256多重集完全相同（文件名不同）"
    elif allfull: cls = "同图集候选（dHash近邻全互覆盖，编码/画质不同，非字节相同）"
    elif anyzero: cls = "同号但内容不匹配（疑似编号错位，待核实）"
    elif cover_ids: cls = "单向覆盖候选（某版包含其他版全部照片并更多）"
    else: cls = "部分覆盖（待核实）"
    g["final_relation_class"] = cls
    g["dhash_superset_candidates"] = ";".join(cover_ids)
    g["unique_photo_counts"] = ";".join(str(len(set(DH[i]))) for i in ids)
    g["snapshot_edit"] = "W3 content evidence"
    # overwrite outdated statuses in records, mark evidence pointer
    g["status"] = "W3证据完成；待用户确认口径"
    g["evidence_file"] = "01_evidence/final_candidate_groups.csv"
    row_out.append({
        "group_id": g["group_id"], "identity_key": g["identity_key"], "identity_family": g["identity_family"],
        "identity_number": g["identity_number"], "directory_ids": g["directory_ids"],
        "original_names": g["original_names"], "initial_reason": g["initial_reason"],
        "final_relation_class": cls, "record_count": g["record_count"], "file_counts": g["file_counts"],
        "total_bytes": g["total_bytes"], "media_counts": g["media_counts"], "media_bytes": g["media_bytes"],
        "unique_photo_counts": g["unique_photo_counts"], "dhash_superset_candidates": g["dhash_superset_candidates"],
        "media_sha256_multiset_equal": sha_eq, "raw_full_manifest_equal": raw_exact,
        "evidence_file": "01_evidence/final_candidate_groups.csv",
    })

with (WS / "01_evidence/final_candidate_groups.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(row_out[0].keys())); w.writeheader(); w.writerows(row_out)

# record-level evidence table for all final members
rec_rows = []
for g in groups:
    for rid in ids_of(g):
        m = M[rid]; rcd = RECS[rid]
        kc = collections.Counter(kind(f["relative_path"]) for f in m["files"])
        media = media_files(m)
        rec_rows.append({
            "group_id": g["group_id"], "record_id": rid, "identity_key": g["identity_key"],
            "original_name": rcd["original_name"], "file_count": rcd["file_count"], "total_bytes": rcd["total_bytes"],
            "image_count": kc["image"], "video_count": kc["video"], "png_count": kc["png"], "promo_count": kc["promo"],
            "cache_count": kc["cache"], "appledouble_count": kc["appledouble"],
            "media_count": len(media), "media_bytes": sum(f["size_bytes"] for f in media),
            "unique_media_sha256": len(set(f["sha256"] for f in media)),
            "unique_dhash64": len(set(DH[rid])),
            "within_dir_extra_duplicate_files": len(media) - len(set(f["sha256"] for f in media)),
        })
with (WS / "01_evidence/final_record_evidence.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rec_rows[0].keys())); w.writeheader(); w.writerows(rec_rows)

final_json = {"schema": "yangchenchen-final-candidate-groups-v1", "groups": groups,
              "record_to_group": {rid: g["group_id"] for g in groups for rid in ids_of(g)}}
(WS / "01_evidence/final_candidate_groups.json").write_text(json.dumps(final_json, ensure_ascii=False, indent=1), encoding="utf-8")
(WS / "01_evidence/final_candidate_record_ids.json").write_text(json.dumps(sorted(final_json["record_to_group"]), ensure_ascii=False), encoding="utf-8")

allids = final_json["record_to_group"]
tot_bytes = sum(RECS[i]["total_bytes"] for i in allids)
print("FINAL candidate groups", len(groups), "records", len(allids), "bytes", tot_bytes, "GiB", round(tot_bytes / 2**30, 3))
print("classes", dict(collections.Counter(r["final_relation_class"] for r in row_out)))
print("families", dict(collections.Counter(g["identity_family"] for g in groups)))
print("members of extended/new groups:")
for g in groups:
    if g["group_id"] in ("YCC-G058", "YCC-G060", "YCC-G076") or g["group_id"] >= "YCC-G077":
        print(g["group_id"], g["identity_key"], g["directory_ids"], g["final_relation_class"], "cover", g["dhash_superset_candidates"])
