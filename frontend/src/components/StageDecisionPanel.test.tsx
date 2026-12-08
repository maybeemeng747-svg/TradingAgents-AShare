// @vitest-environment jsdom
// [SCORE-005C] stage_decision_ui — 七阶段裁决展示组件回归。
// 覆盖任务卡验收矩阵：七阶段各 stage 渲染、持仓/未持仓两态、veto 场景、
// 多条件去重、旧报告（无新字段）回退旧卡、FAILED/STALE 具体状态、
// 快速切股慢响应竞态（A→B）、窄屏不溢出（样式约束断言）。
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'

import DecisionCard from '@/components/DecisionCard'
import StageDecisionPanel from '@/components/StageDecisionPanel'
import TradeFlowCandidateDrawer from '@/components/TradeFlowCandidateDrawer'
import { api } from '@/services/api'
import type {
    AnalysisReport,
    PlaybookStageAdjudication,
    TradeFlowCandidateItem,
} from '@/types'

function makeAdjudication(overrides: Record<string, unknown> = {}): PlaybookStageAdjudication {
    return {
        playbook_stage: 'observe',
        playbook_action_label: '观察',
        execution_action: 'WAIT',
        stage_reason_codes: ['RESEARCH_SCORE_NOT_HIGH', 'HOLD_NO_RISK'],
        upgrade_conditions: [],
        downgrade_conditions: [],
        invalidation_conditions: [],
        stage_data_status: 'ok',
        input_status: {
            research_card: 'ok',
            entry_timing_card: 'ok',
            portfolio_fit_card: 'ok',
            veto_result: 'missing',
            position: 'ok',
            current_stage: 'missing',
        },
        version: 1,
        ...overrides,
    }
}

const SEVEN_STAGES: Array<[string, string, string]> = [
    ['observe', '观察', 'WAIT'],
    ['trial', '试错仓', 'ENTER'],
    ['confirm', '确认仓', 'ENTER'],
    ['attack', '进攻仓', 'ENTER'],
    ['hold', '持有', 'HOLD'],
    ['risk', '风控', 'REDUCE'],
    ['exit', '退出', 'EXIT'],
]

afterEach(cleanup)

describe('StageDecisionPanel', () => {
    it('shows four separate scores, valid zero, missing values and research delta', () => {
        render(<StageDecisionPanel adjudication={makeAdjudication({
            score_cards: {
                research_evidence_confidence: 93,
                thesis_quality: 40.87,
                entry_timing: 0,
                portfolio_fit: null,
            },
            research_score_change: {
                delta: { thesis_quality: -3.26 },
                reasons: ['证据质量下调'],
            },
        })} />)
        expect(screen.getByText('93')).toBeTruthy()
        expect(screen.getByText('40.87')).toBeTruthy()
        expect(screen.getByText('(-3.26)')).toBeTruthy()
        expect(screen.getByText('0')).toBeTruthy()
        expect(screen.getByText('缺数据')).toBeTruthy()
        expect(screen.getByText('证据质量下调')).toBeTruthy()
    })

    it.each(SEVEN_STAGES)('七阶段 %s 渲染阶段标签「%s」+ 底层动作 %s 小标签', (stage, label, action) => {
        const { container } = render(
            <StageDecisionPanel adjudication={makeAdjudication({
                playbook_stage: stage,
                playbook_action_label: label,
                execution_action: action,
                stage_reason_codes: [],
            })} />,
        )
        expect(screen.getByTestId('stage-chip').textContent).toBe(label)
        expect(screen.getByTestId('stage-action-label').textContent).toBe(label)
        const execTag = screen.getByTestId('stage-execution-action')
        expect(execTag.textContent).toBe(action)
        // 底层 execution_action 只作小标签：小号 + 等宽字体，不抢主视觉
        expect(execTag.className).toContain('font-mono')
        expect(execTag.className).toContain('text-[10px]')
        // A 股红涨绿跌：进攻向=红、退出=绿、持有=蓝、风控=琥珀、观察=中性
        if (['trial', 'confirm', 'attack'].includes(stage)) expect(container.innerHTML).toContain('red')
        if (stage === 'exit') expect(container.innerHTML).toContain('green')
        if (stage === 'hold') expect(container.innerHTML).toContain('blue')
        if (stage === 'risk') expect(container.innerHTML).toContain('amber')
    })

    it('持仓/未持仓两态：未持仓退出降级为观察等待，持仓风控给出减持', () => {
        // 未持仓：exit 阶段被映射为 WAIT（后端 EXIT_MAPPED_TO_WAIT_NO_POSITION）
        const exitNoPosition = makeAdjudication({
            playbook_stage: 'exit',
            playbook_action_label: '退出',
            execution_action: 'WAIT',
            stage_reason_codes: [
                'VETO_CORE_THESIS_FALSIFIED',
                'EXIT_MAPPED_TO_WAIT_NO_POSITION',
                'REMOVED_FROM_RESEARCH_CANDIDATES',
            ],
        })
        const { unmount } = render(<StageDecisionPanel adjudication={exitNoPosition} />)
        expect(screen.getByTestId('stage-execution-action').textContent).toBe('WAIT')
        expect(screen.getByText('未持仓：退出按观察等待处理')).toBeTruthy()
        expect(screen.queryByText(/REDUCE/)).toBeNull()
        unmount()

        // 已持仓：risk 阶段 REDUCE
        const riskHeld = makeAdjudication({
            playbook_stage: 'risk',
            playbook_action_label: '风控',
            execution_action: 'REDUCE',
            stage_reason_codes: ['RISK_STAGE_REDUCE', 'SCORE_DOWN'],
            downgrade_conditions: ['风险解除后回到持有'],
            invalidation_conditions: ['核心逻辑证伪则退出'],
        })
        render(<StageDecisionPanel adjudication={riskHeld} />)
        expect(screen.getByTestId('stage-execution-action').textContent).toBe('REDUCE')
        expect(screen.getByText('风控阶段：建议减持')).toBeTruthy()
    })

    it('veto 场景：阻断类原因以绿色（禁止新增风险）区分展示', () => {
        render(
            <StageDecisionPanel adjudication={makeAdjudication({
                playbook_stage: 'attack',
                playbook_action_label: '进攻仓',
                execution_action: 'WAIT',
                stage_reason_codes: ['VETO_ACTIVE', 'ENTRY_BLOCKED', 'PROGRESSION_BLOCKED_BY_PORTFOLIO'],
                stage_data_status: 'veto_missing',
            })} />,
        )
        const vetoChip = screen.getByText('存在生效否决')
        const entryChip = screen.getByText('入场被禁止')
        for (const chip of [vetoChip, entryChip]) {
            expect(chip.className).toContain('green')
            expect(chip.className).not.toContain('red')
        }
        // 升级阻断直接体现在原因 chip（前缀码翻译），非系统调试字段
        expect(screen.getByText('升级被组合适配阻断')).toBeTruthy()
    })

    it('多条件去重：重复原因码与重复条件只显示一次，条件区默认折叠', () => {
        render(
            <StageDecisionPanel adjudication={makeAdjudication({
                stage_reason_codes: ['SCORE_DOWN', 'SCORE_DOWN', ' SCORE_DOWN '],
                upgrade_conditions: ['证据增强后升级', '证据增强后升级'],
                downgrade_conditions: [],
                invalidation_conditions: [],
            })} />,
        )
        expect(screen.getAllByText('综合评分走低')).toHaveLength(1)
        // details 原生折叠：初始未展开（collapsed by default）
        const details = screen.getByTestId('stage-conditions-summary').closest('details')
        expect(details).toBeTruthy()
        expect(details!.open).toBe(false)
        // jsdom 渲染 details 子内容：去重后只有一条（li 文本含「· 」前缀）
        expect(screen.getAllByText('证据增强后升级', { exact: false })).toHaveLength(1)
    })

    it('FAILED/STALE 显示具体状态文案，不统一写「数据不足观察」', () => {
        const failed = render(
            <StageDecisionPanel adjudication={makeAdjudication({
                stage_reason_codes: ['RESEARCH_SCORE_UNKNOWN', 'ENTRY_TIMING_UNKNOWN', 'HOLD_NO_RISK'],
                stage_data_status: 'failed',
            })} />,
        )
        expect(screen.getByTestId('stage-data-status').textContent).toContain('裁决输入失败')
        expect(failed.container.textContent).not.toContain('数据不足观察')
        cleanup()

        render(
            <StageDecisionPanel adjudication={makeAdjudication({
                stage_reason_codes: ['RESEARCH_SCORE_UNKNOWN'],
                stage_data_status: 'stale',
            })} />,
        )
        expect(screen.getByTestId('stage-data-status').textContent).toContain('输入数据过期')
        expect(screen.getByTestId('stage-data-status').textContent).not.toContain('数据不足观察')
    })

    it('调试字段不倾倒：input_status/version 不渲染；未知枚举原样透传并给提示', () => {
        const { container } = render(
            <StageDecisionPanel adjudication={makeAdjudication({
                stage_data_status: 'some_legacy_status',
                unsupported_enums: ['stage_data_status'],
                version: 0,
            })} />,
        )
        // 未知状态原样透传（不洗成合法值）
        expect(screen.getByTestId('stage-data-status').textContent).toContain('some_legacy_status')
        // unsupported_enums 有中性提示
        expect(screen.getByTestId('stage-unsupported-note')).toBeTruthy()
        // 系统调试字段（input_status 明细、version）不整段倾倒给用户
        expect(container.textContent).not.toContain('research_card')
        expect(container.textContent).not.toContain('entry_timing_card')
        expect(container.textContent).not.toContain('version')
    })

    it('裁决缺失/空壳时渲染空（回退旧决策卡，不显示空壳）', () => {
        for (const empty of [null, undefined, {}, { version: 1 }]) {
            const { container } = render(
                <StageDecisionPanel adjudication={empty as PlaybookStageAdjudication | null} />,
            )
            expect(container.textContent).toBe('')
            cleanup()
        }
    })

    it('窄屏不溢出：容器 min-w-0、chips flex-wrap + max-w-full、长文本 break-words', () => {
        const LONG_CONDITION = '产业客户订单业绩三类证据持续增强且高赔率窗口兑现后可升级'.repeat(12)
        const { container } = render(
            <StageDecisionPanel adjudication={makeAdjudication({
                stage_reason_codes: ['SCORE_DOWN'],
                upgrade_conditions: [LONG_CONDITION],
            })} />,
        )
        expect(screen.getByTestId('stage-decision-panel').className).toContain('min-w-0')
        expect(screen.getByTestId('stage-reason-row').className).toContain('flex-wrap')
        const chip = screen.getByTestId('stage-reason-chip')
        expect(chip.className).toContain('max-w-full')
        // jsdom 渲染 details 子内容：断言长文本节点自身带 break-words（390px 换行不溢出）
        const item = screen.getByText(LONG_CONDITION, { exact: false })
        expect(item.className).toContain('break-words')
        expect(container.innerHTML).not.toContain('overflow-x-auto')
    })
})

describe('DecisionCard 集成（报告详情）', () => {
    const cardProps = { symbol: '600519.SH', decision: 'buy' as const, confidence: 72 }

    it('旧报告（无新字段）回退旧决策卡，不渲染空壳面板', () => {
        render(<DecisionCard {...cardProps} />)
        expect(screen.queryByTestId('stage-decision-panel')).toBeNull()
        expect(screen.getByText('置信度')).toBeTruthy()
    })

    it('传入裁决载荷时渲染七阶段面板', () => {
        render(<DecisionCard {...cardProps} stageAdjudication={makeAdjudication()} />)
        expect(screen.getByTestId('stage-decision-panel')).toBeTruthy()
        expect(screen.getByTestId('stage-chip').textContent).toBe('观察')
        expect(screen.getByText('置信度')).toBeTruthy()
    })

    it('report 内嵌裁决载荷（AnalysisReport fallback）也可渲染', () => {
        const report = {
            symbol: '600519.SH',
            trade_date: '2026-10-20',
            playbook_stage_adjudication: makeAdjudication({
                playbook_stage: 'trial',
                playbook_action_label: '试错仓',
                execution_action: 'ENTER',
            }),
        } as unknown as AnalysisReport
        render(<DecisionCard {...cardProps} report={report} />)
        expect(screen.getByTestId('stage-chip').textContent).toBe('试错仓')
    })
})

describe('TradeFlowCandidateDrawer 集成（候选详情 + 切股竞态）', () => {
    function makeCandidate(overrides: Partial<Record<string, unknown>> = {}): TradeFlowCandidateItem {
        return {
            symbol: '000001.SZ',
            name: '平安银行',
            tier: 'A',
            composite_score: 3.21,
            strategy_tags: [],
            primary_strategy: '',
            missing_data_fields: [],
            missing_evidence: [],
            missing_evidence_for_upgrade: [],
            risk_flags: [],
            policy_tags: [],
            tradeflow_data_completeness: 0.42,
            playbook_stage_adjudication: makeAdjudication(),
            ...overrides,
        } as unknown as TradeFlowCandidateItem
    }

    function deferred<T>() {
        let resolve!: (v: T) => void
        const promise = new Promise<T>(res => { resolve = res })
        return { promise, resolve }
    }

    beforeEach(() => {
        vi.spyOn(api, 'getCompanyOverview').mockResolvedValue({
            profile_available: false,
        } as never)
    })

    afterEach(() => {
        vi.restoreAllMocks()
    })

    it('候选自带裁决载荷时展示七阶段面板', () => {
        render(
            <TradeFlowCandidateDrawer
                candidate={makeCandidate({
                    playbook_stage_adjudication: makeAdjudication({
                        playbook_stage: 'trial',
                        playbook_action_label: '试错仓',
                        execution_action: 'ENTER',
                    }),
                })}
                tradeDate="2026-10-20"
                open
                onClose={() => {}}
            />,
        )
        expect(screen.getByTestId('stage-decision-panel')).toBeTruthy()
        expect(screen.getByTestId('stage-chip').textContent).toBe('试错仓')
    })

    it('A→B 快速切股：A 的慢响应详情不得覆盖 B', async () => {
        const detailA = deferred<{ candidate: TradeFlowCandidateItem | null }>()
        const detailB = deferred<{ candidate: TradeFlowCandidateItem | null }>()
        vi.spyOn(api, 'getTradeFlowCandidateDetail').mockImplementation((symbol: string) =>
            symbol === '000001.SZ' ? detailA.promise : detailB.promise,
        )

        const candidateA = makeCandidate({ symbol: '000001.SZ', name: '平安银行' })
        const { rerender } = render(
            <TradeFlowCandidateDrawer candidate={candidateA} tradeDate="2026-10-20" open onClose={() => {}} />,
        )
        // 详情未返回时先显示候选自带的观察裁决
        expect(screen.getByTestId('stage-chip').textContent).toBe('观察')

        // 切到 B：详情立即返回 confirm 阶段
        const candidateB = makeCandidate({ symbol: '600000.SH', name: '浦发银行' })
        rerender(
            <TradeFlowCandidateDrawer candidate={candidateB} tradeDate="2026-10-20" open onClose={() => {}} />,
        )
        detailB.resolve({
            candidate: makeCandidate({
                symbol: '600000.SH',
                playbook_stage_adjudication: makeAdjudication({
                    playbook_stage: 'confirm',
                    playbook_action_label: '确认仓',
                    execution_action: 'ENTER',
                }),
            }),
        })
        await screen.findByTestId('stage-decision-panel')
        await waitFor(() => expect(screen.getByTestId('stage-chip').textContent).toBe('确认仓'))

        // A 的慢响应迟到，带着 attack 阶段 —— 必须被丢弃
        detailA.resolve({
            candidate: makeCandidate({
                symbol: '000001.SZ',
                playbook_stage_adjudication: makeAdjudication({
                    playbook_stage: 'attack',
                    playbook_action_label: '进攻仓',
                    execution_action: 'ENTER',
                }),
            }),
        })
        await waitFor(() => {
            expect(screen.getByTestId('stage-chip').textContent).toBe('确认仓')
            expect(screen.queryByText('进攻仓')).toBeNull()
        })
    })
})
