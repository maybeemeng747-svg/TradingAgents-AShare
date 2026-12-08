// [SCORE-005C] stage_decision_ui
// 七阶段裁决共享展示组件：报告详情（DecisionCard）与 TradeFlow 候选详情
// （TradeFlowCandidateDrawer）共用，避免两处复制粘贴。
//
// 展示原则（任务卡 SCORE-005C）：
//   1. 主视觉优先 playbook_action_label + 当前阶段；底层 execution_action
//      只作小号等宽标签——展示的是裁决与理由，不是下单引导。
//   2. A 股红涨绿跌：进攻向=红、退出=绿、风控=琥珀、观察/未知=中性；
//      risk 与 exit 与「禁止新增风险」（绿色阻断 chips）可区分。
//   3. 载荷缺失/空壳 → 不渲染（回退旧决策卡，不显示空壳）；
//      FAILED/STALE/unknown 显示具体状态文案，绝不统一写「数据不足观察」。
//   4. 系统调试字段（input_status 明细、version、unsupported_enums 明细）
//      不整段倾倒：unsupported_enums 只给一条中性提示。
import { AlertCircle } from 'lucide-react'

import type { PlaybookStageAdjudication } from '@/types'
import {
    dataStatusView,
    normalizeAdjudication,
    reasonLabel,
    reasonTone,
    stageView,
    STAGE_SCORE_LABELS,
} from '@/utils/stageDecision'

interface StageDecisionPanelProps {
    // 后端 Dict[str, Any]，容忍任意形状；由 normalizeAdjudication 归一化
    adjudication?: PlaybookStageAdjudication | unknown | null
}

const REASON_TONE_CHIP_CLASS: Record<string, string> = {
    // 绿色 = 退出向 / 禁止新增风险（与 A 股「利空=绿」直觉一致）
    blocked: 'bg-green-50 text-green-700 ring-green-200 dark:bg-green-500/10 dark:text-green-300 dark:ring-green-500/30',
    warn: 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/30',
    neutral: 'bg-slate-50 text-slate-600 ring-slate-200 dark:bg-slate-700/40 dark:text-slate-300 dark:ring-slate-600',
}

const EXECUTION_ACTION_CLASS: Record<string, string> = {
    WAIT: 'bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-300',
    ENTER: 'bg-red-100 text-red-600 dark:bg-red-500/20 dark:text-red-400',
    HOLD: 'bg-blue-100 text-blue-600 dark:bg-blue-500/20 dark:text-blue-400',
    REDUCE: 'bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-400',
    EXIT: 'bg-green-100 text-green-700 dark:bg-green-500/20 dark:text-green-400',
}

const STATUS_TONE_CLASS: Record<string, string> = {
    danger: 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-500/30',
    warn: 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/30',
    neutral: 'bg-slate-50 text-slate-600 ring-slate-200 dark:bg-slate-700/40 dark:text-slate-300 dark:ring-slate-600',
}

interface ConditionGroup {
    title: string
    items: string[]
    itemClass: string
}

export default function StageDecisionPanel({ adjudication }: StageDecisionPanelProps) {
    const view = normalizeAdjudication(adjudication)
    // 缺失/空壳：不渲染任何东西，由外层旧决策卡兜底
    if (!view) return null

    const stage = stageView(view.playbook_stage)
    const actionLabel = view.playbook_action_label || stage.label
    const status = dataStatusView(view.stage_data_status)
    const unsupported = view.unsupported_enums || []

    const reasonCodes = view.stage_reason_codes || []
    const conditionGroups: ConditionGroup[] = [
        {
            title: '升级条件',
            items: view.upgrade_conditions || [],
            // 升级 = 利多向 → 红系点缀
            itemClass: 'text-red-600 dark:text-red-300',
        },
        {
            title: '降级 / 风险条件',
            items: view.downgrade_conditions || [],
            itemClass: 'text-amber-600 dark:text-amber-300',
        },
        {
            title: '证伪 / 退出条件',
            items: view.invalidation_conditions || [],
            // 证伪/退出 = 利空向 → 绿系
            itemClass: 'text-green-600 dark:text-green-300',
        },
    ].filter(group => group.items.length > 0)
    const hasConditions = conditionGroups.length > 0

    return (
        <div
            data-testid="stage-decision-panel"
            className="min-w-0 rounded-xl bg-slate-50 p-3 ring-1 ring-slate-200 dark:bg-slate-800/50 dark:ring-slate-700"
        >
            {/* 主视觉：阶段 + 动作语义；底层 execution_action 只作小标签 */}
            <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-slate-500 dark:text-slate-400">当前阶段</span>
                <span
                    data-testid="stage-chip"
                    className={`inline-flex max-w-full items-center rounded-full px-2.5 py-0.5 text-sm font-semibold ring-1 ${stage.chipClass}`}
                >
                    {stage.label}
                </span>
                <span
                    data-testid="stage-action-label"
                    className="max-w-full text-sm font-semibold break-words text-slate-900 dark:text-slate-100"
                >
                    {actionLabel}
                </span>
                {view.execution_action && (
                    <span
                        data-testid="stage-execution-action"
                        className={`max-w-full rounded px-1.5 py-0.5 font-mono text-[10px] ${
                            EXECUTION_ACTION_CLASS[view.execution_action.toUpperCase()]
                            || 'bg-slate-100 text-slate-500 dark:bg-slate-700 dark:text-slate-400'
                        }`}
                        title="底层兼容动作（非下单指令）"
                    >
                        {view.execution_action}
                    </span>
                )}
            </div>

            {view.score_cards && (
                <dl className="mt-2 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4" aria-label="四卡评分">
                    {Object.entries(STAGE_SCORE_LABELS).map(([key, label]) => {
                        const score = view.score_cards?.[key]
                        const delta = view.research_score_change?.delta?.[key]
                        return (
                            <div key={key}>
                                <dt className="text-slate-500 dark:text-slate-400">{label}</dt>
                                <dd>
                                    {score == null ? '缺数据' : score.toLocaleString('zh-CN', { maximumFractionDigits: 2 })}
                                    {delta != null && (
                                        <span className="ml-1 text-slate-500 dark:text-slate-400">
                                            ({delta > 0 ? '+' : ''}{delta.toLocaleString('zh-CN', { maximumFractionDigits: 2 })})
                                        </span>
                                    )}
                                </dd>
                            </div>
                        )
                    })}
                </dl>
            )}
            {!!view.research_score_change?.reasons?.length && (
                <ul aria-label="研究分变化原因" className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                    {view.research_score_change.reasons.map(reason => <li key={reason}>{reason}</li>)}
                </ul>
            )}

            {/* 具体数据状态横幅：FAILED/STALE/未知枚举各说各话，不统一「数据不足观察」 */}
            {status.tone !== 'ok' && status.status && (
                <div
                    data-testid="stage-data-status"
                    className={`mt-2 flex items-start gap-1.5 rounded-lg px-2 py-1.5 ring-1 ${STATUS_TONE_CLASS[status.tone] || STATUS_TONE_CLASS.neutral}`}
                >
                    <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <div className="min-w-0">
                        <span className="text-xs font-semibold break-words">{status.label}</span>
                        {status.detail && (
                            <p className="text-[11px] leading-4 break-words opacity-80">{status.detail}</p>
                        )}
                    </div>
                </div>
            )}
            {/* SCORE-005B 未知历史枚举提示：一条中性说明，不倾倒明细 */}
            {unsupported.length > 0 && (
                <span
                    data-testid="stage-unsupported-note"
                    className="mt-2 inline-block max-w-full rounded bg-slate-100 px-2 py-0.5 text-[11px] break-words text-slate-500 ring-1 ring-slate-200 dark:bg-slate-700/40 dark:text-slate-400 dark:ring-slate-600"
                >
                    载荷含 {unsupported.length} 处未知历史字段，已按原样保留、按未知处理
                </span>
            )}

            {/* 原因 chips：去重 + 分桶着色 */}
            {reasonCodes.length > 0 && (
                <div data-testid="stage-reason-row" className="mt-2 flex flex-wrap items-center gap-1.5">
                    {reasonCodes.map(code => (
                        <span
                            key={code}
                            data-testid="stage-reason-chip"
                            className={`inline-flex max-w-full items-center rounded-full px-2 py-0.5 text-[11px] font-medium break-words ring-1 ${
                                REASON_TONE_CHIP_CLASS[reasonTone(code)] || REASON_TONE_CHIP_CLASS.neutral
                            }`}
                            title={code}
                        >
                            {reasonLabel(code)}
                        </span>
                    ))}
                </div>
            )}

            {/* 升级/降级/证伪条件：折叠去重，按重要性分组 */}
            {hasConditions && (
                <details className="mt-2 min-w-0">
                    <summary
                        data-testid="stage-conditions-summary"
                        className="cursor-pointer select-none text-xs font-medium text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-300"
                    >
                        升级 / 降级 / 证伪条件
                    </summary>
                    <div className="mt-1.5 space-y-1.5">
                        {conditionGroups.map(group => (
                            <div key={group.title}>
                                <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">{group.title}</div>
                                <ul className="mt-0.5 space-y-0.5">
                                    {group.items.map(item => (
                                        <li
                                            key={item}
                                            className={`text-[11px] leading-4 break-words whitespace-normal ${group.itemClass}`}
                                        >
                                            · {item}
                                        </li>
                                    ))}
                                </ul>
                            </div>
                        ))}
                    </div>
                </details>
            )}
        </div>
    )
}
