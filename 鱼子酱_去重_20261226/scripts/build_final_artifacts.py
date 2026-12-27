# -*- coding: utf-8 -*-
import csv,json
from datetime import datetime,timedelta,timezone
from pathlib import Path
WS=Path(__file__).resolve().parent.parent; TZ=timezone(timedelta(hours=8)); NOW=datetime.now(TZ).isoformat(timespec='seconds')
P=json.loads((WS/'02_plan/operation_plan.json').read_text(encoding='utf-8')); B=json.loads((WS/'00_baseline/source_snapshot.json').read_text(encoding='utf-8'))
C=json.loads((WS/'01_evidence/candidate_groups.json').read_text(encoding='utf-8')); FV=json.loads((WS/'03_logs/final_verification.json').read_text(encoding='utf-8')); PUR=json.loads((WS/'03_logs/purge_receipt.json').read_text(encoding='utf-8'))
R={x['record_id']:x for x in B['records']}; GRP=C['record_to_group']; G={g['group_id']:g for g in C['groups']}; K={x['record_id']:x for x in P['keepers']}; REM={x['record_id']:x for x in P['removals']}; DEF={i:d for d in P['deferred'] for i in d['directory_ids']}
RUN=P['run_id']; ts=NOW
cols=['record_id','group_id','identity_key','identity_type','original_directory_name','original_path','original_file_count','original_total_bytes','final_status','current_directory_name','batch_id','action','keeper_record_id','reason','verification_file','timestamp']
led=[]
for rec in B['records']:
 rid=rec['record_id']; gid=GRP.get(rid,''); g=G.get(gid)
 base={'record_id':rid,'group_id':gid,'identity_key':gid,'identity_type':'同图集/同编号候选' if g else '', 'original_directory_name':rec['original_name'],'original_path':rec['original_path'],'original_file_count':rec['file_count'],'original_total_bytes':rec['total_bytes'],'timestamp':ts,'batch_id':RUN}
 if rid in K:
  base.update({'final_status':'保留主目录（原名未改）','current_directory_name':rec['original_name'],'action':'KEEP','keeper_record_id':rid,'reason':'保留件：'+K[rid]['selection_reason'],'verification_file':'03_logs/final_verification.json'})
 elif rid in REM:
  base.update({'final_status':'已由本批永久清理','current_directory_name':'','action':'QUARANTINE_THEN_PURGE','keeper_record_id':REM[rid]['keeper_record_id'],'reason':'淘汰：'+REM[rid]['reason'],'verification_file':'03_logs/purge_receipt.json'})
 elif rid in DEF:
  base.update({'final_status':'待用户确认，保留未处理','current_directory_name':rec['original_name'],'action':'DEFER_KEEP','keeper_record_id':'','reason':'待确认保留：'+DEF[rid]['reason'],'verification_file':'03_logs/final_verification.json'})
 else:
  base.update({'final_status':'未列入范围/未命中候选，保留未动','current_directory_name':rec['original_name'],'action':'NONE','keeper_record_id':'','reason':'未命中同图集候选证据，保持原样。','verification_file':'00_baseline/source_snapshot_final_20261226.json'})
 led.append(base)
with (WS/'04_reports/final_decision_ledger.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=cols);w.writeheader();w.writerows(led)
# cleanup mapping
cols2=['group_id','removed_record_id','removed_original_name','removed_file_count','removed_total_bytes','keeper_record_id','keeper_original_name','keeper_canonical_name','identity_basis','keeper_selection_reason','removed_why','pre_move_manifest','post_move_verification','deletion_receipt']
out=[]
for r in P['removals']:
 out.append({'group_id':r['group'],'removed_record_id':r['record_id'],'removed_original_name':r['original_name'],'removed_file_count':r['file_count'],'removed_total_bytes':r['total_bytes'],'keeper_record_id':r['keeper_record_id'],'keeper_original_name':r['keeper_original_name'],'keeper_canonical_name':r['keeper_original_name'],'identity_basis':'全量dHash同图集；'+r['group'],'keeper_selection_reason':K[r['keeper_record_id']]['selection_reason'],'removed_why':r['reason'],'pre_move_manifest':r['pre_manifest'],'post_move_verification':'03_logs/post_move_verification.json','deletion_receipt':'03_logs/purge_receipt.json#'+r['record_id']})
with (WS/'04_reports/final_cleanup_removals.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=cols2);w.writeheader();w.writerows(out)
cols3=['group_id','record_id','original_name','original_path','file_count','total_bytes','selection_reason','verification_file']
with (WS/'04_reports/final_keepers.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=cols3);w.writeheader()
 for k in P['keepers']: w.writerow({'group_id':k['group'],'record_id':k['record_id'],'original_name':k['original_name'],'original_path':k['original_path'],'file_count':k['file_count'],'total_bytes':k['total_bytes'],'selection_reason':k['selection_reason'],'verification_file':'03_logs/final_verification.json'})
with (WS/'04_reports/deferred_after_cleanup.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['group_id','directory_ids','original_names','reason']);w.writeheader()
 for d in P['deferred']: w.writerow({'group_id':d['group_id'],'directory_ids':';'.join(d['directory_ids']),'original_names':' || '.join(d['original_names']),'reason':d['reason']})
s={'generated_at':ts,'run_id':RUN,'source':P['source'],'baseline':{'directories':501,'files':B['totals']['file_count'],'bytes':B['totals']['total_bytes']},'final':{'directories':357,'files':FV['summary']['final_files'],'bytes':FV['summary']['final_bytes']},'removed':{'directories':len(P['removals']),'files':P['summary']['removal_files'],'bytes':P['summary']['removal_bytes']},'keepers':{'directories':len(P['keepers']),'files':P['summary']['keeper_files'],'bytes':P['summary']['keeper_bytes']},'deferred':{'groups':len(P['deferred']),'directories':P['summary']['deferred_directories']},'non_candidates_directories':250,'candidate_groups':len(G),'decided_groups':len(K),'all_final_verification_passed':FV['all_passed'],'readonly_attributes_cleared':PUR['summary']['readonly_attributes_cleared']}
(WS/'04_reports/final_summary.json').write_text(json.dumps(s,ensure_ascii=False,indent=1),encoding='utf-8');print(json.dumps(s,ensure_ascii=False,indent=1))
# also copy candidate groups as final structure
(WS/'01_evidence/final_candidate_groups.json').write_text(json.dumps({'groups':[dict(g,identity_key=g['group_id'],final_relation_class='全量dHash同图集候选' if g['group_id']!='YZJ-G024' else '混合图集，保留待确认') for g in C['groups']],'record_to_group':GRP},ensure_ascii=False,indent=1),encoding='utf-8')
