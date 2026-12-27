# -*- coding: utf-8 -*-
"""Cheap scan for missed duplicates: sample up to 4 images from every record
not already fully dHash-probed, then look for cross-record near matches.

Sampling is only a screening signal.  A hit must be followed up with full evidence.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
WS = Path(__file__).resolve().parent.parent
SNAP = json.loads((WS / "00_baseline/source_snapshot.json").read_text(encoding="utf-8"))
BY_ID = {r["record_id"]: r for r in SNAP["records"]}
ALL_IDS = [r["record_id"] for r in SNAP["records"]]
full_ids = set(json.loads((WS / "01_evidence/candidate_record_ids.json").read_text(encoding="utf-8")))
full_ids |= set(json.loads((WS / "01_evidence/focus_extra_ids.json").read_text(encoding="utf-8")))
remaining = [rid for rid in ALL_IDS if rid not in full_ids]
print("remaining records", len(remaining))

meta = defaultdict(list)
for line in (WS / "01_evidence/all_files_metadata.jsonl").open(encoding="utf-8"):
    o = json.loads(line)
    if o["record_id"] in remaining:
        meta[o["record_id"]].append(o)

OUT = WS / "01_evidence/dhash_sampled_remaining.csv"


def dhash_from_img(im):
    g = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = g.tobytes()
    bits = 0
    for y in range(8):
        row = y * 9
        for x in range(8):
            bits = (bits << 1) | (1 if px[row + x] > px[row + x + 1] else 0)
    return bits


t0 = time.time()
rows = []
errors = []
for seq, rid in enumerate(remaining, 1):
    jpgs = sorted([o for o in meta[rid]
                   if not os.path.basename(o["relative_path"]).startswith("._")
                   and os.path.splitext(o["relative_path"])[1].lower() in (".jpg", ".jpeg")],
                  key=lambda o: o["relative_path"])
    n = len(jpgs)
    if n == 0:
        continue
    if n <= 6:
        idxs = list(range(n))
    else:
        idxs = sorted(set([0, round((n - 1) / 3), round(2 * (n - 1) / 3), n - 1]))
    top = BY_ID[rid]["original_path"]
    for ix in idxs:
        o = jpgs[ix]
        p = os.path.join(top, o["relative_path"])
        try:
            with Image.open(p) as im:
                im.draft("L", (64, 64))
                h = dhash_from_img(im)
            rows.append({"record_id": rid, "relative_path": o["relative_path"], "index": ix, "n_jpg": n, "dhash64": f"{h:016x}"})
        except Exception as exc:
            errors.append({"record_id": rid, "relative_path": o["relative_path"], "error": repr(exc)})
    if seq % 50 == 0 or seq == len(remaining):
        print(f"[{seq}/{len(remaining)}] rows={len(rows)} elapsed={round(time.time()-t0,1)}s errors={len(errors)}", flush=True)

with OUT.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["record_id", "relative_path", "index", "n_jpg", "dhash64"])
    w.writeheader(); w.writerows(rows)


def load(path):
    d = defaultdict(list)
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            d[row["record_id"]].append(int(row["dhash64"], 16))
    return {k: np.array(v, dtype=np.uint64) for k, v in d.items()}


fullh = load(WS / "01_evidence/dhash_candidate.csv")
fullh.update(load(WS / "01_evidence/dhash_focus_extra.csv"))
samph = load(OUT)
print("full records", len(fullh), "sampled records", len(samph))

hits = []
for a, arr_a in samph.items():
    for b, arr_b in fullh.items():
        if a == b: continue
        d = np.bitwise_count(arr_a[:, None] ^ arr_b[None, :])
        m = d.min(axis=1)
        near = int((m <= 6).sum())
        if near >= 2 or (near >= 1 and len(arr_a) == 1):
            hits.append({"a": a, "b": b, "a_sampled": len(arr_a), "a_near": near, "b_full": len(arr_b)})
print("sampled-vs-full hits", len(hits))
for h in sorted(hits, key=lambda x: -x["a_near"]):
    print(h, BY_ID[h["a"]]["original_name"][:60], "||", BY_ID[h["b"]]["original_name"][:60])

# sampled-vs-sampled
ids = list(samph)
for i, a in enumerate(ids):
    for b in ids[i + 1:]:
        aa, bb = samph[a], samph[b]
        if len(aa) == 0 or len(bb) == 0: continue
        d = np.bitwise_count(aa[:, None] ^ bb[None, :])
        near = int((d.min(axis=1) <= 6).sum())
        if near >= max(2, len(aa) // 2):
            print("SAMPLED-VS-SAMPLED", a, b, near, len(aa), len(bb),
                  BY_ID[a]["original_name"][:50], "||", BY_ID[b]["original_name"][:50])

(WS / "01_evidence/sample_scan_hits.json").write_text(json.dumps({
    "note": "sample-only screen; not proof; follow up needed",
    "remaining_probed": len(remaining), "rows": len(rows), "errors": errors,
    "sampled_vs_full_hits": hits,
}, ensure_ascii=False, indent=1), encoding="utf-8")
print("done", round(time.time() - t0, 1))
