# -*- coding: utf-8 -*-
"""W3: summarize content evidence for candidate groups.

Inputs: frozen manifests, image header probe, dHash coverage.  Outputs:
  01_evidence/relation_summary.csv
  01_evidence/record_evidence.csv
  01_evidence/cross_group_dhash_matches.csv
  01_evidence/relation_summary.json
No source files are touched.
"""
from __future__ import annotations

import collections
import csv
import json
import os
from pathlib import Path

WS = Path(__file__).resolve().parent.parent
SNAP = json.loads((WS / "00_baseline/source_snapshot.json").read_text(encoding="utf-8"))
RECS = {r["record_id"]: r for r in SNAP["records"]}
CG = json.loads((WS / "01_evidence/candidate_groups.json").read_text(encoding="utf-8"))
GROUPS = CG["groups"]
PAIRS = json.loads((WS / "01_evidence/dhash_pair_coverage.json").read_text(encoding="utf-8"))["pairs"]
DIMS = json.loads((WS / "01_evidence/image_dimensions_candidate.json").read_text(encoding="utf-8"))["records"]

DHP = WS / "01_evidence/dhash_candidate.csv"
dh_rows = collections.defaultdict(list)
with DHP.open(encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        dh_rows[row["record_id"]].append(row["dhash64"])

MAN = {}
for p in (WS / "01_manifests").glob("manifest_[0-9][0-9][0-9][0-9].json"):
    m = json.loads(p.read_text(encoding="utf-8"))
    MAN[m["record_id"]] = m


def kind(rel):
    b = os.path.basename(rel)
    ext = os.path.splitext(b)[1].lower()
    if b.startswith("._"):
        return "appledouble"
    if ext in (".jpg", ".jpeg"):
        return "image"
    if ext in (".mp4", ".mov"):
        return "video"
    if ext == ".png":
        return "png_logo"
    if ext in (".txt", ".url"):
        return "promo"
    if ext == ".db" or b.lower() in ("thumbs.db", "desktop.ini"):
        return "cache"
    return "other"


# record-level evidence
record_rows = {}
for g in GROUPS:
    for rid in g["directory_ids"].split(";"):
        m = MAN[rid]; r = RECS[rid]
        kc = collections.Counter(kind(f["relative_path"]) for f in m["files"])
        media = [f for f in m["files"] if kind(f["relative_path"]) in ("image", "video")]
        hashes = [f["sha256"] for f in media]
        hc = collections.Counter(hashes)
        a = DIMS[rid]
        top_dims = "; ".join(f"{k}x{v}" for k, v in list(a["dimension_counts"].items())[:6])
        record_rows[rid] = {
            "group_id": g["group_id"], "record_id": rid, "identity_key": g["identity_key"],
            "original_name": r["original_name"], "file_count": r["file_count"], "total_bytes": r["total_bytes"],
            "image_files": kc["image"], "video_files": kc["video"], "png_logo_files": kc["png_logo"],
            "promo_files": kc["promo"], "cache_files": kc["cache"], "appledouble_files": kc["appledouble"],
            "media_files": len(media), "media_bytes": sum(f["size_bytes"] for f in media),
            "unique_media_sha256": len(hc), "within_dir_extra_duplicate_files": len(media) - len(hc),
            "unique_dhash64": len(set(dh_rows[rid])),
            "dims_top": top_dims, "distinct_dimensions": a["distinct_dimensions"],
            "mean_quant_luma": a["mean_quant_luma"], "mean_bpp": a["mean_bpp"],
            "image_probe_count": a["images_probed"], "image_probe_errors": len(a["errors"]),
        }

with (WS / "01_evidence/record_evidence.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(next(iter(record_rows.values())).keys()))
    w.writeheader(); w.writerows(record_rows.values())

# group-level relation summary
pair_by_group = collections.defaultdict(dict)
for p in PAIRS:
    pair_by_group[p["group_id"]][(p["a"], p["b"])] = p


def coverage(pg, a, b):
    if (a, b) in pg:
        p = pg[(a, b)]
        return p["a_to_b"]["near_le6"] / p["a_count"]
    if (b, a) in pg:
        p = pg[(b, a)]
        return p["b_to_a"]["near_le6"] / p["b_count"]
    return None


group_rows = []
for g in GROUPS:
    ids = g["directory_ids"].split(";")
    pg = pair_by_group[g["group_id"]]
    cov = {(i, j): coverage(pg, i, j) for i in ids for j in ids if i != j}
    raw_sig = {tuple(sorted((f["relative_path"], f["sha256"]) for f in MAN[rid]["files"])) for rid in ids}
    raw_exact = len(raw_sig) == 1
    media_sig = {tuple(sorted(f["sha256"] for f in MAN[rid]["files"] if kind(f["relative_path"]) in ("image", "video"))) for rid in ids}
    media_sha_equal = len(media_sig) == 1
    allfull = all(v is not None and v >= 0.95 for v in cov.values())
    anyzero = any(v == 0 for v in cov.values())
    cover_ids = [i for i in ids if all(cov[(j, i)] is not None and cov[(j, i)] >= 0.95 for j in ids if j != i)]
    if raw_exact: classification = "整目录逐字节完全相同"
    elif media_sha_equal: classification = "有效媒体SHA-256多重集完全相同（文件名不同）"
    elif allfull: classification = "同图集候选（dHash近邻全互覆盖，编码/画质不同，非字节相同）"
    elif anyzero: classification = "同号但内容不匹配（疑似编号错位，待核实）"
    elif cover_ids: classification = "单向覆盖候选（某版包含其他版全部照片并更多）"
    else: classification = "部分覆盖（待核实）"
    group_rows.append({
        "group_id": g["group_id"], "identity_key": g["identity_key"], "directory_ids": g["directory_ids"],
        "original_names": g["original_names"], "classification": classification,
        "raw_full_manifest_equal": raw_exact, "media_sha256_multiset_equal": media_sha_equal,
        "dhash_all_directions_ge95pct": allfull, "dhash_any_zero_direction": anyzero,
        "dhash_superset_candidates": ";".join(cover_ids),
        "unique_photo_counts": ";".join(str(record_rows[i]["unique_dhash64"]) for i in ids),
        "image_counts": ";".join(str(record_rows[i]["image_files"]) for i in ids),
        "video_counts": ";".join(str(record_rows[i]["video_files"]) for i in ids),
        "total_bytes": ";".join(str(RECS[i]["total_bytes"]) for i in ids),
    })

with (WS / "01_evidence/relation_summary.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(group_rows[0].keys()))
    w.writeheader(); w.writerows(group_rows)

(WS / "01_evidence/relation_summary.json").write_text(json.dumps({
    "schema": "yangchenchen-relation-summary-v1",
    "note": "dHash is a similarity proxy (64-bit dHash, nearest Hamming distance <=6); it is not byte equality and not semantic viewing.",
    "classification_counts": dict(collections.Counter(x["classification"] for x in group_rows)),
    "group_rows": group_rows,
}, ensure_ascii=False, indent=1), encoding="utf-8")

# Also add classification and status flags to the original candidate_groups.csv by an enriched copy.
enr = []
for g, s in zip(GROUPS, group_rows):
    row = dict(g); row["w3_relation_classification"] = s["classification"]; row["evidence_file"] = "01_evidence/relation_summary.csv"
    enr.append(row)
with (WS / "01_evidence/candidate_groups_enriched.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(enr[0].keys())); w.writeheader(); w.writerows(enr)

# Cross-group dHash matches - produced from the complete candidate image dHash set.
try:
    import numpy as np
    arr = {k: np.array([int(x, 16) for x in v], dtype=np.uint64) for k, v in dh_rows.items()}
    rec_group = CG["record_to_group"]
    matches = []
    for a in arr:
        for b in arr:
            if a == b: continue
            x = arr[a][:, None] ^ arr[b][None, :]
            d = np.bitwise_count(x)
            m = d.min(axis=1)
            near = int((m <= 6).sum())
            if near >= 5 and near / len(m) >= 0.25 and rec_group.get(a) != rec_group.get(b):
                # reverse direction score
                m2 = d.min(axis=0)
                rev = int((m2 <= 6).sum())
                matches.append({"a": a, "a_group": rec_group.get(a, "UNGROUPED"), "b": b,
                                "b_group": rec_group.get(b, "UNGROUPED"),
                                "a_total": len(m), "a_near_le6_to_b": near,
                                "b_total": arr[b].size, "b_near_le6_to_a": rev,
                                "a_to_b_fraction": round(near / len(m), 4),
                                "b_to_a_fraction": round(rev / int(arr[b].size), 4),
                                "median_distance": float(np.median(m))})
    # collapse symmetric duplicates to one row per unordered pair but keep both directional counts
    seen = set(); uniq = []
    for x in matches:
        k = tuple(sorted((x["a"], x["b"])))
        if k in seen: continue
        seen.add(k); uniq.append(x)
    with (WS / "01_evidence/cross_group_dhash_matches.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(uniq[0].keys())); w.writeheader(); w.writerows(uniq)
    print("cross-group matches", len(uniq))
    for x in uniq: print(x)
except Exception as e:
    print("cross group step error", repr(e))

print("classification counts", dict(collections.Counter(x["classification"] for x in group_rows)))
print("wrote relation_summary.csv / record_evidence.csv / candidate_groups_enriched.csv")
