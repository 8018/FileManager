# 鱼子酱写真去重 · 最终报告（2026-12-26）

- **源目录**：`Z:\写真\Model\鱼子酱`
- **工作区**：`C:\Users\Neo\code\FileManager\鱼子酱_去重_20261226`
- **run_id**：`yuzijiang_cleanup_20261226_2000`
- **状态**：已完成清理并通过最终只读复核（`03_logs/final_verification.json` 的 `all_passed=true`）。

## 一、最终结果

| 项目 | 操作前 | 操作后 | 变化 |
|---|---:|---:|---:|
| 一级目录 | 501 | **357** | **−144** |
| 文件 | 54,287 | **38,078** | **−16,209** |
| 字节 | 580,705,865,698 | **414,416,508,492** | **−166,289,357,206 B（约154.87 GiB）** |

- **候选**：103 组 / 251 个目录（约310.19 GiB）。基于图像内容全量 64 位 dHash（最近汉明距离≤6/64）连通分量，并结合本库 XiuRen / 内购 / 私购 / 私拍 / FEILIN 编号与标题线索。
- **本轮处理 102 组**：保留 **102 个主目录**（12,776 文件 / 162,157,519,989 B），并将 **144 个重复/较低优先级副本**（16,209 文件 / 166,289,357,206 B）先同盘隔离、全部重新 SHA-256 复核通过后永久清理。
- **保留待确认 1 组**：`YZJ-G024`（5 个目录：0117 / 0302 / 0353 / 0384 / 0496），因全量 dHash 显示组内不是一个统一图集（0117/0302/0353 与 0384/0496 两簇互相覆盖率仅0.4–0.89），整组未动。
- **其他 250 个未入候选目录未动**；顶层文件（含4个视频及2个AppleDouble）全部未动。**未改名**（保留件原名不变）。
- 选主规则：同一图集优先保留 **唯一 dHash 照片数最多（内容最完整）** 的目录；并列时以实测像素尺寸、JPEG量化表/bpp及来源干净破同分（30组并列取舍记录见 selection_evidence）。全量 dHash 核验中，除已隔离的 `YZJ-G024` 外，其余各组被淘汰成员到保留件的照片覆盖率均≥93.8%。

## 二、执行与复核

1. **快照/计划**：501 个一级目录基线 `00_baseline/source_snapshot.json`；计划 `02_plan/operation_plan.json` 及 `02_plan/plan_validation_precheck.json` 全项通过（102 保留 / 144 隔离；逐文件大小/mtime 与冻结 manifest 一致）。
2. **冻结 manifest**：251 个候选目录、29,587 个文件、333,060,602,040 B，全部逐文件 SHA-256，0 错误。
3. **W5 同盘隔离**：144 个目录 Z 盘同卷重命名至新隔离根 `Z:\写真\_去重隔离\鱼子酱_20261226_174256`，无跨盘拷贝/无内容改写。`03_logs/move_execution_summary.json`：MOVE_OK 144 / 16,209 / 166,289,357,206。
4. **W6 搬移后全量复核**：102 个保留目录（12,776 文件 / 162,157,519,989 B）与 144 个隔离副本（16,209 文件 / 166,289,357,206 B）全部重算 SHA-256、相对路径、大小、mtime；**102/102 + 144/144 全通过**。见 `03_logs/post_move_verification.json`。
5. **W7 永久清理**：仅删除隔离根内已通过 W6 的 144 个副本（16,209 文件 / 166,289,357,206 B）；仅解除隔离副本自身 1,111 个只读属性（记录于 `purge_receipt.json.readonly_cleared`）；隔离根及空父目录已移除。见 `03_logs/purge_receipt.json`。
6. **W8 最终复核**：对 102 个保留主目录（12,776 文件 / 162,157,519,989 B）与 5 个待确认目录（602 文件 / 4,613,724,845 B）全部重新 SHA-256，与原始 manifest 完全一致；357 个现行目录与“基线−144个已清理目录”集合一致，逐目录元数据与基线0差异；隔离区已清空。见 `03_logs/final_verification.json`。
7. 算术对账：501−144=**357** 个一级目录；54,287−16,209=**38,078** 文件；580,705,865,698−166,289,357,206=**414,416,508,492** B，与 `00_baseline/source_snapshot_final_20261226.json` 一致。

## 三、台账与明细索引

- **最终决策台账（501行）**：`04_reports/final_decision_ledger.csv`
- **144个清理项逐项依据（→保留件、选择/淘汰原因、文件/字节、manifest、复核/回执）**：`04_reports/final_cleanup_removals.csv`
- **102个保留主目录**：`04_reports/final_keepers.csv`
- **待确认组**：`04_reports/deferred_after_cleanup.csv`
- 汇总：`04_reports/final_summary.json`
- 选择证据：`01_evidence/selection_evidence.json`；候选组：`01_evidence/candidate_groups.json`；全量 dHash：`01_evidence/dhash_candidate.csv`；尺寸/画质：`01_evidence/image_dimensions_candidate.csv`
- 冻结 manifest：`01_manifests/manifest_<record_id>.json`；复核与日志：`03_logs/final_verification.json`、`post_move_verification.json`、`purge_receipt.json`、`operation_log.jsonl`
- **下一轮基线**：`00_baseline/source_snapshot_final_20261226.json`（357个现行一级目录）。
