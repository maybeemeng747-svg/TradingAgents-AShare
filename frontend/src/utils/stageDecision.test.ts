// [SCORE-005C] stage_decision_ui — 七阶段裁决视图模型纯函数层回归。
// 覆盖：七阶段视图、数据状态视图（FAILED/STALE 具体文案、未知枚举原样透传）、
// 原因码分桶与标签、列表去重、载荷归一化（缺失/非字典/空壳 → null）。
import { describe, expect, it } from 'vitest'

import {
    REASON_TONE,
    dataStatusView,
    dedupeStrings,
    normalizeAdjudication,
    reasonLabel,
    reasonTone,
    stageView,
} from '@/utils/stageDecision'

describe('stageView', () => {
    // 七阶段各 stage 都必须有中文标签与配色视图
    const SEVEN_STAGES: Array<[string, string]> = [
        ['observe', '观察'],
        ['trial', '试错仓'],
        ['confirm', '确认仓'],
        ['attack', '进攻仓'],
        ['hold', '持有'],
        ['risk', '风控'],
        ['exit', '退出'],
    ]

    it.each(SEVEN_STAGES)('阶段 %s 渲染为「%s」', (stage, label) => {
        const view = stageView(stage)
        expect(view.known).toBe(true)
        expect(view.label).toBe(label)
        expect(view.chipClass).toContain('ring-1')
    })

    it('A 股配色：进攻向=红、退出=绿、风控=琥珀、观察/未知=中性', () => {
        expect(stageView('attack').chipClass).toContain('red')
        expect(stageView('trial').chipClass).toContain('red')
        expect(stageView('confirm').chipClass).toContain('red')
        expect(stageView('exit').chipClass).toContain('green')
        expect(stageView('risk').chipClass).toContain('amber')
        expect(stageView('observe').chipClass).toContain('slate')
        // risk 与 exit 必须可区分
        expect(stageView('risk').chipClass).not.toBe(stageView('exit').chipClass)
    })

    it('未知阶段不伪造，原样保留并回中性色', () => {
        const view = stageView('legendary_stage')
        expect(view.known).toBe(false)
        expect(view.label).toBe('legendary_stage')
        expect(view.chipClass).toContain('slate')
        expect(stageView(null).known).toBe(false)
        expect(stageView(undefined).label).toBe('阶段未知')
    })
})

describe('dataStatusView', () => {
    it('FAILED/STALE 显示具体状态文案，不统一写「数据不足观察」', () => {
        const failed = dataStatusView('failed')
        expect(failed.label).toContain('失败')
        expect(failed.label).not.toBe('数据不足观察')

        const stale = dataStatusView('stale')
        expect(stale.label).toContain('过期')
        expect(stale.label).not.toBe('数据不足观察')
        expect(failed.label).not.toBe(stale.label)
    })

    it('fail_closed_resolver 是危险态，ok 不需要横幅', () => {
        expect(dataStatusView('fail_closed_resolver').tone).toBe('danger')
        expect(dataStatusView('failed').tone).toBe('danger')
        expect(dataStatusView('ok').tone).toBe('ok')
    })

    it('已知非 ok 状态逐一有区分文案', () => {
        for (const status of [
            'input_degraded',
            'veto_missing',
            'frozen_unknown',
            'downgraded',
        ]) {
            const view = dataStatusView(status)
            expect(view.tone).toBe('warn')
            expect(view.detail.length).toBeGreaterThan(0)
        }
        expect(dataStatusView('veto_missing').label).not.toBe(
            dataStatusView('frozen_unknown').label,
        )
    })

    it('未知状态原样透传（SCORE-005B unsupported enum 契约）', () => {
        const view = dataStatusView('some_legacy_status')
        expect(view.known).toBe(false)
        expect(view.label).toBe('some_legacy_status')
        expect(view.tone).toBe('neutral')
    })
})

describe('reasonTone / reasonLabel', () => {
    it('阻断/禁止新增风险类原因码 → blocked 桶（与 risk/exit 阶段色可区分）', () => {
        for (const code of [
            'VETO_ACTIVE',
            'ENTRY_BLOCKED',
            'PORTFOLIO_BLOCKED',
            'REMOVED_FROM_RESEARCH_CANDIDATES',
            'VETO_CORE_THESIS_FALSIFIED',
            'PROGRESSION_BLOCKED_BY_ENTRY_TIMING',
            'REDUCE_BLOCKED_BY_PORTFOLIO',
        ]) {
            expect(reasonTone(code)).toBe(REASON_TONE.BLOCKED)
        }
    })

    it('未知/非法数据类原因码 → warn 桶', () => {
        for (const code of [
            'ENTRY_TIMING_UNKNOWN',
            'RESEARCH_SCORE_UNKNOWN',
            'EVIDENCE_COUNT_UNKNOWN',
            'VETO_STRUCTURE_CONFLICT',
            'STAGE_RESOLVER_ERROR:ValueError',
            'CONFIRM_EVIDENCE_COUNT_INVALID',
        ]) {
            expect(reasonTone(code)).toBe(REASON_TONE.WARN)
        }
    })

    it('其余说明类原因码 → neutral 桶', () => {
        expect(reasonTone('SCORE_DOWN')).toBe(REASON_TONE.NEUTRAL)
        expect(reasonTone('LADDER_OBSERVE')).toBe(REASON_TONE.NEUTRAL)
    })

    it('原因码有中文标签；未知码原样透传', () => {
        expect(reasonLabel('VETO_ACTIVE')).toBe('存在生效否决')
        expect(reasonLabel('ENTRY_BLOCKED')).toBe('入场被禁止')
        expect(reasonLabel('RESEARCH_SCORE_LOW')).toBe('研究分偏低')
        expect(reasonLabel('STAGE_RESOLVER_ERROR:ValueError')).toContain('裁决器异常')
        expect(reasonLabel('SOME_FUTURE_CODE')).toBe('SOME_FUTURE_CODE')
    })

    it('前缀类原因码映射', () => {
        expect(reasonLabel('LADDER_CONFIRM')).toContain('确认仓')
        expect(reasonLabel('CURRENT_STAGE_HOLD')).toContain('持有')
        expect(reasonLabel('PROGRESSION_BLOCKED_BY_PORTFOLIO')).toContain('组合适配阻断')
        expect(reasonLabel('REDUCE_BLOCKED_BY_PORTFOLIO')).toContain('阻断')
    })
})

describe('dedupeStrings', () => {
    it('多条原因码/条件去重、去空白、去空项', () => {
        expect(
            dedupeStrings(['A', 'A', ' B ', 'B', '', null, 'A', 3, undefined]),
        ).toEqual(['A', 'B', '3'])
    })

    it('非数组输入返回空数组，不抛错', () => {
        expect(dedupeStrings(null)).toEqual([])
        expect(dedupeStrings('not-array')).toEqual([])
        expect(dedupeStrings({ length: 2 })).toEqual([])
    })
})

describe('normalizeAdjudication', () => {
    it('合法载荷原样通过并归一化列表', () => {
        const raw = {
            playbook_stage: 'observe',
            playbook_action_label: '观察',
            execution_action: 'WAIT',
            stage_reason_codes: ['SCORE_DOWN', 'SCORE_DOWN', ''],
            upgrade_conditions: ['x', 'x'],
            stage_data_status: 'ok',
            input_status: { research_card: 'ok' },
            version: 1,
            unsupported_enums: ['stage_data_status'],
        }
        const view = normalizeAdjudication(raw)
        expect(view).not.toBeNull()
        expect(view?.playbook_stage).toBe('observe')
        expect(view?.stage_reason_codes).toEqual(['SCORE_DOWN'])
        expect(view?.upgrade_conditions).toEqual(['x'])
        expect(view?.version).toBe(1)
    })

    it('缺失/非字典/空壳返回 null（旧报告回退旧卡，不显示空壳）', () => {
        expect(normalizeAdjudication(undefined)).toBeNull()
        expect(normalizeAdjudication(null)).toBeNull()
        expect(normalizeAdjudication('observe')).toBeNull()
        expect(normalizeAdjudication([])).toBeNull()
        expect(normalizeAdjudication({})).toBeNull()
        expect(normalizeAdjudication({ input_status: {} })).toBeNull()
    })

    it('只有调试字段没有语义字段的载荷视为空壳', () => {
        expect(normalizeAdjudication({ version: 1 })).toBeNull()
    })

    it('畸形列表字段（非数组）不崩溃，归一化为空列表', () => {
        const view = normalizeAdjudication({
            playbook_stage: 'hold',
            stage_reason_codes: 'SCORE_DOWN',
            upgrade_conditions: 42,
        })
        expect(view?.stage_reason_codes).toEqual([])
        expect(view?.upgrade_conditions).toEqual([])
    })
})
