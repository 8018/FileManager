# -*- coding: utf-8 -*-
"""W4: turn the evidence-backed decisions into a frozen dry-run operation plan.

No source file is modified here.  Decision rule (per manual):
  完整度 -> 真实画质 -> 来源干净 -> 包内信息 -> 命名信息 -> 不确定则保留
Only 74 of 83 candidate groups have a clear keeper; 9 are deferred.
"""
from __future__ import annotations

import collections
import csv
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

WS = Path(__file__).resolve().parent.parent
TZ = timezone(timedelta(hours=8))
SNAP = json.loads((WS / "00_baseline" / "source_snapshot.json").read_text(encoding="utf-8"))
RECS = {r["record_id"]: r for r in SNAP["records"]}
FINAL = json.loads((WS / "01_evidence/final_candidate_groups.json").read_text(encoding="utf-8"))
GROUPS = {g["group_id"]: g for g in FINAL["groups"]}
REV = {r["record_id"]: r for r in csv.DictReader((WS / "01_evidence/final_record_evidence.csv").open(encoding="utf-8-sig"))}
REV_BY_RECORD = REV

# Read the JPEG-only measurements produced from the two image-dimension CSVs.
PROBE = collections.defaultdict(list)
for fn in ("image_dimensions_candidate.csv", "image_dimensions_supplemental.csv"):
    with (WS / "01_evidence" / fn).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("format") == "JPEG" and row.get("width"):
                PROBE[row["record_id"]].append(row)


def metrics(rid):
    rows = PROBE[rid]
    n = len(rows)
    mp = [int(r["width"]) * int(r["height"]) / 1e6 for r in rows]
    ql = [float(r["quant_luma_mean"]) for r in rows if r["quant_luma_mean"] != ""]
    bpp = [float(r["bpp"]) for r in rows if r["bpp"] != ""]
    ev = REV_BY_RECORD[rid]
    return {
        "record_id": rid, "original_name": ev["original_name"],
        "file_count": int(ev["file_count"]), "total_bytes": int(ev["total_bytes"]),
        "image_count": int(ev["image_count"]), "video_count": int(ev["video_count"]),
        "jpeg_count": n, "unique_dhash64": int(ev["unique_dhash64"]),
        "unique_media_sha256": int(ev["unique_media_sha256"]),
        "mean_megapixels": round(sum(mp) / n, 3) if n else None,
        "min_megapixels": round(min(mp), 3) if mp else None,
        "max_megapixels": round(max(mp), 3) if mp else None,
        "mean_quant_luma": round(sum(ql) / len(ql), 3) if ql else None,
        "mean_bpp": round(sum(bpp) / len(bpp), 3) if bpp else None,
        "promo_count": int(ev["promo_count"]), "cache_count": int(ev["cache_count"]),
        "appledouble_count": int(ev["appledouble_count"]), "png_count": int(ev["png_count"]),
    }


# Decisions made from the W3 evidence (see selection evidence / report).
KEEPER = {
    "YCC-G001": "0702", "YCC-G002": "0703", "YCC-G003": "0006", "YCC-G004": "0705",
    "YCC-G005": "0706", "YCC-G006": "0707", "YCC-G007": "0015", "YCC-G008": "0016",
    "YCC-G009": "0710", "YCC-G010": "0711", "YCC-G011": "0712", "YCC-G013": "0714",
    "YCC-G014": "0023", "YCC-G017": "0719", "YCC-G019": "0030", "YCC-G020": "0320",
    "YCC-G021": "0046", "YCC-G022": "0199", "YCC-G023": "0733", "YCC-G024": "0262",
    "YCC-G025": "0263", "YCC-G026": "0264", "YCC-G027": "0266", "YCC-G028": "0736",
    "YCC-G029": "0737", "YCC-G030": "0738", "YCC-G031": "0740", "YCC-G033": "0742",
    "YCC-G034": "0743", "YCC-G035": "0744", "YCC-G036": "0745", "YCC-G037": "0734",
    "YCC-G038": "0746", "YCC-G040": "0735", "YCC-G041": "0748", "YCC-G042": "0749",
    "YCC-G043": "0750", "YCC-G044": "0295", "YCC-G045": "0400", "YCC-G046": "0407",
    "YCC-G047": "0413", "YCC-G048": "0427", "YCC-G051": "0680", "YCC-G052": "0698",
    "YCC-G053": "0699", "YCC-G054": "0644", "YCC-G055": "0645", "YCC-G056": "0665",
    "YCC-G057": "0668", "YCC-G058": "0659", "YCC-G059": "0670", "YCC-G060": "0756",
    "YCC-G061": "0672", "YCC-G062": "0673", "YCC-G063": "0765", "YCC-G064": "0334",
    "YCC-G065": "0370", "YCC-G066": "0371", "YCC-G067": "0372", "YCC-G068": "0373",
    "YCC-G069": "0379", "YCC-G070": "0380", "YCC-G071": "0367", "YCC-G072": "0368",
    "YCC-G073": "0369", "YCC-G074": "0382", "YCC-G075": "0323", "YCC-G076": "0755",
    "YCC-G077": "0066", "YCC-G078": "0258", "YCC-G079": "0304", "YCC-G080": "0316",
    "YCC-G081": "0751", "YCC-G082": "0757",
}
# Fixed below: G058 keeper is 0669 (the earlier dict entry is corrected here so typo is impossible).
KEEPER["YCC-G058"] = "0669"
DEFER = ["YCC-G012", "YCC-G015", "YCC-G016", "YCC-G018", "YCC-G032", "YCC-G039", "YCC-G049", "YCC-G050", "YCC-G083"]
assert set(KEEPER) | set(DEFER) == set(GROUPS) and not (set(KEEPER) & set(DEFER))
for gid, k in KEEPER.items():
    assert k in GROUPS[gid]["directory_ids"].split(";"), (gid, k)

# Explicit textual basis for deferred groups.
DEFER_REASON = {
    "YCC-G012": "同图集，0021 为 3000x4500、量化更细/bpp 3.104；0713 为 3600x5400、bpp 1.844。分辨率与压缩质量指标互有高低，按手册‘仍不能确定保留全部’暂不清理。",
    "YCC-G015": "同图集，0024 为 2600x3900、量化更细/bpp 3.497；0717 为 3600x5400、bpp 1.572。质量互有高低，暂不清理。",
    "YCC-G016": "同图集，0025 为 2400x3600、量化更细/bpp 3.206；0718 为 3600x5400、bpp 1.366。质量互有高低，暂不清理。",
    "YCC-G018": "同图集，0027 为 3000x4500、量化更细/bpp 1.958；0720 为 3600x5400、bpp 1.509。质量互有高低，暂不清理。",
    "YCC-G032": "同号 9123 但 dHash 不匹配：0278 与 0741 互不覆盖。另 0741 内容反而全匹配 0290（NO.9456），疑似内购编号 9123/9456 写反；不自动合并/删除。",
    "YCC-G039": "同号 9456 但 dHash 不匹配：0290 与 0747 互不覆盖。另 0747 内容反而全匹配 0278（NO.9123），疑似内购编号 9123/9456 写反；不自动合并/删除。",
    "YCC-G049": "同图集，0429 为 2410x3616、量化更细/bpp 2.509；0696 为 3600x5400、bpp 1.364。分辨率与压缩质量指标互有高低，暂不清理。",
    "YCC-G050": "同图集，0513 bpp 4.639/qL 1.164、但 15 张宽高比 0697 小 2px；0697 全为 3600x5400 完整尺寸、qL 1.0、bpp 4.128，另有 64 个 AppleDouble。质量取舍很小但方向相反，暂不清理。",
    "YCC-G083": "同图集候选但两边各有 1 张 dHash 未在对方命中（0758→0761 103/104、0761→0758 104/105），且 0761 极度重压缩（bpp 0.752 vs 3.853）。属互有独有/质量互不替代，暂不清理，保留两份。",
}

# Detailed basis notes for keeper selection (auto-derived facts + manual concise note).
EXTRA_NOTE = {
    "YCC-G001": "0702 有 62 张（0318 为 61 张），封面为 1200x1800 而 0318 仅 590x885；画质指标相近。",
    "YCC-G002": "有效媒体 SHA-256 多重集相同；0703 无推广 txt，0003 多 1 个美图阁 txt。",
    "YCC-G003": "0006 有 49 张唯一照片（0704 为 48 张）；画质相近。",
    "YCC-G004": "有效媒体 SHA-256 多重集相同；0705 无推广 txt。",
    "YCC-G005": "0013 含 102 个 JPEG 但只有 51 个唯一内容（目录内重复50张+txt）；0706 是 51 张的干净单份，画质同。",
    "YCC-G006": "有效媒体 SHA-256 多重集相同；0707 无推广 txt。",
    "YCC-G007": "0015 为 3600x5400、qL 8.14/bpp 1.293；0708 仅 2000x3000、qL 11.5/bpp 1.028。",
    "YCC-G008": "0016 为 3600x5400、qL 8.152/bpp 1.930；0709 仅 2400x3600、qL 11.5/bpp 0.651。",
    "YCC-G009": "0017 与 0710 有效媒体 SHA-256 相同，0710 无推广 txt；0687 仅18张且带48个AppleDouble，为残件。",
    "YCC-G010": "0018 与 0711 有效媒体相同；0688 仅9张且带AppleDouble，为残件。",
    "YCC-G011": "0020 与 0712 有效媒体相同；0689 仅23张且带AppleDouble，为残件。",
    "YCC-G013": "0022 与 0714 有效媒体相同；0690 仅1张，为残件。",
    "YCC-G014": "0023 有完整57张、2000x3000；0716 虽57张但仅1200x1800；0715 仅34张且1200x1800。",
    "YCC-G017": "有效媒体 SHA-256 多重集相同；0719 无推广 txt。",
    "YCC-G019": "同为3600x5400、65张；0030 qL1.057/bpp1.994 显著优于0691 qL8.187/bpp1.493。",
    "YCC-G020": "0320 为3600x5400、46张、qL1/bpp1.875；0043 仅2000x3000且质量差；0721 仅26张、1200x1800。",
    "YCC-G021": "0046 为2400x3600、55张；0722 仅27张、1200x1800。",
    "YCC-G022": "0199 与0200均79张3600x5400；0199 bpp3.645/qL1.3 比0200 bpp1.242/qL1.047 的文件信息密度更高且无txt广告。",
    "YCC-G023": "0733（内购无水印）101张覆盖0261的81/82张并多出约20张；同分辨率3600x5400，按完整度优先保留0733。",
    "YCC-G024": "三份81张3600x5400同图集；0692 bpp略高但文件名带mtk69.com第三方站点前缀，0262与0724画质并列（qL1.009，bpp2.931/2.940），按来源干净及主序列原名保留0262。",
    "YCC-G025": "0263 为3600x5400、qL1.008/bpp3.260；0725 仅2400x3600、qL1.348/bpp2.031。",
    "YCC-G026": "同尺寸81张；0264 qL1.009/bpp3.440 优于0694 qL2.359/bpp2.189，且0694多1个推广txt。",
    "YCC-G027": "0266 为3600x5400/qL1.009/bpp2.999；0726 仅2400x3600/qL1.703/bpp1.436。",
    "YCC-G028": "0736（内购无水印）100张覆盖0270的83张并多17张，同3600x5400；按完整度优先保留0736。",
    "YCC-G029": "0737（内购无水印）98张覆盖0271的81张并多17张，同3600x5400；按完整度优先保留0737。",
    "YCC-G030": "0738（内购无水印）109张覆盖0274的82张并多27张，同3600x5400；按完整度优先保留0738（bpp较低已在证据注明）。",
    "YCC-G031": "0740（内购无水印）100张覆盖0277的81张并多19张，同3600x5400；按完整度优先保留0740。",
    "YCC-G033": "0742（内购无水印）90张、4160x6240、qL1.929/bpp4.034，覆盖0279的81张且分辨率更高；保留0742。",
    "YCC-G034": "0743（内购无水印）109张覆盖0281的81张并多28张，同3600x5400；按完整度优先保留0743。",
    "YCC-G035": "0744（内购无水印）104张覆盖0283的82张并多22张，同3600x5400；按完整度优先保留0744。",
    "YCC-G036": "0745（内购无水印）101张覆盖0285的81张并多20张，同3600x5400，且bpp3.741高于0285的3.540；保留0745。",
    "YCC-G037": "0734（内购无水印）100张、4160x6240、qL1.821/bpp4.094，覆盖0286的90张且分辨率更高；保留0734。",
    "YCC-G038": "0746（内购无水印）100张覆盖0289的81张并多19张，同3600x5400且bpp3.539高于0289的3.461；保留0746。",
    "YCC-G040": "0735（内购无水印）110张、4160x6240、qL1.888/bpp4.872，覆盖0291的100张且像素与张数更高；保留0735。",
    "YCC-G041": "0748（内购无水印）105张覆盖0292的86张并多19张，同3600x5400；按完整度优先保留0748。",
    "YCC-G042": "0749（内购无水印）110张覆盖0293的81张并多29张，同3600x5400；按完整度优先保留0749。",
    "YCC-G043": "0750（内购无水印）100张覆盖0294的81张并多19张，同3600x5400；按完整度优先保留0750。",
    "YCC-G044": "0295 96张、qL1.007/bpp3.671，0753 95张、qL8.359/bpp2.012；0295张数更多且质量更高，保留0295。",
    "YCC-G045": "0400 67张3600x5400；0677 仅5张1200x1800，为极小残件。",
    "YCC-G046": "0407 66张2400x3600；0678 仅13张1200x1800，为残件。",
    "YCC-G047": "0413 51张2400x3600；0679 仅23张1200x1800且带第三方推广url。",
    "YCC-G048": "两者79张3600x5400、qL/bpp相同；0427无附带文件，0695带79个AppleDouble旁文件，按来源干净保留0427。",
    "YCC-G051": "同121张3600x5400；0680 qL1.006/bpp3.549 远优于0616 qL5.757/bpp1.068。",
    "YCC-G052": "同93张3600x5400；0698 bpp1.573 高于0627的1.216，量化表也略优。",
    "YCC-G053": "同88张3600x5400；0699 bpp1.344 高于0636的1.050，qL也略优。",
    "YCC-G054": "同84张、尺寸与qL5.834基本一致；0644无第三方站点文件名，0700带boyhome.top前缀+推广url；保留0644。",
    "YCC-G055": "同92张3600x5400；0701 bpp高4.8%但文件名带boyhome.top前缀+推广url，0645为干净原版，质量差距很小按来源干净保留0645。",
    "YCC-G056": "0665 qL1.008/bpp3.222；0764 qL11.5/bpp0.569，0764为明显重压缩低质版。",
    "YCC-G057": "0668 3600x5400/qL1.009/bpp3.043；0681 仅2400x3600。",
    "YCC-G058": "0669与0754均3600x5400/19.39MP，但0669 qL1.009/bpp3.188，0754 qL8.359/bpp1.731；0682仅2400x3600。保留0669。",
    "YCC-G059": "0670 3600x5400/bpp3.499；0683 2400x3600/bpp1.794。",
    "YCC-G060": "0756 99张+2V、qL1.0/bpp4.161，覆盖0671/0684的81张全部照片并多18张及2个视频；保留0756。",
    "YCC-G061": "0672 3600x5400；0685 2400x3600，bpp2.195对3.180。",
    "YCC-G062": "0673 3600x5400/qL1.008/bpp3.339；0686 2400x3600/bpp2.017。",
    "YCC-G063": "0765 106张+1视频、qL1.0/bpp4.156，3600x5400，覆盖0675/0676约81–82张并多24张；保留0765。",
    "YCC-G064": "0334 64张；0324 56张（并带56 AppleDouble+1站点logo），0334多8张且画质相近，保留0334。",
    "YCC-G065": "有效媒体SHA-256多重集相同；0370 仅62个净文件，0325 多63个AppleDouble和1站点logo；保留0370。",
    "YCC-G066": "有效媒体SHA-256多重集相同；0371干净，0326带52 AppleDouble+1站点logo。",
    "YCC-G067": "有效媒体SHA-256多重集相同；0372干净，0327带46 AppleDouble+1站点logo。",
    "YCC-G068": "三份55张有效媒体SHA-256多重集完全一致；0328带56 AppleDouble+1站点logo；0335与0373都是纯媒体，按命名信息保留[IMiss爱蜜社]完整来源名0373（0335仅[IMiss]）。",
    "YCC-G069": "0379 60张覆盖0329的57张并多3张；两版画质相近（qL8.18/bpp2.05对8.16/2.10）。",
    "YCC-G070": "三份60张、3600x5400；0330与0380 qL8.173/bpp1.897最好；0380为净媒体（0330带61 AppleDouble+1站点logo），保留0380。",
    "YCC-G071": "三份40张唯一照片、尺寸及qL8.079/bpp1.165完全相同；0359每张重复两次且多推广txt，0331带41 AppleDouble+1站点logo，0367为干净单份；保留0367。",
    "YCC-G072": "三份37张、SHA/质量相同；0368为无推广/无AppleDouble的净版，保留0368。",
    "YCC-G073": "三份36张唯一照片、SHA/质量相同；0361含双份重复+推广txt，0333带37 AppleDouble+1站点logo，0369为净版；保留0369。",
    "YCC-G074": "0382 60张完整；0385仅38张（dHash全部被0382覆盖），保留0382。0386与0382高度重合另列为跨号冲突未动。",
    "YCC-G075": "0323 50张3600x5400，0322仅10张且全被0323覆盖，保留0323。",
    "YCC-G076": "0755 103张+2视频、qL1.0/bpp4.230，覆盖0002和0660的照片并多2视频；0002缺视频，0660仅83张；保留0755。",
    "YCC-G077": "0066 56张（含更大封面的完整件）vs0727 48张（带48 AppleDouble）；dHash显示0727的48张全被0066覆盖；保留0066。",
    "YCC-G078": "0258 86张；0762 仅65张，dHash 65张全部被0258覆盖，保留0258。",
    "YCC-G079": "0304 91张3603x5400/qL1.008/bpp3.359；0732 90张2335x3500/qL1.703/bpp3.206，0304分辨率、张数、画质均胜。",
    "YCC-G080": "二者同为131张JPEG+1V（SHA均不同但dHash 131/131互覆盖），像素/量化表相同，0316 bpp4.5692略高于0731的4.5663；且0316带261119A90003发行码/标题完整，保留0316。",
    "YCC-G081": "0751（内购无水印）102张3600x5400，覆盖0667的83张并多19张；保留0751。",
    "YCC-G082": "0757 225张覆盖0760的222张并多出4张未匹配（另有3张dHash重复）；064?；0760所有照片均命中0757。按内容更完整保留0757。",
    "YCC-G083": "见 DEFER，保留两份。",
}
# fix a stray placeholder typo in above note
EXTRA_NOTE["YCC-G082"] = EXTRA_NOTE["YCC-G082"].replace("064?；", "")


def tree_sha(manifest):
    h = hashlib.sha256()
    for f in manifest["files"]:
        h.update(f["relative_path"].encode("utf-8")); h.update(b"\0")
        h.update(f["sha256"].encode("ascii")); h.update(b"\n")
    return h.hexdigest()


def load_manifest(rid):
    return json.loads((WS / "01_manifests" / f"manifest_{rid}.json").read_text(encoding="utf-8"))


run_id = "yangchenchen_cleanup_20261225_2049"
quarantine_root = r"Z:\写真\_去重隔离\杨晨晨_20261225_2049"
NOW = datetime.now(TZ).isoformat(timespec="seconds")

# ---------------- selection_evidence.json ----------------
sel_groups = []
for g in FINAL["groups"]:
    gid = g["group_id"]
    ids = g["directory_ids"].split(";")
    if gid in KEEPER:
        k = KEEPER[gid]
        mg = {"group_id": gid, "decision": "process_clear_keeper", "identity_key": g["identity_key"],
              "final_relation_class": g["final_relation_class"], "keeper_record_id": k,
              "keeper_original_name": RECS[k]["original_name"], "members": [metrics(i) for i in ids],
              "basis": EXTRA_NOTE[gid], "removal_record_ids": [i for i in ids if i != k],
              "note": "Selection uses only technical/file metadata and dHash; no semantic image viewing."}
        sel_groups.append(mg)
    else:
        sel_groups.append({"group_id": gid, "decision": "deferred_keep_all", "identity_key": g["identity_key"],
                           "final_relation_class": g["final_relation_class"],
                           "members": [metrics(i) for i in ids], "basis": DEFER_REASON[gid],
                           "keeper_record_id": None, "removal_record_ids": []})

sel = {"schema": "yangchenchen-selection-evidence-v1", "generated_at": NOW,
       "priority": ["内容完整度", "真实画质（原生像素/量化表/bpp）", "来源干净", "包内信息完整", "命名信息完整", "仍不确定则保留全部"],
       "technical_note": "JPEG-only metrics exclude site logo PNG and AppleDouble sidecars. bpp/lower quantization mean better compression density only as proxy, not proof of visual quality; unresolved mixed cases are kept.",
       "groups": sel_groups}
(WS / "01_evidence" / "selection_evidence.json").write_text(json.dumps(sel, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------------- operation plan ----------------
keepers = []
removals = []
for g in FINAL["groups"]:
    gid = g["group_id"]; ids = g["directory_ids"].split(";")
    if gid not in KEEPER: continue
    k = KEEPER[gid]; km = load_manifest(k)
    keep = {"group": gid, "record_id": k, "identity_key": g["identity_key"],
            "original_name": RECS[k]["original_name"], "original_path": RECS[k]["original_path"],
            "file_count": km["file_count"], "total_bytes": km["total_bytes"],
            "pre_manifest": f"01_manifests/manifest_{k}.json", "pre_tree_sha256": tree_sha(km),
            "keeper_selection_reason": EXTRA_NOTE[gid], "renamed": False,
            "final_name": RECS[k]["original_name"]}
    keepers.append(keep)
    for r in ids:
        if r == k: continue
        rm = load_manifest(r)
        removals.append({
            "group": gid, "record_id": r, "original_name": RECS[r]["original_name"],
            "original_path": RECS[r]["original_path"],
            "quarantine_target": quarantine_root + "\\" + RECS[r]["original_name"],
            "file_count": rm["file_count"], "total_bytes": rm["total_bytes"],
            "pre_manifest": f"01_manifests/manifest_{r}.json", "pre_tree_sha256": tree_sha(rm),
            "keeper_record_id": k, "keeper_original_name": RECS[k]["original_name"],
            "reason": f"同组 {gid}（{g['identity_key']}）{g['final_relation_class']}；{EXTRA_NOTE[gid]} 淘汰原因：{r} 是被保留件 {k} 覆盖的重复/较低优先级版本，详见 selection_evidence.json。",
        })

deferred = []
for gid in DEFER:
    g = GROUPS[gid]
    deferred.append({"group_id": gid, "identity_key": g["identity_key"], "directory_ids": g["directory_ids"].split(";"),
                     "original_names": [RECS[i]["original_name"] for i in g["directory_ids"].split(";")],
                     "reason": DEFER_REASON[gid]})

summary = {
    "candidate_groups": len(GROUPS),
    "decided_groups": len(KEEPERS_DECIDED := [x for x in GROUPS if x in KEEPER]),
    "deferred_groups": len(DEFER),
    "keepers": len(keepers),
    "removals": len(removals),
    "keeper_files": sum(x["file_count"] for x in keepers),
    "keeper_bytes": sum(x["total_bytes"] for x in keepers),
    "removal_files": sum(x["file_count"] for x in removals),
    "removal_bytes": sum(x["total_bytes"] for x in removals),
    "deferred_directories": sum(len(x["directory_ids"]) for x in deferred),
    "expected_source_directories_after_move": 765 - len(removals),
}

plan = {
    "schema": "yangchenchen-operation-plan-v1", "run_id": run_id, "created_at": NOW,
    "source": r"Z:\写真\Model\杨晨晨", "workspace": str(WS), "quarantine_root": quarantine_root,
    "allow_rename": False,
    "authorization": {"user_reply": "继续", "received_at": "2026-12-25T20:42:31+08:00",
                      "prior_offered_recommended_option": "同一主编号只保留一份（按完整度→真实画质→来源干净→包内信息→命名信息逐组选主；无法确定保留全部）",
                      "interpretation": "读取为同意按上一条询问的推荐方案继续；明确不能确定的冲突/取舍组仍保留。"},
    "baseline": {"original": "00_baseline/source_snapshot.json", "recheck_20261225": "00_baseline/source_snapshot_20261225.json",
                 "recheck_equal": True},
    "keepers": keepers, "removals": removals, "deferred": deferred, "summary": summary,
}
(WS / "02_plan" / "operation_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")

cols = ["action", "group_id", "record_id", "original_name", "original_path", "target_path", "file_count", "total_bytes", "reason"]
with (WS / "02_plan" / "operation_plan_dryrun.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
    for k in keepers:
        w.writerow({"action": "KEEP", "group_id": k["group"], "record_id": k["record_id"], "original_name": k["original_name"],
                    "original_path": k["original_path"], "target_path": k["original_path"], "file_count": k["file_count"],
                    "total_bytes": k["total_bytes"], "reason": k["keeper_selection_reason"]})
    for r in removals:
        w.writerow({"action": "QUARANTINE", "group_id": r["group"], "record_id": r["record_id"], "original_name": r["original_name"],
                    "original_path": r["original_path"], "target_path": r["quarantine_target"], "file_count": r["file_count"],
                    "total_bytes": r["total_bytes"], "reason": r["reason"]})
    for d in deferred:
        for rid in d["directory_ids"]:
            w.writerow({"action": "DEFER_KEEP", "group_id": d["group_id"], "record_id": rid,
                        "original_name": RECS[rid]["original_name"], "original_path": RECS[rid]["original_path"],
                        "target_path": "", "file_count": RECS[rid]["file_count"], "total_bytes": RECS[rid]["total_bytes"],
                        "reason": d["reason"]})

with (WS / "02_plan" / "deferred_groups.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["group_id", "identity_key", "directory_ids", "original_names", "reason"]); w.writeheader()
    for d in deferred: w.writerow(d)

print(json.dumps(summary, ensure_ascii=False, indent=1))
print("quarantine_root", quarantine_root)
print("wrote plan/selection evidence")
