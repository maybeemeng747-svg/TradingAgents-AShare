# SCORE-005B 运行档案 — 七阶段字段 API 与持久化往返契约

- **任务卡**：docs/TASKS.md `### SCORE-005B: 七阶段字段 API 与持久化往返契约（P1）`
- **运行时间**：2026-10-19 19:00 cron（auto-dev-loop，周一到周六）
- **结果**：**done — round1 独立复审 PASS（2026-10-19）**
- **复审件**：docs/reviews/SCORE-005B-20261019-round1-PASS.txt

## 任务卡要点

- 为七阶段裁决结果补齐可选 API schema、报告持久化与读取往返，保证已裁决
  字段不在保存、列表、详情或重启后丢失，也不被读取层二次重算覆盖。
- 保存用 SCORE-005A 已算值；读取原样恢复，空/0/空数组/旧记录不错误回填。
- SQLite 兼容迁移只在隔离 fixture/temp DB 验证；未知旧枚举标记
  unknown/unsupported，不崩溃不纠正。

## 实现（OpenCode 执行，主控收口）

- `api/database.py`：ReportDB 新增 `playbook_stage_adjudication` JSON 投影列
  + `_add_col_if_missing` 增量迁移（旧行保持 NULL，不回填）+ to_dict。
- `api/services/report_service.py`：
  - REPORT_SUMMARY_COLUMNS 加入投影列（summary 查询 defer result_data 仍携带）。
  - `STAGE_ADJUDICATION_VERSION=1` + `stamp_stage_adjudication_version`：
    保存时加 version 戳；已存在 version（含旧值 0）原样保留。
  - `STAGE_DATA_STATUS_VALUES` + `mark_unsupported_stage_enums`：未知
    playbook_stage / stage_data_status 原样透传并加 `unsupported_enums`
    标记，不纠正、不崩溃。
  - `create_report` 更新/插入两路均投影到列；IntegrityError → rollback →
    单次重试收敛到更新路径（`_retry_on_duplicate` 守卫，防死循环）。
- `api/main.py`：ReportResponse / ReportSummaryResponse 增可选
  `playbook_stage_adjudication`；`_attach_report_data_blockers_for_response`
  只读镜像（列值优先，result_data 兜底迁移前旧行），零重算零回填存储。
- `tests/test_score005b_stage_persistence.py`：22 用例，全走 tmp_path 隔离库，
  显式断言不碰生产 DB；覆盖 create/read/list/restart 往返、旧 schema 迁移、
  旧记录、空数组、未知枚举、双线程并发重复保存、commit 失败无半行。

## 流程备注

- 实现由 OpenCode（zhipu/glm-5.3）执行，进程在门禁 2 复跑后被意外终止
  （运行事故，非代码问题）；代码完整留在工作区，主控独立复跑全部验收。
- 主控门禁复跑：新测试 22 passed / SCORE-005A 专项 284 passed /
  mapper+lifecycle+smoke 449 passed / 报告回归 311 passed + `git diff --check` 干净。
- 独立复审（opencode zhipu/glm-5.3 只读对抗）：实跑 22+371+90 测试全绿、
  grep 核实 `attach_report_stage_adjudication` 唯一调用点在 create_report、
  5 个自建 temp DB 探针。**VERDICT: PASS，无 P0/P1/P2**。

## 复审 P3 建议项（不阻塞，记为后续改进）

1. api/main.py 读取适配器 setattr 作用于 ORM 列属性会置脏（当前接线
   attach 后无 query/commit，get_db close 即回滚，生产行为无写入）；
   建议改用 `set_committed_value` 或响应 DTO。
2. `mark_unsupported_stage_enums` 对非字符串可哈希以外的 status
   （list/dict）会 TypeError；现写入者只产字符串，建议加 isinstance 守卫。
3. IntegrityError 重试路径重复执行完整 enrichment 链（结果确定性一致，
   无正确性影响，属冗余计算）。
4. 列表端点不套 `mark_unsupported_stage_enums`，与详情响应不一致
   （SCORE-005C 前端不应在列表视图依赖 unsupported 标记）。

## 状态

- SCORE-005B → done；SCORE-005C 按 A→B→C→D 串行依赖释放为 ready。
- 本轮收口提交在本地分支 `local/tradingagents-custom`，按规则不自动 push。
