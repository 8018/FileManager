# -*- coding: utf-8 -*-
"""Lightweight content-based candidate discovery: up to 4 large raster images
per top-level folder, 64-bit dHash.  Sampling is a screening clue only.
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
BY = {r["record_id"]: r for r in SNAP["records"]}
meta = defaultdict(list)
for line in (WS / "01_evidence/all_files_metadata.jsonl").open(encoding="utf-8"):
    o = json.loads(line); meta[o["record_id"]].append(o)


def dhash(im):
    g = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = g.tobytes(); bits = 0
    for y in range(8):
        row = y * 9
        for x in range(8):
            bits = (bits << 1) | (1 if px[row + x] > px[row + x + 1] else 0)
    return bits


t0 = time.time(); rows = []; errors = []
for seq, rid in enumerate(BY, 1):
    imgs = sorted([o for o in meta[rid]
                   if not os.path.basename(o["relative_path"]).startswith("._")
                   and os.path.splitext(o["relative_path"])[1].lower() in (".jpg", ".jpeg", ".png")
                   and o["size_bytes"] >= 50_000],
                  key=lambda o: o["relative_path"])
    n = len(imgs)
    if n == 0:
        print("NO_RASTER", rid); continue
    idxs = list(range(n)) if n <= 5 else sorted(set([0, round((n - 1) / 3), round(2 * (n - 1) / 3), n - 1]))
    top = BY[rid]["original_path"]
    for ix in idxs:
        o = imgs[ix]; p = os.path.join(top, o["relative_path"])
        try:
            with Image.open(p) as im:
                im.draft("L", (64, 64)) if im.format == "JPEG" else None
                h = dhash(im)
            rows.append({"record_id": rid, "relative_path": o["relative_path"], "idx": ix, "n": n, "dhash64": f"{h:016x}"})
        except Exception as e:
            errors.append({"record_id": rid, "rel": o["relative_path"], "err": repr(e)})
    if seq % 50 == 0 or seq == len(BY):
        print(f"[{seq}/{len(BY)}] rows={len(rows)} elapsed={round(time.time()-t0,1)}s errors={len(errors)}", flush=True)

OUT = WS / "01_evidence/dhash_sample_all.csv"
with OUT.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["record_id", "relative_path", "idx", "n", "dhash64"]); w.writeheader(); w.writerows(rows)

# pair similarity from sampled hashes
by = defaultdict(list)
for r in rows: by[r["record_id"]].append(int(r["dhash64"], 16))
arr = {k: np.array(v, dtype=np.uint64) for k, v in by.items()}
hits = []
for i, a in enumerate(arr):
    for b in list(arr)[i+1:]:
        aa, bb = arr[a], arr[b]
        d = np.bitwise_count(aa[:, None] ^ bb[None, :])
        near = int((d.min(axis=1) <= 6).sum()); rev = int((d.min(axis=0) <= 6).sum())
        # report any strong or multi-sample signal
        if max(near / len(aa), rev / len(bb)) >= 0.5 and (near + rev) >= 2:
            hits.append({"a": a, "b": b, "a_near": near, "a_n": len(aa), "b_near": rev, "b_n": len(bb),
                         "a_frac": round(near / len(aa), 3), "b_frac": round(rev / len(bb), 3),
                         "median": float(np.median(d.min(axis=1)))})
hits.sort(key=lambda x: -(x["a_frac"] + x["b_frac"]))
(WS / "01_evidence/sample_dhash_hits.json").write_text(json.dumps({"rows": len(rows), "errors": errors, "pairs": hits}, ensure_ascii=False, indent=1), encoding="utf-8")
print("HITS", len(hits), "elapsed", round(time.time()-t0,1))
for h in hits[:80]:
    print(h["a"], h["b"], h["a_near"], "/", h["a_n"], h["b_near"], "/", h["b_n"], "med", h["median"], "|", BY[h["a"]]["original_name"][:60], "||", BY[h["b"]]["original_name"][:60])
