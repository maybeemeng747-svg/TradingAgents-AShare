// @vitest-environment jsdom
// [SCORE-005D] stage_pipeline_fixture_acceptance — 前端 view-model 侧。
// 与后端 tests/test_score005d_stage_pipeline_fixture_acceptance.py 消费同一批
// 版本化 fixture（tests/fixtures/score005d/）：Python 侧证明
// resolver==service==持久化/API==fixture 黄金值；本文件证明
// fixture 黄金值（即 API 响应形态）→ stageDecision.ts view-model /
// StageDecisionPanel 的阶段/动作/原因一致，且旧响应/旧 schema fail-closed
// 回退（不渲染空壳、不洗白未知枚举）。全程 fixture，无网络。
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'

import DecisionCard from '@/components/DecisionCard'
import StageDecisionPanel from '@/components/StageDecisionPanel'
import {
    dataStatusView,
    dedupeStrings,
    normalizeAdjudication,
    reasonTone,
    stageView,
} from '@/utils/stageDecision'
import type { PlaybookStageAdjudication } from '@/types'

import manifest from '../../../tests/fixtures/score005d/manifest.json'
import s1 from '../../../tests/fixtures/score005d/s1_high_research_low_timing.json'
import s2 from '../../../tests/fixtures/score005d/s2_good_timing_no_permission.json'
import s3 from '../../../tests/fixtures/score005d/s3_high_score_overweight_no_cash.json'
import s4 from '../../../tests/fixtures/score005d/s4_rumor_only_evidence.json'
import s5 from '../../../tests/fixtures/score005d/s5_first_big_drop.json'
import s6 from '../../../tests/fixtures/score005d/s6_research_score_down.json'
import s7 from '../../../tests/fixtures/score005d/s7_core_thesis_falsified.json'
import s8 from '../../../tests/fixtures/score005d/s8_all_data_missing.json'

afterEach(cleanup)

interface ScenarioFixture {
    scenario_id: string
    title: string
    version: number
    expected: {
        stage: string
        action: string
        action_label: string
        mandatory_reason_codes: string[]
        forbidden_stages: string[]
        api_payload: PlaybookStageAdjudication | null
    }
}

const FIXTURES: ScenarioFixture[] = [s1, s2, s3, s4, s5, s6, s7, s8] as unknown as ScenarioFixture[]

// view-model 数据状态 → 色调（与 DATA_STATUS_VIEWS 契约对齐）
const STATUS_TONE: Record<string, string> = {
    ok: 'ok',
    veto_missing: 'warn',
    frozen_unknown: 'warn',
    input_degraded: 'warn',
    failed: 'danger',
    fail_closed_resolver: 'danger',
}

describe('SCORE-005D 九场景 × 前端 view-model 一致性', () => {
    it('fixture 清单与后端同源：S1-S9 九类齐备、版本 1', () => {
        const ids = manifest.scenarios.map((s: { id: string }) => s.id)
        expect(ids).toEqual(['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7', 'S8', 'S9'])
        expect(manifest.version).toBe(1)
        expect(manifest.mode).toBe('FIXTURE_ONLY')
        expect(manifest.not_production_acceptance).toBe(true)
        for (const fx of FIXTURES) expect(fx.version).toBe(1)
    })

    it.each(FIXTURES.map(fx => [fx.scenario_id, fx] as const))(
        '%s：API 黄金载荷 → view-model 阶段/动作/原因一致，不进禁止阶段',
        (_id, fx) => {
            const payload = fx.expected.api_payload!
            const normalized = normalizeAdjudication(payload)
            expect(normalized).not.toBeNull()

            // 阶段/动作/标签逐项一致（四层矩阵的第四层）
            expect(normalized!.playbook_stage).toBe(fx.expected.stage)
            expect(normalized!.execution_action).toBe(fx.expected.action)
            expect(normalized!.playbook_action_label).toBe(fx.expected.action_label)
            expect(fx.expected.stage).not.toBe('')
            expect(fx.expected.forbidden_stages).not.toContain(fx.expected.stage)

            // stageView：七阶段已知、中文标签与后端 PLAYBOOK_STAGE_LABELS 同源
            const view = stageView(normalized!.playbook_stage)
            expect(view.known).toBe(true)
            expect(view.stage).toBe(fx.expected.stage)
            expect(view.label).toBe(fx.expected.action_label)

            // 原因码：必备码全在 + 去重后与载荷一致（顺序保持）
            expect(normalized!.stage_reason_codes).toEqual(
                dedupeStrings(payload.stage_reason_codes),
            )
            for (const code of fx.expected.mandatory_reason_codes) {
                expect(normalized!.stage_reason_codes).toContain(code)
            }

            // 数据状态视图：已知枚举 + 色调按契约
            const status = payload.stage_data_status as string
            const statusView = dataStatusView(status)
            expect(statusView.known).toBe(true)
            expect(statusView.status).toBe(status)
            expect(statusView.tone).toBe(STATUS_TONE[status])
        },
    )

    it('S5 四卡全高+veto：view-model 层 attack 不可达（渲染层同样封锁）', () => {
        const payload = s5.expected.api_payload!
        const { container } = render(<StageDecisionPanel adjudication={payload} />)
        expect(screen.getByTestId('stage-chip').textContent).toBe('确认仓')
        expect(screen.getByTestId('stage-execution-action').textContent).toBe('HOLD')
        // 主视觉不得出现进攻仓阶段标签；证据未知冻结 + 原始 veto 码如实透传
        expect(container.textContent).not.toContain('进攻仓')
        expect(screen.getByText('证据数量未知')).toBeTruthy()
        expect(container.textContent).toContain('POSITION_MAJOR_RISK')
    })

    it('S8 全部缺失：明确 unknown/missing 状态展示，不是默认 HOLD 空壳', () => {
        const payload = s8.expected.api_payload!
        render(<StageDecisionPanel adjudication={payload} />)
        expect(screen.getByTestId('stage-chip').textContent).toBe('观察')
        expect(screen.getByTestId('stage-execution-action').textContent).toBe('WAIT')
        expect(screen.getByTestId('stage-data-status').textContent).toContain('否决检查缺失')
        expect(screen.getByText('否决结果缺失')).toBeTruthy()
        expect(screen.getByText('否决数据结构冲突')).toBeTruthy()
    })

    it.each([
        ['S1', s1, '入场时机未就绪'],
        ['S2', s2, '组合适配阻断'],
        ['S6', s6, '研究分偏低'],
        ['S7', s7, '核心投资逻辑已证伪'],
    ] as const)('%s：必备原因码渲染为中文 chip（不倾倒调试字段）', (_id, fx, labelText) => {
        const { container } = render(
            <StageDecisionPanel adjudication={fx.expected.api_payload!} />,
        )
        expect(screen.getByText(labelText)).toBeTruthy()
        expect(container.textContent).not.toContain('research_card')
        expect(container.textContent).not.toContain('input_status')
    })

    it('阻断族原因码色调：blocked 向（绿）不与进攻红混淆', () => {
        expect(reasonTone('PORTFOLIO_BLOCKED')).toBe('blocked')
        expect(reasonTone('ENTRY_BLOCKED')).toBe('blocked')
        expect(reasonTone('VETO_CORE_THESIS_FALSIFIED')).toBe('blocked')
        expect(reasonTone('DEMUX_ATTACK_BLOCKED_BY_VETO')).toBe('blocked')
        expect(reasonTone('PROGRESSION_BLOCKED_BY_POSITION_MAJOR_RISK')).toBe('blocked')
        expect(reasonTone('VETO_RESULT_MISSING')).toBe('warn')
        expect(reasonTone('VETO_STRUCTURE_CONFLICT')).toBe('warn')
        expect(reasonTone('EVIDENCE_COUNT_UNKNOWN')).toBe('warn')
    })
})

describe('SCORE-005D 旧响应 / 旧 schema fail-closed 回退', () => {
    it('S9 旧报告：载荷缺失/空壳 → normalizeAdjudication 返回 null（回退旧决策卡）', () => {
        expect(normalizeAdjudication(undefined)).toBeNull()
        expect(normalizeAdjudication(null)).toBeNull()
        expect(normalizeAdjudication({})).toBeNull()
        expect(normalizeAdjudication({ version: 1 })).toBeNull()
        expect(normalizeAdjudication('junk')).toBeNull()
        expect(normalizeAdjudication([])).toBeNull()
    })

    it('S9 旧报告：面板渲染空、DecisionCard 回退旧卡不显示空壳', () => {
        const { container } = render(<StageDecisionPanel adjudication={null} />)
        expect(container.textContent).toBe('')

        const { container: cardContainer } = render(
            <DecisionCard symbol="600519.SH" decision="wait" confidence={60} />,
        )
        expect(cardContainer.querySelector('[data-testid="stage-decision-panel"]')).toBeNull()
        expect(screen.getByText('置信度')).toBeTruthy()
    })

    it('旧 schema（未知阶段/状态枚举）：原样透传不洗白、不崩溃、给未知提示', () => {
        const legacy = {
            playbook_stage: 'raid_mode_v0',
            playbook_action_label: '未知阶段',
            execution_action: 'WAIT',
            stage_reason_codes: ['LEGACY_ENUM'],
            upgrade_conditions: [],
            downgrade_conditions: [],
            invalidation_conditions: [],
            stage_data_status: 'quantum',
            unsupported_enums: ['playbook_stage', 'stage_data_status'],
            version: 0,
        } as unknown as PlaybookStageAdjudication

        // view-model：未知枚举 known=false、中性色、原样保留
        expect(stageView('raid_mode_v0').known).toBe(false)
        expect(stageView('raid_mode_v0').label).toBe('raid_mode_v0')
        expect(dataStatusView('quantum').known).toBe(false)
        expect(dataStatusView('quantum').tone).toBe('neutral')

        const normalized = normalizeAdjudication(legacy)
        expect(normalized).not.toBeNull()
        expect(normalized!.playbook_stage).toBe('raid_mode_v0')
        expect(normalized!.unsupported_enums).toEqual([
            'playbook_stage',
            'stage_data_status',
        ])
        expect(normalized!.version).toBe(0)

        // 组件：不崩溃 + 未知枚举提示；未知阶段原样透传（stageView 不翻译不洗白）
        render(<StageDecisionPanel adjudication={legacy} />)
        expect(screen.getByTestId('stage-chip').textContent).toBe('raid_mode_v0')
        expect(screen.getByTestId('stage-unsupported-note')).toBeTruthy()
        expect(screen.getByTestId('stage-data-status').textContent).toContain('quantum')
    })

    it('健康载荷不携带 unsupported_enums 键（不误标）', () => {
        const normalized = normalizeAdjudication(s1.expected.api_payload!)
        expect(normalized!.unsupported_enums).toBeUndefined()
    })
})
