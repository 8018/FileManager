# -*- coding: utf-8 -*-
"""W2 helper: read-only metadata index (no content reads) for all files.

Used for lightweight candidate discovery: shared file names/sizes and
directory-structure fingerprints.  It is NOT identity evidence by itself.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
WS = Path(__file__).resolve().parent.parent
SNAP = json.loads((WS / "00_baseline" / "source_snapshot.json").read_text(encoding="utf-8"))
CFG = json.loads((WS / "workspace_config.json").read_text(encoding="utf-8"))
SRC = CFG["source"]
OUT = WS / "01_evidence" / "all_files_metadata.jsonl"
OUT_DIRS = WS / "01_evidence" / "all_subdirs_metadata.jsonl"

CACHE = {"thumbs.db", "desktop.ini", ".ds_store", "ehthumbs.db", "ehthumbs_vista.db"}


def main() -> None:
    t0 = time.time()
    n = 0
    with OUT.open("w", encoding="utf-8", newline="\n") as f, OUT_DIRS.open("w", encoding="utf-8", newline="\n") as fd:
        for rec in SNAP["records"]:
            rid = rec["record_id"]
            top = rec["original_path"]
            dirs_found = []
            for cur, dirs, files in os.walk(top, topdown=True, followlinks=False):
                dirs[:] = sorted(dirs)
                files.sort()
                rel_cur = os.path.relpath(cur, top)
                if rel_cur != ".":
                    dirs_found.append(rel_cur.replace("\\", "/"))
                for name in files:
                    p = os.path.join(cur, name)
                    try:
                        st = os.stat(p, follow_symlinks=False)
                    except OSError as exc:
                        print("STAT_ERR", rid, p, exc)
                        continue
                    rel = os.path.relpath(p, top).replace("\\", "/")
                    row = {
                        "record_id": rid,
                        "relative_path": rel,
                        "size_bytes": st.st_size,
                        "mtime_ns": st.st_mtime_ns,
                        "is_system_cache": name.lower() in CACHE,
                    }
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    n += 1
            fd.write(json.dumps({"record_id": rid, "subdirs": dirs_found}, ensure_ascii=False) + "\n")
            if int(rid) % 100 == 0:
                print("progress", rid, "files", n, flush=True)
    print("wrote", n, "file rows; elapsed", round(time.time() - t0, 1), "s")


if __name__ == "__main__":
    main()
