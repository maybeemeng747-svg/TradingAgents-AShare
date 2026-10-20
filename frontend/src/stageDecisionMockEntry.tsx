// [SCORE-005C] stage_decision_ui — 离线 mock UI 验收入口：SCORE-005A mapper
// 真实输出形态的 fixture 渲染七阶段裁决各状态。不调用任何 API、不联网。
// 验收截图用开发辅助文件（UI-014-R1 evidenceMockEntry 同款先例）。
import { createRoot } from 'react-dom/client'

import './index.css'
import DecisionCard from './components/DecisionCard'
import StageDecisionPanel from './components/StageDecisionPanel'
import type { PlaybookStageAdjudication } from './types'

// ── fixture：与 playbook_stage_mapper 输出契约同构（仅展示用） ────────────────
const vetoBlockedAttack: PlaybookStageAdjudication = {
    playbook_stage: 'attack',
    playbook_action_label: '进攻仓',
    execution_action: 'WAIT',
    stage_reason_codes: [
        'VETO_ACTIVE',
        'ENTRY_BLOCKED',
        'PROGRESSION_BLOCKED_BY_PORTFOLIO',
        'RESEARCH_SCORE_NOT_HIGH',
    ],
    upgrade_conditions: ['组合适配阻断解除后可继续升级'],
    downgrade_conditions: [],
    invalidation_conditions: ['高赔率窗口撤退条件触发则降回确认仓'],
    stage_data_status: 'veto_missing',
    input_status: { research_card: 'ok', entry_timing_card: 'ok', portfolio_fit_card: 'ok', veto_result: 'missing', position: 'ok', current_stage: 'missing' },
    version: 1,
}

const failedObserve: PlaybookStageAdjudication = {
    playbook_stage: 'observe',
    playbook_action_label: '观察',
    execution_action: 'WAIT',
    stage_reason_codes: ['RESEARCH_SCORE_UNKNOWN', 'ENTRY_TIMING_UNKNOWN', 'HOLD_NO_RISK'],
    upgrade_conditions: ['产业/客户订单/业绩至少两类证据增强后可升确认仓'],
    downgrade_conditions: [],
    invalidation_conditions: [],
    stage_data_status: 'failed',
    input_status: { research_card: 'failed', entry_timing_card: 'missing', portfolio_fit_card: 'ok', veto_result: 'missing', position: 'unknown', current_stage: 'missing' },
    version: 1,
}

const staleTrial: PlaybookStageAdjudication = {
    playbook_stage: 'trial',
    playbook_action_label: '试错仓',
    execution_action: 'ENTER',
    stage_reason_codes: ['LADDER_TRIAL', 'TIMING_NOT_READY'],
    upgrade_conditions: ['出现高赔率窗口且已有明确撤退条件后可升进攻仓'],
    downgrade_conditions: ['试错止损即降回观察'],
    invalidation_conditions: [],
    stage_data_status: 'stale',
    input_status: { research_card: 'ok', entry_timing_card: 'stale', portfolio_fit_card: 'ok', veto_result: 'missing', position: 'ok', current_stage: 'ok' },
    version: 1,
}

const heldRiskReduce: PlaybookStageAdjudication = {
    playbook_stage: 'risk',
    playbook_action_label: '风控',
    execution_action: 'REDUCE',
    stage_reason_codes: ['RISK_STAGE_REDUCE', 'SCORE_DOWN', 'STAGE_DOWNGRADED'],
    upgrade_conditions: [],
    downgrade_conditions: ['风险解除后回到持有'],
    invalidation_conditions: ['核心投资逻辑证伪则退出'],
    stage_data_status: 'ok',
    input_status: { research_card: 'ok', entry_timing_card: 'ok', portfolio_fit_card: 'ok', veto_result: 'missing', position: 'ok', current_stage: 'ok' },
    version: 1,
}

const exitNoPosition: PlaybookStageAdjudication = {
    playbook_stage: 'exit',
    playbook_action_label: '退出',
    execution_action: 'WAIT',
    stage_reason_codes: ['VETO_CORE_THESIS_FALSIFIED', 'EXIT_MAPPED_TO_WAIT_NO_POSITION', 'REMOVED_FROM_RESEARCH_CANDIDATES'],
    upgrade_conditions: [],
    downgrade_conditions: [],
    invalidation_conditions: [],
    stage_data_status: 'ok',
    input_status: { research_card: 'ok', entry_timing_card: 'ok', portfolio_fit_card: 'ok', veto_result: 'ok', position: 'ok', current_stage: 'missing' },
    version: 1,
}

const legacyUnknown: PlaybookStageAdjudication = {
    playbook_stage: 'hold',
    playbook_action_label: '持有',
    execution_action: 'HOLD',
    stage_reason_codes: ['HOLD_NO_RISK', 'CURRENT_STAGE_HOLD'],
    upgrade_conditions: [],
    downgrade_conditions: [],
    invalidation_conditions: [],
    stage_data_status: 'some_legacy_status',
    unsupported_enums: ['stage_data_status'],
    version: 0,
}

function MockPage() {
    return (
        <div className="min-h-screen bg-slate-100 p-6 dark:bg-slate-950">
            <header className="mb-4">
                <h1 className="text-lg font-bold text-slate-900 dark:text-slate-100">
                    [SCORE-005C] 七阶段裁决前端展示 · 离线 mock（fixture 驱动，零网络）
                </h1>
                <p className="text-xs text-slate-500">报告详情决策卡与候选详情共用 StageDecisionPanel</p>
            </header>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                <DecisionCard
                    symbol="600519.SH"
                    name="贵州茅台"
                    decision="buy"
                    confidence={72}
                    targetPrice={1888}
                    stopLoss={1620}
                    actionLabel="等待触发"
                    researchDirection="偏多"
                    executionAction="WAIT"
                    stageAdjudication={vetoBlockedAttack}
                />
                <DecisionCard
                    symbol="300750.SZ"
                    name="宁德时代"
                    decision="watch"
                    confidence={41}
                    actionLabel="数据不足观察"
                    researchDirection="中性"
                    executionAction="WAIT"
                    stageAdjudication={failedObserve}
                />
                <DecisionCard
                    symbol="002594.SZ"
                    name="比亚迪"
                    decision="buy"
                    confidence={66}
                    targetPrice={312}
                    stopLoss={265}
                    actionLabel="条件入场"
                    researchDirection="偏多"
                    executionAction="ENTER"
                    stageAdjudication={staleTrial}
                />
                <DecisionCard
                    symbol="601318.SH"
                    name="中国平安"
                    decision="reduce"
                    confidence={58}
                    actionLabel="条件减仓"
                    researchDirection="偏空"
                    executionAction="REDUCE"
                    stageAdjudication={heldRiskReduce}
                />
                <DecisionCard
                    symbol="688981.SH"
                    name="中芯国际"
                    decision="sell"
                    confidence={63}
                    actionLabel="回避"
                    researchDirection="看空"
                    executionAction="WAIT"
                    stageAdjudication={exitNoPosition}
                />
                <DecisionCard
                    symbol="600036.SH"
                    name="招商银行"
                    decision="hold"
                    confidence={55}
                    actionLabel="持有"
                    researchDirection="中性"
                    executionAction="HOLD"
                    stageAdjudication={legacyUnknown}
                />
            </div>
            {/* TradeFlow 候选详情 drawer 内的同款面板（独立使用形态） */}
            <section className="mt-6 max-w-md">
                <h2 className="mb-2 text-sm font-semibold text-slate-700 dark:text-slate-300">
                    候选详情 drawer 内面板（同组件复用）
                </h2>
                <StageDecisionPanel adjudication={vetoBlockedAttack} />
            </section>
        </div>
    )
}

createRoot(document.getElementById('root')!).render(<MockPage />)
