# -*- coding: utf-8 -*-
"""W3 supporting evidence: 64-bit difference hash (dHash) for candidate images.

dHash is a cheap content-level similarity check, not byte-identity evidence.
Draft JPEG decode (DCT scaled) is used for speed and matches full decode on
the tested sample.  Outputs one row per image plus pairwise coverage summary.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

from PIL import Image

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
WS = Path(__file__).resolve().parent.parent
SNAP = json.loads((WS / "00_baseline" / "source_snapshot.json").read_text(encoding="utf-8"))
BY_ID = {r["record_id"]: r for r in SNAP["records"]}
IDS = json.loads((WS / "01_evidence" / "candidate_record_ids.json").read_text(encoding="utf-8"))
OUT = WS / "01_evidence" / "dhash_candidate.csv"
OUT_PAIR = WS / "01_evidence" / "dhash_pair_coverage.json"


def dhash_from_img(im):
    g = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = g.tobytes()
    bits = 0
    for y in range(8):
        row = y * 9
        for x in range(8):
            bits = (bits << 1) | (1 if px[row + x] > px[row + x + 1] else 0)
    return bits


def main():
    t0 = time.time()
    rows = []
    by_rec = defaultdict(list)
    errors = []
    for seq, rid in enumerate(IDS, 1):
        top = BY_ID[rid]["original_path"]
        mpath = WS / "01_manifests" / f"manifest_{rid}.json"
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        for f in manifest["files"]:
            rel = f["relative_path"]
            b = os.path.basename(rel)
            ext = os.path.splitext(b)[1].lower()
            if b.startswith("._") or ext not in (".jpg", ".jpeg"):
                continue
            p = os.path.join(top, rel)
            try:
                with Image.open(p) as im:
                    im.draft("L", (64, 64))
                    h = dhash_from_img(im)
                rec = {"record_id": rid, "relative_path": rel, "dhash64": f"{h:016x}"}
                rows.append(rec)
                by_rec[rid].append((h, rel))
            except Exception as exc:
                errors.append({"record_id": rid, "relative_path": rel, "error": repr(exc)})
        if seq % 10 == 0 or seq == len(IDS):
            print(f"[{seq}/{len(IDS)}] rows={len(rows)} elapsed={round(time.time()-t0,1)}s errors={len(errors)}", flush=True)

    with OUT.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["record_id", "relative_path", "dhash64"])
        w.writeheader()
        w.writerows(rows)

    # Pairwise coverage for candidate group members and the MiStar 93<->83 cross-check.
    groups = json.loads((WS / "01_evidence" / "candidate_groups.json").read_text(encoding="utf-8"))["groups"]
    pairs = []
    for g in groups:
        ids = g["directory_ids"].split(";")
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                pairs.append((g["group_id"], ids[i], ids[j]))
    pairs.append(("CROSS-MISTAR-93-83", "0382", "0386"))
    pairs.append(("CROSS-MISTAR-93-83", "0385", "0386"))

    out_pairs = []
    for pg, a, b in pairs:
        ha = [h for h, _ in by_rec[a]]
        hb = [h for h, _ in by_rec[b]]
        def coverage(src, dst):
            ds = [min((x ^ y).bit_count() for y in dst) for x in src]
            return {
                "n_src": len(ds),
                "near_le6": sum(d <= 6 for d in ds),
                "near_le10": sum(d <= 10 for d in ds),
                "near_le12": sum(d <= 12 for d in ds),
                "min": min(ds) if ds else None,
                "median": sorted(ds)[len(ds)//2] if ds else None,
                "max": max(ds) if ds else None,
                "distances": ds,
            }
        ca = coverage(ha, hb)
        cb = coverage(hb, ha)
        out_pairs.append({
            "group_id": pg, "a": a, "b": b,
            "a_count": len(ha), "b_count": len(hb),
            "a_to_b": {k: v for k, v in ca.items() if k != "distances"},
            "b_to_a": {k: v for k, v in cb.items() if k != "distances"},
            "dhash_shared_exact": len(set(ha) & set(hb)),
            "a_unique_hashes": len(set(ha)),
            "b_unique_hashes": len(set(hb)),
        })
        print(f"{pg} {a}<->{b}: a->b near<=6 {ca['near_le6']}/{len(ha)} median {ca['median']}; "
              f"b->a near<=6 {cb['near_le6']}/{len(hb)} median {cb['median']}", flush=True)
    OUT_PAIR.write_text(json.dumps({"schema": "yangchenchen-dhash-pairs-v1", "pairs": out_pairs, "errors": errors},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("done rows", len(rows), "errors", len(errors), "elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
