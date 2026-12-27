# -*- coding: utf-8 -*-
"""Full 64-bit dHash for every raster image of the 251 candidate folders.
Used as similarity/provenance evidence, never as byte-identity evidence.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
WS = Path(__file__).resolve().parent.parent
SNAP = json.loads((WS / "00_baseline/source_snapshot.json").read_text(encoding="utf-8"))
BY = {r["record_id"]: r for r in SNAP["records"]}
IDS = json.loads((WS / "01_evidence/candidate_record_ids.json").read_text(encoding="utf-8"))
OUT = WS / "01_evidence/dhash_candidate.csv"


def dhash(im):
    g = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = g.tobytes(); bits = 0
    for y in range(8):
        row = y * 9
        for x in range(8):
            bits = (bits << 1) | (1 if px[row + x] > px[row + x + 1] else 0)
    return bits


def work(task):
    rid, rel, path = task
    try:
        with Image.open(path) as im:
            if im.format == "JPEG":
                im.draft("L", (64, 64))
            h = dhash(im)
        return (rid, rel, f"{h:016x}", None)
    except Exception as e:
        return (rid, rel, None, repr(e))


def main():
    t0 = time.time()
    tasks = []
    for rid in IDS:
        m = json.loads((WS / "01_manifests" / f"manifest_{rid}.json").read_text(encoding="utf-8"))
        top = BY[rid]["original_path"]
        for f in m["files"]:
            b = os.path.basename(f["relative_path"])
            if b.startswith("._"): continue
            if os.path.splitext(b)[1].lower() not in (".jpg", ".jpeg", ".png"): continue
            tasks.append((rid, f["relative_path"], os.path.join(top, f["relative_path"])))
    print("tasks", len(tasks), flush=True)
    results = []; errs = []; done = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(work, t) for t in tasks]
        for fut in as_completed(futs):
            rid, rel, h, err = fut.result(); done += 1
            if err: errs.append({"record_id": rid, "relative_path": rel, "error": err})
            else: results.append({"record_id": rid, "relative_path": rel, "dhash64": h})
            if done % 500 == 0 or done == len(tasks):
                print(f"{done}/{len(tasks)} elapsed={round(time.time()-t0,1)}s errors={len(errs)}", flush=True)
    results.sort(key=lambda x: (x["record_id"], x["relative_path"]))
    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["record_id", "relative_path", "dhash64"]); w.writeheader(); w.writerows(results)
    (WS / "01_evidence/dhash_errors.json").write_text(json.dumps(errs, ensure_ascii=False), encoding="utf-8")
    print("DONE", len(results), "errors", len(errs), "elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
