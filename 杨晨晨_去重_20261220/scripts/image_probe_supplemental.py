# -*- coding: utf-8 -*-
"""W3 supporting evidence: read-only JPEG header/dimension/quantization probe
for candidate folders.  No image is modified; full pixels are not viewed.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
WS = Path(__file__).resolve().parent.parent
SNAP = json.loads((WS / "00_baseline" / "source_snapshot.json").read_text(encoding="utf-8"))
BY_ID = {r["record_id"]: r for r in SNAP["records"]}
IDS = json.loads((WS / "01_evidence" / "supplemental_candidate_ids.json").read_text(encoding="utf-8"))
OUT_CSV = WS / "01_evidence" / "image_dimensions_supplemental.csv"
OUT_JSON = WS / "01_evidence" / "image_dimensions_supplemental.json"


def main():
    t0 = time.time()
    rows = []
    errors = []
    for seq, rid in enumerate(IDS, 1):
        top = BY_ID[rid]["original_path"]
        meta = WS / "01_manifests" / f"manifest_{rid}.json"
        manifest = json.loads(meta.read_text(encoding="utf-8"))
        for f in manifest["files"]:
            rel = f["relative_path"]
            base = os.path.basename(rel)
            ext = os.path.splitext(base)[1].lower()
            if base.startswith("._") or ext not in (".jpg", ".jpeg", ".png"):
                continue
            p = os.path.join(top, rel)
            row = {"record_id": rid, "relative_path": rel, "format": "", "width": "", "height": "",
                   "mode": "", "progressive": "", "size_bytes": f["size_bytes"],
                   "quant_luma_mean": "", "quant_chroma_mean": "", "bpp": "", "error": ""}
            try:
                with Image.open(p) as im:
                    row["format"] = im.format or ""
                    row["width"], row["height"] = im.size
                    row["mode"] = im.mode
                    row["progressive"] = bool(im.info.get("progressive", False))
                    q = getattr(im, "quantization", None) or {}
                    if q:
                        q0 = q.get(0) or []
                        q1 = q.get(1) or []
                        row["quant_luma_mean"] = round(sum(q0) / len(q0), 3) if q0 else ""
                        row["quant_chroma_mean"] = round(sum(q1) / len(q1), 3) if q1 else ""
                    if im.width and im.height:
                        row["bpp"] = round(f["size_bytes"] * 8 / (im.width * im.height), 4)
            except Exception as exc:
                row["error"] = repr(exc)
                errors.append({"record_id": rid, "relative_path": rel, "error": repr(exc)})
            rows.append(row)
        if seq % 10 == 0 or seq == len(IDS):
            print(f"[{seq}/{len(IDS)}] rows={len(rows)} elapsed={round(time.time()-t0,1)}s", flush=True)

    cols = list(rows[0].keys())
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    # aggregate per record
    agg = {}
    by_rec = defaultdict(list)
    for r in rows:
        by_rec[r["record_id"]].append(r)
    for rid in IDS:
        rr = by_rec.get(rid, [])
        dims = Counter(f"{r['width']}x{r['height']}" for r in rr if r["width"] != "")
        fmt = Counter(r["format"] for r in rr)
        qmeans = [float(r["quant_luma_mean"]) for r in rr if r["quant_luma_mean"] != ""]
        bpps = [float(r["bpp"]) for r in rr if r["bpp"] != ""]
        pixels = [int(r["width"]) * int(r["height"]) for r in rr if r["width"] != ""]
        agg[rid] = {
            "record_id": rid,
            "original_name": BY_ID[rid]["original_name"],
            "images_probed": len(rr),
            "format_counts": dict(fmt),
            "dimension_counts": dict(dims.most_common()),
            "distinct_dimensions": len(dims),
            "min_pixels": min(pixels) if pixels else None,
            "max_pixels": max(pixels) if pixels else None,
            "mean_pixels": round(sum(pixels) / len(pixels)) if pixels else None,
            "mean_quant_luma": round(sum(qmeans) / len(qmeans), 3) if qmeans else None,
            "mean_bpp": round(sum(bpps) / len(bpps), 4) if bpps else None,
            "progressive_count": sum(1 for r in rr if r["progressive"] is True),
            "errors": [r for r in rr if r["error"]],
        }
    OUT_JSON.write_text(json.dumps({"schema": "yangchenchen-image-probe-v1",
                                    "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                    "records": agg, "errors": errors}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", OUT_CSV, "rows", len(rows), "errors", len(errors), "elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
