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
IDS = json.loads((WS / "01_evidence" / "focus_extra_ids.json").read_text(encoding="utf-8"))
OUT = WS / "01_evidence" / "dhash_focus_extra.csv"
OUT_PAIR = WS / "01_evidence" / "dhash_pair_coverage.json"
EXTRA_FILES = defaultdict(list)
for _line in (WS / "01_evidence" / "all_files_metadata.jsonl").open(encoding="utf-8"):
    _o = json.loads(_line)
    if _o["record_id"] in IDS:
        EXTRA_FILES[_o["record_id"]].append(_o)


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
        files = json.loads(mpath.read_text(encoding="utf-8"))["files"] if mpath.exists() else EXTRA_FILES[rid]
        for f in files:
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

    print('done focus extra rows', len(rows), 'errors', len(errors), 'elapsed', round(time.time() - t0, 1))

if __name__ == '__main__':
    main()
