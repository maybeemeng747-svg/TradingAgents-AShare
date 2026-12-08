// [SCORE-005C] stage_decision_ui
// 七阶段裁决展示视图模型（纯函数层）：把 SCORE-005A/B 后端载荷
// （playbook_stage_adjudication）翻译成 UI 可直接消费的标签/色调/去重列表。
// 原则：
//   - A 股红涨绿跌：进攻/买入向=红，退出/防风险向=绿，风控=琥珀，观察/未知=中性；
//   - FAIL-CLOSED 不洗白：FAILED/STALE 等显示具体状态文案，未知枚举原样透传；
//   - 不伪造：载荷缺失/空壳 → null（回退旧决策卡），缺失数量绝不补 0；
//   - 纯展示：不重算裁决、不改变任何决策字段语义。
import type { PlaybookStageAdjudication } from '@/types'

// ── 七阶段视图 ───────────────────────────────────────────────────────────────
// 与后端 PLAYBOOK_STAGE_LABELS 同源（tradingagents/tradeflow/playbook_contract.py）
export interface StageView {
    stage: string
    label: string
    chipClass: string
    known: boolean
}

const STAGE_VIEWS: Record<string, { label: string; chipClass: string }> = {
    observe: {
        label: '观察',
        chipClass: 'ring-1 bg-slate-100 text-slate-700 ring-slate-200 dark:bg-slate-700/50 dark:text-slate-300 dark:ring-slate-600',
    },
    // 进攻向（试错→确认→进攻）统一红系：利多/买入向
    trial: {
        label: '试错仓',
        chipClass: 'ring-1 bg-red-50 text-red-600 ring-red-200 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/30',
    },
    confirm: {
        label: '确认仓',
        chipClass: 'ring-1 bg-red-100 text-red-700 ring-red-200 dark:bg-red-500/20 dark:text-red-300 dark:ring-red-500/30',
    },
    attack: {
        label: '进攻仓',
        chipClass: 'ring-1 bg-red-100 text-red-700 ring-red-400 dark:bg-red-500/20 dark:text-red-200 dark:ring-red-500/50',
    },
    hold: {
        label: '持有',
        chipClass: 'ring-1 bg-blue-100 text-blue-700 ring-blue-200 dark:bg-blue-500/20 dark:text-blue-300 dark:ring-blue-500/30',
    },
    // 风控=琥珀（风险暴露警示）与 退出=绿（退出向/利空）可区分
    risk: {
        label: '风控',
        chipClass: 'ring-1 bg-amber-100 text-amber-700 ring-amber-300 dark:bg-amber-500/20 dark:text-amber-300 dark:ring-amber-500/40',
    },
    exit: {
        label: '退出',
        chipClass: 'ring-1 bg-green-100 text-green-700 ring-green-200 dark:bg-green-500/20 dark:text-green-300 dark:ring-green-500/30',
    },
}

export function stageView(stage: unknown): StageView {
    if (stage == null || stage === '') {
        return { stage: '', label: '阶段未知', chipClass: STAGE_VIEWS.observe.chipClass, known: false }
    }
    const key = String(stage).trim().toLowerCase()
    const view = STAGE_VIEWS[key]
    if (view) return { stage: key, label: view.label, chipClass: view.chipClass, known: true }
    // 未知阶段不伪造：原样透传 + 中性色
    return { stage: key, label: String(stage), chipClass: STAGE_VIEWS.observe.chipClass, known: false }
}

// ── 数据状态视图 ─────────────────────────────────────────────────────────────
// 词表与 SCORE-005B STAGE_DATA_STATUS_VALUES 对齐；未知值原样透传（neutral）。
export type DataStatusTone = 'danger' | 'warn' | 'neutral' | 'ok'

export interface DataStatusView {
    status: string
    label: string
    detail: string
    tone: DataStatusTone
    known: boolean
}

const DATA_STATUS_VIEWS: Record<string, { label: string; detail: string; tone: DataStatusTone }> = {
    fail_closed_resolver: {
        label: '裁决器异常',
        detail: '裁决过程发生异常，已按最保守方式处理（观察等待），请勿当作正常结论使用',
        tone: 'danger',
    },
    failed: {
        label: '裁决输入失败',
        detail: '关键输入查询失败，本次裁决基于不完整信息，结论可信度有限',
        tone: 'danger',
    },
    stale: {
        label: '输入数据过期',
        detail: '关键输入数据已过期，裁决基于过期信息，建议刷新后再看',
        tone: 'warn',
    },
    input_degraded: {
        label: '输入降级',
        detail: '部分输入数据不健康（缺失/非法），裁决结论可信度下降',
        tone: 'warn',
    },
    veto_missing: {
        label: '否决检查缺失',
        detail: '否决检查数据缺失，无法确认是否存在一票否决，按保守处理',
        tone: 'warn',
    },
    frozen_unknown: {
        label: '证据未知冻结',
        detail: '关键证据数量未知，当前阶段被冻结、不升级，等证据补齐后再看',
        tone: 'warn',
    },
    downgraded: {
        label: '阶段已降级',
        detail: '相比原阶段本次裁决已降级（证据减少/状态丢失等）',
        tone: 'warn',
    },
    ok: {
        label: '数据正常',
        detail: '',
        tone: 'ok',
    },
}

export function dataStatusView(status: unknown): DataStatusView {
    if (status == null || status === '') {
        return { status: '', label: '', detail: '', tone: 'neutral', known: false }
    }
    const key = String(status).trim()
    const view = DATA_STATUS_VIEWS[key.toLowerCase()]
    if (view) return { status: key, label: view.label, detail: view.detail, tone: view.tone, known: true }
    // 未知/历史枚举原样透传（SCORE-005B unsupported enum 契约），不洗白
    return { status: key, label: key, detail: '', tone: 'neutral', known: false }
}

// ── 原因码视图 ───────────────────────────────────────────────────────────────
export const REASON_TONE = {
    BLOCKED: 'blocked',
    WARN: 'warn',
    NEUTRAL: 'neutral',
} as const
export type ReasonTone = (typeof REASON_TONE)[keyof typeof REASON_TONE]

const BLOCKED_EXACT = new Set([
    'VETO_ACTIVE',
    'ENTRY_BLOCKED',
    'PORTFOLIO_BLOCKED',
    'REMOVED_FROM_RESEARCH_CANDIDATES',
    'VETO_CORE_THESIS_FALSIFIED',
])

const WARN_EXACT = new Set([
    'VETO_STRUCTURE_CONFLICT',
    'VETO_RESULT_MISSING',
    'VETO_ITEM_MALFORMED',
    'VETO_LIST_NOT_A_LIST',
    'VETO_BLOCKED_NOT_BOOL',
    'VETO_BLOCKED_VETOTES_INCONSISTENT',
    'STAGE_DOWNGRADED',
    'ALREADY_POSITION_STAGE_UNKNOWN',
    'CURRENT_PLAYBOOK_STAGE_INVALID',
])

export function reasonTone(code: string): ReasonTone {
    const upper = String(code).trim().toUpperCase()
    if (!upper) return REASON_TONE.NEUTRAL
    if (BLOCKED_EXACT.has(upper)) return REASON_TONE.BLOCKED
    // *_BLOCKED_BY_* / DEMUX_*_BLOCKED_BY_VETO：升级/减持被阻断 → 禁止新增风险向
    if (upper.includes('_BLOCKED_BY_')) return REASON_TONE.BLOCKED
    if (WARN_EXACT.has(upper)) return REASON_TONE.WARN
    if (upper.startsWith('STAGE_RESOLVER_ERROR:')) return REASON_TONE.WARN
    if (upper.startsWith('POSITION_UNKNOWN')) return REASON_TONE.WARN
    if (upper.endsWith('_UNKNOWN') || upper.endsWith('_INVALID')) return REASON_TONE.WARN
    return REASON_TONE.NEUTRAL
}

const REASON_CODE_LABELS: Record<string, string> = {
    SCORE_DOWN: '综合评分走低',
    RESEARCH_SCORE_NOT_HIGH: '研究分未达高分档',
    RESEARCH_SCORE_LOW: '研究分偏低',
    RESEARCH_SCORE_PARTIAL: '研究分部分缺失',
    RESEARCH_SCORE_UNKNOWN: '研究分未知',
    TIMING_NOT_READY: '入场时机未就绪',
    ENTRY_TIMING_UNKNOWN: '入场时机未知',
    ENTRY_TIMING_INVALID: '入场时机数据非法',
    PORTFOLIO_BLOCKED: '组合适配阻断',
    PORTFOLIO_ALLOWED_UNKNOWN: '组合放行状态未知',
    PORTFOLIO_ALLOWED_INVALID: '组合放行数据非法',
    HOLD_NO_RISK: '无风险暴露，按持有/观察处理',
    VETO_ACTIVE: '存在生效否决',
    VETO_NOTED: '否决已记录（未阻断）',
    VETO_CORE_THESIS_FALSIFIED: '核心投资逻辑已证伪',
    VETO_RESULT_MISSING: '否决结果缺失',
    VETO_STRUCTURE_CONFLICT: '否决数据结构冲突',
    VETO_BLOCKED_NOT_BOOL: '否决 blocked 字段非法',
    VETO_BLOCKED_VETOTES_INCONSISTENT: '否决 blocked 与否决列表不一致',
    VETO_ITEM_MALFORMED: '否决项格式非法',
    VETO_LIST_NOT_A_LIST: '否决列表格式非法',
    ENTRY_BLOCKED: '入场被禁止',
    REMOVED_FROM_RESEARCH_CANDIDATES: '已移出研究候选',
    POSITION_UNKNOWN_NO_POSITION_ACTION: '持仓未知，不给任何持仓动作',
    POSITION_STATUS_INVALID: '持仓状态数据非法',
    EXIT_MAPPED_TO_WAIT_NO_POSITION: '未持仓：退出按观察等待处理',
    EXIT_MAPPED_TO_WAIT_POSITION_UNKNOWN: '持仓未知：退出按观察等待处理',
    RISK_STAGE_REDUCE: '风控阶段：建议减持',
    STAGE_DOWNGRADED: '阶段已降级',
    STAGE_SUSTAINED: '阶段维持',
    STAGE_PROGRESSION: '阶段前进',
    SEQUENTIAL_CLAMP: '生命周期限速：一次只前进一步',
    ALREADY_POSITION_STAGE_UNKNOWN: '已持仓但阶段未知',
    CURRENT_PLAYBOOK_STAGE_INVALID: '当前阶段值非法',
    CONFIRM_EVIDENCE_INSUFFICIENT: '确认证据不足',
    CONFIRM_EVIDENCE_COUNT_UNKNOWN: '确认证据数量未知',
    CONFIRM_EVIDENCE_COUNT_INVALID: '确认证据数量非法',
    CONFIRM_STATUS_UNKNOWN: '确认状态未知',
    CONFIRM_STATUS_LOST: '确认状态丢失',
    RETREAT_CONDITION_UNKNOWN: '撤退条件未知',
    RETREAT_CONDITION_LOST: '撤退条件丢失',
    EVIDENCE_COUNT_UNKNOWN: '证据数量未知',
}

// 阻断者名称 → 中文（PROGRESSION/REDUCE_BLOCKED_BY_{NAME}）
const BLOCKER_LABELS: Record<string, string> = {
    RESEARCH: '研究',
    ENTRY_TIMING: '入场时机',
    PORTFOLIO: '组合适配',
    VETO: '否决',
}

function blockerLabel(raw: string): string {
    return BLOCKER_LABELS[raw.trim().toUpperCase()] || raw.trim().toLowerCase()
}

export function reasonLabel(code: string): string {
    const raw = String(code).trim()
    const upper = raw.toUpperCase()
    if (REASON_CODE_LABELS[upper]) return REASON_CODE_LABELS[upper]
    if (upper.startsWith('STAGE_RESOLVER_ERROR:')) {
        return `裁决器异常（${raw.slice('STAGE_RESOLVER_ERROR:'.length)}）`
    }
    if (upper.startsWith('LADDER_')) return `阶段梯子：${stageView(raw.slice('LADDER_'.length)).label}`
    if (upper.startsWith('CURRENT_STAGE_')) return `维持当前阶段：${stageView(raw.slice('CURRENT_STAGE_'.length)).label}`
    if (upper.startsWith('PROGRESSION_BLOCKED_BY_')) {
        return `升级被${blockerLabel(raw.slice('PROGRESSION_BLOCKED_BY_'.length))}阻断`
    }
    if (upper.startsWith('REDUCE_BLOCKED_BY_')) {
        return `减持被${blockerLabel(raw.slice('REDUCE_BLOCKED_BY_'.length))}阻断`
    }
    const demux = raw.match(/^DEMUX_(.+)_BLOCKED_BY_VETO$/i)
    if (demux) return `动作 ${demux[1]} 被否决阻断`
    // 未知码原样透传（不伪造语义）
    return raw
}

// ── 列表归一化 / 去重 ────────────────────────────────────────────────────────
export function dedupeStrings(values: unknown): string[] {
    if (!Array.isArray(values)) return []
    const out: string[] = []
    const seen = new Set<string>()
    for (const value of values) {
        if (value == null) continue
        const text = String(value).trim()
        if (!text || seen.has(text)) continue
        seen.add(text)
        out.push(text)
    }
    return out
}

// ── 载荷归一化 ───────────────────────────────────────────────────────────────
// 空/非字典/只有调试字段没有语义字段的载荷 → null（UI 回退旧渲染，不显示空壳）。
// [SCORE-006] research_score_integration_e2e
export const STAGE_SCORE_LABELS = {
    research_evidence_confidence: '证据可信度',
    thesis_quality: '投资逻辑',
    entry_timing: '入场时机',
    portfolio_fit: '账户适配',
} as const

export function normalizeAdjudication(raw: unknown): PlaybookStageAdjudication | null {
    if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) return null
    const source = raw as Record<string, unknown>
    const asText = (value: unknown): string | undefined =>
        typeof value === 'string' && value.trim() ? value.trim() : undefined

    const stageReasonCodes = dedupeStrings(source.stage_reason_codes)
    const upgradeConditions = dedupeStrings(source.upgrade_conditions)
    const downgradeConditions = dedupeStrings(source.downgrade_conditions)
    const invalidationConditions = dedupeStrings(source.invalidation_conditions)
    const unsupportedEnums = dedupeStrings(source.unsupported_enums)

    const hasSemanticContent = Boolean(
        asText(source.playbook_stage)
        || asText(source.playbook_action_label)
        || asText(source.execution_action)
        || stageReasonCodes.length
        || upgradeConditions.length
        || downgradeConditions.length
        || invalidationConditions.length,
    )
    if (!hasSemanticContent) return null

    const normalized: PlaybookStageAdjudication = {
        playbook_stage: asText(source.playbook_stage),
        playbook_action_label: asText(source.playbook_action_label),
        execution_action: asText(source.execution_action),
        stage_reason_codes: stageReasonCodes,
        upgrade_conditions: upgradeConditions,
        downgrade_conditions: downgradeConditions,
        invalidation_conditions: invalidationConditions,
        stage_data_status: asText(source.stage_data_status),
        unsupported_enums: unsupportedEnums.length ? unsupportedEnums : undefined,
    }
    if (source.score_cards && typeof source.score_cards === 'object' && !Array.isArray(source.score_cards)) {
        const rawScores = source.score_cards as Record<string, unknown>
        normalized.score_cards = Object.fromEntries(Object.keys(STAGE_SCORE_LABELS).map(key => {
            const score = rawScores[key]
            return [key, typeof score === 'number' && score >= 0 && score <= 100 ? score : null]
        }))
    }
    if (source.research_score_change && typeof source.research_score_change === 'object') {
        const change = source.research_score_change as Record<string, unknown>
        const delta: Record<string, number> = {}
        if (change.delta && typeof change.delta === 'object') {
            const rawDelta = change.delta as Record<string, unknown>
            for (const key of ['research_evidence_confidence', 'thesis_quality']) {
                const value = rawDelta[key]
                if (typeof value === 'number' && value >= -100 && value <= 100) delta[key] = value
            }
        }
        normalized.research_score_change = { delta, reasons: dedupeStrings(change.reasons) }
    }
    if (typeof source.version === 'number') normalized.version = source.version
    return normalized
}
