# -*- coding: utf-8 -*-
"""W4: selection evidence + frozen dry-run plan for 鱼子酱 (read-only)."""
from __future__ import annotations
import collections, csv, hashlib, json, os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np

WS = Path(__file__).resolve().parent.parent
TZ = timezone(timedelta(hours=8)); NOW = datetime.now(TZ).isoformat(timespec="seconds")
SNAP = json.loads((WS/"00_baseline/source_snapshot.json").read_text(encoding="utf-8"))
RECS = {r["record_id"]: r for r in SNAP["records"]}
CB = json.loads((WS/"01_evidence/candidate_groups.json").read_text(encoding="utf-8"))
GROUPS = CB["groups"]; REV = {r["record_id"]: r for r in csv.DictReader((WS/"01_evidence/final_record_evidence.csv").open(encoding="utf-8-sig"))} if False else None
DH = collections.defaultdict(list)
with (WS/"01_evidence/dhash_candidate.csv").open(encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f): DH[r["record_id"]].append(int(r["dhash64"], 16))
U = {k: np.unique(np.array(v, dtype=np.uint64)) for k, v in DH.items()}
PROBE = json.loads((WS/"01_evidence/image_dimensions_candidate.json").read_text(encoding="utf-8"))["records"]

def coverage(a,b):
    x = np.bitwise_count(U[a][:,None] ^ U[b][None,:]).min(axis=1)
    return float((x <= 6).mean())

def m(rid):
    a = PROBE[rid]
    return {"record_id": rid, "original_name": RECS[rid]["original_name"], "file_count": RECS[rid]["file_count"],
            "total_bytes": RECS[rid]["total_bytes"], "unique_dhash64": int(len(U[rid])),
            "mean_megapixels": round((a.get("mean_pixels") or 0)/1e6, 3),
            "mean_quant_luma": a.get("mean_quant_luma"), "mean_bpp": a.get("mean_bpp"),
            "progressive_count": a.get("progressive_count"), "image_probe_errors": len(a.get("errors", []))}

# Tie-breaks chosen by real-pixel/quantization/bpp and source cleanliness; all others: max unique dHash.
TIE = {"YZJ-G001":"0233","YZJ-G003":"0486","YZJ-G004":"0235","YZJ-G019":"0349","YZJ-G023":"0410",
       "YZJ-G035":"0238","YZJ-G036":"0335","YZJ-G041":"0358","YZJ-G042":"0239","YZJ-G043":"0240",
       "YZJ-G046":"0242","YZJ-G048":"0243","YZJ-G049":"0244","YZJ-G050":"0245","YZJ-G051":"0247",
       "YZJ-G052":"0248","YZJ-G058":"0362","YZJ-G065":"0254","YZJ-G066":"0436","YZJ-G068":"0259",
       "YZJ-G071":"0262","YZJ-G093":"0419","YZJ-G094":"0327","YZJ-G095":"0433","YZJ-G096":"0422",
       "YZJ-G097":"0474","YZJ-G098":"0452","YZJ-G099":"0385","YZJ-G100":"0439","YZJ-G102":"0482"}
DEFER = {"YZJ-G024": "全量dHash显示组内不是一个统一图集：0117/0302/0353 与 0384/0496 两簇互覆盖率仅0.4–0.89，疑似相关但不同作品；整组5目录保留待确认，不自动合并。"}
KEEP = {}
for g in GROUPS:
    gid = g["group_id"]; ids = g["directory_ids"].split(";")
    if gid in DEFER: continue
    u = {i: len(U[i]) for i in ids}; mx = max(u.values()); ties = [i for i in ids if u[i] == mx]
    if len(ties) == 1: KEEP[gid] = ties[0]
    else:
        assert gid in TIE and TIE[gid] in ties, (gid, ties)
        KEEP[gid] = TIE[gid]
# assertion: every non-deferred group has a chosen keeper in group, and each other is highly covered by keeper (>=.75)
mincov = 1.0
for g in GROUPS:
    gid = g["group_id"]
    if gid not in KEEP: continue
    k = KEEP[gid]
    for rid in g["directory_ids"].split(";"):
        if rid != k: mincov = min(mincov, coverage(rid, k))
print("chosen", len(KEEP), "deferred groups", len(DEFER), "min coverage removed->keeper", round(mincov, 3))
assert mincov >= 0.75

# selection evidence
sel=[]; keepers=[]; removals=[]
for g in GROUPS:
    gid=g["group_id"]; ids=g["directory_ids"].split(";")
    if gid in DEFER:
        sel.append({"group_id":gid,"decision":"deferred_keep_all","members":[m(i) for i in ids],"basis":DEFER[gid]})
        continue
    k=KEEP[gid]; u={i:len(U[i]) for i in ids}; mx=max(u.values())
    cov={i:round(coverage(i,k),3) for i in ids if i!=k}
    if len([i for i in ids if u[i]==mx])>1:
        basis = f"同图集；唯一dHash照片数并列最高（{mx}）；按真实画质/量化/bpp/来源干净择优保留{k}。覆盖到保留件: {cov}"
    else:
        basis = f"同图集；保留件唯一dHash照片数最多（{mx} vs {[u[i] for i in ids if i!=k]}），内容更完整；覆盖到保留件: {cov}"
    sel.append({"group_id":gid,"decision":"process_clear_keeper","keeper_record_id":k,"members":[m(i) for i in ids],"coverage_to_keeper":cov,"basis":basis})
    km=json.loads((WS/"01_manifests"/f"manifest_{k}.json").read_text(encoding="utf-8"))
    keepers.append({"group":gid,"record_id":k,"original_name":RECS[k]["original_name"],"original_path":RECS[k]["original_path"],"file_count":km["file_count"],"total_bytes":km["total_bytes"],"pre_manifest":f"01_manifests/manifest_{k}.json","selection_reason":basis,"renamed":False})
    for r in ids:
        if r==k: continue
        rm=json.loads((WS/"01_manifests"/f"manifest_{r}.json").read_text(encoding="utf-8"))
        removals.append({"group":gid,"record_id":r,"original_name":RECS[r]["original_name"],"original_path":RECS[r]["original_path"],"file_count":rm["file_count"],"total_bytes":rm["total_bytes"],"pre_manifest":f"01_manifests/manifest_{r}.json","keeper_record_id":k,"keeper_original_name":RECS[k]["original_name"],"reason":f"同组{gid}同图集（dHash近邻）；{basis}；被保留件{k}覆盖的重复/较低优先级版本。"})

run_id="yuzijiang_cleanup_20261226_2000"; qroot=r"Z:\写真\_去重隔离\鱼子酱_20261226_174256"
for _r in removals:
    _r["quarantine_target"] = qroot + "\\" + _r["original_name"]
summary={"candidate_groups":len(GROUPS),"decided_groups":len(KEEP),"deferred_groups":len(DEFER),"keepers":len(keepers),"removals":len(removals),"keeper_files":sum(x["file_count"] for x in keepers),"keeper_bytes":sum(x["total_bytes"] for x in keepers),"removal_files":sum(x["file_count"] for x in removals),"removal_bytes":sum(x["total_bytes"] for x in removals),"deferred_directories":sum(len(g["directory_ids"].split(";")) for g in GROUPS if g["group_id"] in DEFER),"expected_source_directories_after_move":501-len(removals)}
selout={"schema":"yuzijiang-selection-evidence-v1","generated_at":NOW,"groups":sel,"priority":["内容完整度","真实画质","来源干净","包内信息完整","命名信息完整","不确定保留全部"]}
(WS/"01_evidence/selection_evidence.json").write_text(json.dumps(selout,ensure_ascii=False,indent=1),encoding="utf-8")
plan={"schema":"yuzijiang-operation-plan-v1","run_id":run_id,"created_at":NOW,"source":r"Z:\写真\Model\鱼子酱","workspace":str(WS),"quarantine_root":qroot,"allow_rename":False,
      "authorization":{"user_text":"Z:\\写真\\Model\\鱼子酱 这个也取下重","context":"沿用上一轮已完成的同一主编号保留一份推荐口径"},"keepers":keepers,"removals":removals,
      "deferred":[{"group_id":g["group_id"],"identity_key":g["group_id"],"directory_ids":g["directory_ids"].split(";"),"original_names":[RECS[i]["original_name"] for i in g["directory_ids"].split(";")],"reason":DEFER[g["group_id"]]} for g in GROUPS if g["group_id"] in DEFER],"summary":summary}
(WS/"02_plan/operation_plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=1),encoding="utf-8")
cols=["action","group_id","record_id","original_name","original_path","target_path","file_count","total_bytes","reason"]
with (WS/"02_plan/operation_plan_dryrun.csv").open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=cols);w.writeheader()
    for k in keepers:w.writerow({"action":"KEEP","group_id":k["group"],"record_id":k["record_id"],"original_name":k["original_name"],"original_path":k["original_path"],"target_path":k["original_path"],"file_count":k["file_count"],"total_bytes":k["total_bytes"],"reason":k["selection_reason"]})
    for r in removals:w.writerow({"action":"QUARANTINE","group_id":r["group"],"record_id":r["record_id"],"original_name":r["original_name"],"original_path":r["original_path"],"target_path":qroot+"\\"+r["original_name"],"file_count":r["file_count"],"total_bytes":r["total_bytes"],"reason":r["reason"]})
print(json.dumps(summary,ensure_ascii=False,indent=1))
