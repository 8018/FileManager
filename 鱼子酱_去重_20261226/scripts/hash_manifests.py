# -*- coding: utf-8 -*-
"""W3: build frozen per-file SHA-256 manifests for candidate folders (read-only).
Does not write anything under SOURCE.  Manifests include every file (raw
manifest) so directory equality is judged on the full path+content listing.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
WS = Path(__file__).resolve().parent.parent
CFG = json.loads((WS / "workspace_config.json").read_text(encoding="utf-8"))
SNAP = json.loads((WS / "00_baseline" / "source_snapshot.json").read_text(encoding="utf-8"))
BY_ID = {r["record_id"]: r for r in SNAP["records"]}
IDS = json.loads((WS / "01_evidence" / "candidate_record_ids.json").read_text(encoding="utf-8"))
TZ = timezone(timedelta(hours=8))
CHUNK = 8 * 1024 * 1024
T0 = time.time()


def now_iso():
    return datetime.now(TZ).isoformat(timespec="seconds")


def sha256_file(path: str) -> tuple[str, int, os.stat_result]:
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as f:
        before = os.fstat(f.fileno())
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
            n += len(b)
        after = os.fstat(f.fileno())
    if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
        raise RuntimeError("file changed while hashing")
    if n != after.st_size:
        raise RuntimeError("read byte count mismatch")
    return h.hexdigest(), n, after


def main():
    out_index = {}
    error_records = {}
    total_files = 0
    total_bytes = 0
    written = 0
    for seq, rid in enumerate(IDS, 1):
        rec = BY_ID[rid]
        top = rec["original_path"]
        out_path = WS / "01_manifests" / f"manifest_{rid}.json"
        if out_path.exists():
            old = json.loads(out_path.read_text(encoding="utf-8"))
            if (old.get("record_id") == rid and old.get("file_count") == rec["file_count"]
                    and old.get("total_bytes") == rec["total_bytes"] and not old.get("errors")):
                out_index[rid] = {"manifest": out_path.name, "file_count": old["file_count"],
                                  "total_bytes": old["total_bytes"], "errors": 0}
                total_files += old["file_count"]; total_bytes += old["total_bytes"]; written += 1
                print(f"[{seq}/{len(IDS)}] {rid} existing manifest ok, skip", flush=True)
                continue
            raise SystemExit(f"existing manifest not valid/resumable: {out_path}")
        t_start = time.time()
        started_at = now_iso()
        files = []
        errors = []
        for cur, dirs, names in os.walk(top, topdown=True, followlinks=False):
            dirs.sort()
            names.sort()
            for name in names:
                p = os.path.join(cur, name)
                rel = os.path.relpath(p, top).replace("\\", "/")
                try:
                    st = os.stat(p, follow_symlinks=False)
                    digest, n, after = sha256_file(p)
                    files.append({
                        "relative_path": rel,
                        "size_bytes": n,
                        "mtime_ns": after.st_mtime_ns,
                        "sha256": digest,
                    })
                except Exception as exc:  # record and continue; do not call equal
                    errors.append({"relative_path": rel, "error": repr(exc)})
        files.sort(key=lambda x: x["relative_path"])
        manifest = {
            "schema": "yangchenchen-candidate-manifest-v1",
            "workspace_id": CFG["workspace_id"],
            "record_id": rid,
            "original_name": rec["original_name"],
            "original_path": top,
            "hash_algorithm": "SHA-256",
            "chunk_bytes": CHUNK,
            "started_at": started_at,
            "finished_at": now_iso(),
            "elapsed_seconds": round(time.time() - t_start, 2),
            "file_count": len(files),
            "total_bytes": sum(f["size_bytes"] for f in files),
            "files": files,
            "errors": errors,
        }
        out_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=0), encoding="utf-8")
        written += 1
        total_files += len(files)
        total_bytes += manifest["total_bytes"]
        out_index[rid] = {"manifest": out_path.name, "file_count": len(files),
                          "total_bytes": manifest["total_bytes"], "errors": len(errors)}
        snapshot_ok = (len(files) == rec["file_count"] and manifest["total_bytes"] == rec["total_bytes"])
        if not snapshot_ok:
            error_records[rid] = {"expected_files": rec["file_count"], "expected_bytes": rec["total_bytes"],
                                  "got_files": len(files), "got_bytes": manifest["total_bytes"]}
        if errors:
            error_records[rid] = error_records.get(rid, {}) | {"errors": errors}
        print(f"[{seq}/{len(IDS)}] {rid} files={len(files)} bytes={manifest['total_bytes']} "
              f"elapsed={manifest['elapsed_seconds']}s snapshot_ok={snapshot_ok} errors={len(errors)}", flush=True)

    index = {
        "schema": "yangchenchen-candidate-manifest-index-v1",
        "generated_at": now_iso(),
        "candidate_record_count": len(IDS),
        "manifest_files": written,
        "total_files": total_files,
        "total_bytes": total_bytes,
        "snapshot_mismatch_or_errors": error_records,
        "index": out_index,
        "elapsed_seconds": round(time.time() - T0, 1),
    }
    (WS / "01_manifests" / "manifest_index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    print("TOTAL", total_files, "files", total_bytes, "bytes", round((time.time() - T0) / 60, 1), "min")
    print("mismatch_or_errors", json.dumps(error_records, ensure_ascii=False)[:2000])


if __name__ == "__main__":
    main()
