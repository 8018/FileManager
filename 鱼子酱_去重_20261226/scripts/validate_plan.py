# -*- coding: utf-8 -*-
import json, os, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
WS=Path(__file__).resolve().parent.parent
PLAN=json.loads((WS/"02_plan/operation_plan.json").read_text(encoding="utf-8")); SNAP=json.loads((WS/"00_baseline/source_snapshot.json").read_text(encoding="utf-8"))
R={x["record_id"]:x for x in SNAP["records"]}; checks={}
def add(k,v): checks[k]=bool(v); print(("OK " if v else "FAIL ")+k); return bool(v)
kid=[x["record_id"] for x in PLAN["keepers"]]; rid=[x["record_id"] for x in PLAN["removals"]]; allids=kid+rid
add("unique_ids",len(allids)==len(set(allids)))
add("counts",len(kid)==PLAN["summary"]["keepers"] and len(rid)==PLAN["summary"]["removals"] and len(PLAN["deferred"])==1)
add("summary_sums",PLAN["summary"]["removal_files"]==sum(x["file_count"] for x in PLAN["removals"]) and PLAN["summary"]["removal_bytes"]==sum(x["total_bytes"] for x in PLAN["removals"]) and PLAN["summary"]["keeper_files"]==sum(x["file_count"] for x in PLAN["keepers"]) and PLAN["summary"]["keeper_bytes"]==sum(x["total_bytes"] for x in PLAN["keepers"]))
add("all_exist",all(os.path.isdir(x["original_path"]) for x in PLAN["keepers"]+PLAN["removals"]))
q=PLAN["quarantine_root"]; add("qroot_new",not os.path.exists(q) and not os.path.exists(os.path.dirname(q)))
add("same_drive",os.path.splitdrive(q)[0].lower()==os.path.splitdrive(PLAN["source"])[0].lower())
add("targets_new",all(not os.path.exists(x["quarantine_target"]) for x in PLAN["removals"]))
add("targets_inside",all(os.path.dirname(x["quarantine_target"])==q for x in PLAN["removals"]))
mm=[]; nf=0
for x in PLAN["keepers"]+PLAN["removals"]:
 m=json.loads((WS/x["pre_manifest"]).read_text(encoding="utf-8")); top=x["original_path"]; seen={}
 for cur,dirs,files in os.walk(top):
  for fn in files:
   p=os.path.join(cur,fn); st=os.stat(p); seen[os.path.relpath(p,top).replace("\\","/")]=(st.st_size,st.st_mtime_ns)
 exp={f["relative_path"]:(f["size_bytes"],f["mtime_ns"]) for f in m["files"]}
 if seen!=exp: mm.append(x["record_id"])
 nf+=len(seen)
add("metadata_equals_manifests",not mm); print("stat files checked",nf,"mismatch",mm[:10])
add("source_765",len([x for x in os.listdir(PLAN["source"]) if os.path.isdir(os.path.join(PLAN["source"],x))])==501)
out={"all_passed":all(checks.values()),"checks":checks}; (WS/"02_plan/plan_validation_precheck.json").write_text(json.dumps(out,ensure_ascii=False,indent=1),encoding="utf-8")
if not out["all_passed"]: raise SystemExit(1)
