# -*- coding: utf-8 -*-
"""W1 read-only inventory of the top-level folders in Z:\写真\Model\杨晨晨.

Only metadata is read (names, sizes, attributes).  No file contents are opened
for writing and nothing under SOURCE is modified.
"""
from __future__ import annotations

import csv
import json
import os
import stat
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

WS = Path(__file__).resolve().parent.parent
CFG = json.loads((WS / "workspace_config.json").read_text(encoding="utf-8"))
SRC = CFG["source"]
OUT_JSON = WS / "00_baseline" / "source_snapshot_final_20261226.json"
OUT_CSV = WS / "00_baseline" / "source_snapshot_final_20261226.csv"
TZ = timezone(timedelta(hours=8))

FILE_ATTRIBUTE_REPARSE_POINT = 0x400
SYSTEM_CACHE_NAMES = {
    "thumbs.db", "desktop.ini", ".ds_store", "ehthumbs.db",
    "ehthumbs_vista.db", "$recycle.bin", "system volume information",
}


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def is_reparse(st: os.stat_result) -> bool:
    return bool(getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def scan_one(top_path: str) -> dict:
    """Walk one top-level folder without following reparse points."""
    counts = Counter()
    ext_hist = Counter()
    cache_items = []
    reparse_points = []
    errors = []
    cache_names = set()
    stack = [top_path]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                entries = list(it)
        except OSError as exc:
            errors.append({"path": cur, "error": repr(exc)})
            continue
        for entry in entries:
            rel = os.path.relpath(entry.path, top_path)
            try:
                st = entry.stat(follow_symlinks=False)
                reparse = is_reparse(st) or entry.is_symlink()
                lname = entry.name.lower()
                is_dir = entry.is_dir(follow_symlinks=False) and not reparse
                if reparse:
                    reparse_points.append({
                        "path": rel,
                        "is_dir": bool(entry.is_dir(follow_symlinks=False)),
                        "is_symlink": bool(entry.is_symlink()),
                    })
                    counts["reparse_points"] += 1
                    continue
                if is_dir:
                    counts["subdirs"] += 1
                    stack.append(entry.path)
                elif entry.is_file(follow_symlinks=False):
                    counts["files"] += 1
                    counts["bytes"] += st.st_size
                    if st.st_size == 0:
                        counts["zero_byte_files"] += 1
                    suffix = os.path.splitext(entry.name)[1].lower()
                    ext_hist[suffix or "(noext)"] += 1
                    if lname in SYSTEM_CACHE_NAMES:
                        counts["cache_files"] += 1
                        counts["cache_bytes"] += st.st_size
                        cache_items.append({"relative_path": rel, "size_bytes": st.st_size})
                        cache_names.add(lname)
                    else:
                        counts["eff_files"] += 1
                        counts["eff_bytes"] += st.st_size
                else:
                    counts["other_entries"] += 1
            except OSError as exc:
                errors.append({"path": rel, "error": repr(exc)})
    # top-level direct subdirectories count: number of dirs immediately inside
    try:
        with os.scandir(top_path) as it:
            direct_dirs = sum(1 for e in it if e.is_dir(follow_symlinks=False))
    except OSError as exc:
        errors.append({"path": top_path, "error": repr(exc)})
        direct_dirs = None
    return {
        "file_count": counts["files"],
        "total_bytes": counts["bytes"],
        "subdir_count": counts["subdirs"],
        "direct_subdir_count": direct_dirs,
        "effective_file_count": counts["eff_files"],
        "effective_total_bytes": counts["eff_bytes"],
        "zero_byte_files": counts["zero_byte_files"],
        "cache_file_count": counts["cache_files"],
        "cache_total_bytes": counts["cache_bytes"],
        "cache_names": sorted(cache_names),
        "cache_items": sorted(cache_items, key=lambda x: x["relative_path"]),
        "reparse_points": reparse_points,
        "other_entries": counts["other_entries"],
        "extension_histogram": dict(sorted(ext_hist.items())),
        "errors": errors,
    }


def main() -> None:
    started = now_iso()
    t0 = time.time()
    with os.scandir(SRC) as it:
        entries = sorted(list(it), key=lambda e: e.name)
    top_dirs = []
    top_files = []
    for e in entries:
        st = e.stat(follow_symlinks=False)
        if e.is_dir(follow_symlinks=False) and not is_reparse(st):
            top_dirs.append(e)
        else:
            top_files.append({
                "name": e.name, "size_bytes": st.st_size,
                "is_dir": bool(e.is_dir(follow_symlinks=False)),
                "is_reparse": is_reparse(st),
                "mtime_ns": st.st_mtime_ns,
            })
    records = []
    for idx, entry in enumerate(top_dirs, 1):
        rid = f"{idx:04d}"
        info = scan_one(entry.path)
        rec = {
            "record_id": rid,
            "original_name": entry.name,
            "original_path": entry.path,
            "is_directory": True,
            **info,
        }
        records.append(rec)
        if idx % 50 == 0 or idx == len(top_dirs):
            print(f"[{idx}/{len(top_dirs)}] {rid} files={info['file_count']} bytes={info['total_bytes']} errors={len(info['errors'])}", flush=True)

    snap = {
        "schema": "yangchenchen-dedup-source-snapshot-v1",
        "workspace_id": CFG["workspace_id"],
        "generated_at": now_iso(),
        "inventory_started_at": started,
        "inventory_finished_at": now_iso(),
        "inventory_elapsed_seconds": round(time.time() - t0, 1),
        "source": SRC,
        "ordering": "top-level directory names sorted by Python str order (code point); record_id never reused",
        "top_level_total_items": len(entries),
        "top_level_directory_count": len(top_dirs),
        "top_level_file_count": len(top_files),
        "top_level_files": top_files,
        "system_cache_names_recognized": sorted(SYSTEM_CACHE_NAMES),
        "records": records,
        "totals": {
            "file_count": sum(r["file_count"] for r in records),
            "total_bytes": sum(r["total_bytes"] for r in records),
            "subdir_count": sum(r["subdir_count"] for r in records),
            "effective_file_count": sum(r["effective_file_count"] for r in records),
            "effective_total_bytes": sum(r["effective_total_bytes"] for r in records),
            "cache_file_count": sum(r["cache_file_count"] for r in records),
            "cache_total_bytes": sum(r["cache_total_bytes"] for r in records),
            "zero_byte_files": sum(r["zero_byte_files"] for r in records),
            "reparse_points": sum(len(r["reparse_points"]) for r in records),
            "errors": sum(len(r["errors"]) for r in records),
        },
    }
    OUT_JSON.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")

    cols = ["record_id", "original_name", "file_count", "total_bytes", "subdir_count",
            "direct_subdir_count", "effective_file_count", "effective_total_bytes",
            "cache_file_count", "cache_total_bytes", "zero_byte_files", "cache_names", "errors"]
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in records:
            w.writerow([r["record_id"], r["original_name"], r["file_count"], r["total_bytes"],
                        r["subdir_count"], r["direct_subdir_count"], r["effective_file_count"],
                        r["effective_total_bytes"], r["cache_file_count"], r["cache_total_bytes"],
                        r["zero_byte_files"], "|".join(r["cache_names"]), len(r["errors"])])

    # Lightweight fingerprint collision summary (candidate discovery only, NOT evidence of identity).
    def fp(r, effective=False):
        if effective:
            return (r["effective_file_count"], r["effective_total_bytes"], r["subdir_count"])
        return (r["file_count"], r["total_bytes"], r["subdir_count"])

    for label, effective in (("raw", False), ("effective", True)):
        groups = defaultdict(list)
        for r in records:
            groups[fp(r, effective)].append(r["record_id"])
        coll = [v for v in groups.values() if len(v) > 1]
        print(f"fingerprint[{label}] groups={len(groups)} collisions_groups={len(coll)} records_in_collisions={sum(len(x) for x in coll)}")
        Counter(len(v) for v in coll).most_common()
        print("  collision size histogram:", dict(sorted(Counter(len(v) for v in coll).items())))

    print("TOTALS", json.dumps(snap["totals"], ensure_ascii=False))
    print("WROTE", OUT_JSON)
    print(f"elapsed={snap['inventory_elapsed_seconds']}s")


if __name__ == "__main__":
    main()
