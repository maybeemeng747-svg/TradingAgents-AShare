// @vitest-environment jsdom
// [TRACK-011] holdings_status_clickable — 跟踪看板持仓表最后一列“TA 状态”：
// 有报告的持仓显示报告的动作标签（没有动作标签时退到决策，再没有就是“查看报告”），
// 没有报告的持仓显示琥珀色的“未分析 · 去分析”。每一种都必须是按钮，点一下都进
// /analysis?symbol=<代码>；没有点不动的状态。
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'

import TrackingBoardV2Panel from '@/components/TrackingBoardV2Panel'
import { api } from '@/services/api'
import { useAuthStore } from '@/stores/authStore'
import type { TrackingBoardItem, TrackingBoardV2Response } from '@/types'

const WITH_ACTION_LABEL = '002197.SZ'
const WITH_DECISION_ONLY = '603629.SH'
const WITH_NOTHING_TO_SHOW = '002409.SZ'
const WITHOUT_REPORT = '603266.SH'

function holding(symbol: string, name: string, analysis: TrackingBoardItem['analysis']): TrackingBoardItem {
    return {
        symbol,
        name,
        current_position: 1000,
        available_position: 1000,
        average_cost: 10,
        market_value: 10000,
        live_market_value: 9900,
        floating_pnl: -100,
        floating_pnl_pct: -1,
        live_price: 9.9,
        price_change_pct: -1,
        quote_time: '2026-12-25 10:30:00',
        quote_source: 'test',
        analysis,
    }
}

function boardResponse(): TrackingBoardV2Response {
    return {
        previous_trade_date: '2026-12-24',
        is_trading_day: true,
        refresh_interval_seconds: 20,
        as_of: '2026-12-25 10:30:00',
        holdings: [
            // 库里已完成的报告大多数没有动作标签，只有决策；两种形状都摆进来
            holding(WITH_ACTION_LABEL, '证通电子', {
                report_id: 'report-1',
                trade_date: '2026-12-22',
                is_previous_trade_day: false,
                decision: 'HOLD',
                execution_action: 'WAIT',
                action_label: '等待人工复核',
            }),
            holding(WITH_DECISION_ONLY, '利通电子', {
                report_id: 'report-2',
                trade_date: '2026-08-12',
                is_previous_trade_day: false,
                decision: 'HOLD',
                action_label: null,
            }),
            holding(WITH_NOTHING_TO_SHOW, '雅克科技', {
                report_id: 'report-3',
                trade_date: '2026-07-29',
                is_previous_trade_day: false,
                decision: null,
                action_label: null,
            }),
            holding(WITHOUT_REPORT, '天龙股份', null),
        ],
        observation_items: [],
        today_guidance: [],
        alerts: [],
        review_summary: null,
        data_freshness: {
            status: 'fresh',
            holdings_total: 4,
            holdings_with_live_quotes: 4,
            holdings_with_analysis: 3,
            observation_total: 0,
            observation_with_live_quotes: 0,
            latest_quote_time: '2026-12-25 10:30:00',
            as_of: '2026-12-25 10:30:00',
        },
    }
}

// 跳转记在一个替身上：要数的不只是去了哪，还有去了几次
const navigate = vi.hoisted(() => vi.fn())

vi.mock('react-router-dom', async (importOriginal) => {
    const actual = await importOriginal<typeof import('react-router-dom')>()
    return { ...actual, useNavigate: () => navigate }
})

function renderBoard() {
    return render(<TrackingBoardV2Panel />)
}

beforeEach(() => {
    navigate.mockReset()
    useAuthStore.setState({ user: { id: 'user-1', email: 'user@example.invalid' } })
    vi.spyOn(api, 'getDashboardTrackingBoardV2').mockResolvedValue(boardResponse())
})

afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    useAuthStore.setState({ user: null })
})

describe('TrackingBoardV2Panel 持仓表的 TA 状态（TRACK-011）', () => {
    it('没有报告的持仓，状态是琥珀色的按钮，写着“未分析 · 去分析”，带提示和图标', async () => {
        renderBoard()
        const button = await screen.findByRole('button', { name: /未分析 · 去分析/ })
        expect(button.getAttribute('type')).toBe('button')
        expect(button.getAttribute('title')).toBe('还没有 TA 报告，点击去分析')
        expect(button.className).toContain('bg-amber-50')
        expect(button.className).not.toContain('bg-blue-50')
        expect(button.querySelector('svg')).not.toBeNull()
        // 这一行里不再有点不动的“未分析”文字
        expect(screen.queryByText(/^未分析$/)).toBeNull()
    })

    it('点“未分析 · 去分析”进分析页，带上这只股票的代码', async () => {
        renderBoard()
        const button = await screen.findByRole('button', { name: /未分析 · 去分析/ })
        fireEvent.click(button)

        expect(navigate).toHaveBeenCalledTimes(1)
        expect(navigate).toHaveBeenCalledWith(`/analysis?symbol=${WITHOUT_REPORT}`)
    })

    it('有报告的持仓，状态是蓝色按钮，写着报告的动作标签，点了也进分析页', async () => {
        renderBoard()
        const button = await screen.findByRole('button', { name: /等待人工复核/ })
        expect(button.className).toContain('bg-blue-50')
        expect(button.className).not.toContain('bg-amber-50')
        fireEvent.click(button)

        expect(navigate).toHaveBeenCalledTimes(1)
        expect(navigate).toHaveBeenCalledWith(`/analysis?symbol=${WITH_ACTION_LABEL}`)
    })

    it('报告没有动作标签时按钮退到决策，决策也没有时是“查看报告”，点了都带上各自的代码', async () => {
        renderBoard()
        const byDecision = await screen.findByRole('button', { name: /^HOLD$/ })
        const withNothing = screen.getByRole('button', { name: /^查看报告$/ })

        fireEvent.click(byDecision)
        expect(navigate.mock.calls).toEqual([[`/analysis?symbol=${WITH_DECISION_ONLY}`]])
        navigate.mockReset()

        fireEvent.click(withNothing)
        expect(navigate.mock.calls).toEqual([[`/analysis?symbol=${WITH_NOTHING_TO_SHOW}`]])
    })

    it('点按钮里的图标也是点这个按钮：跳一次，不多不少', async () => {
        renderBoard()
        const button = await screen.findByRole('button', { name: /未分析 · 去分析/ })
        const icon = button.querySelector('svg')
        expect(icon).not.toBeNull()
        fireEvent.click(icon as Element)

        expect(navigate.mock.calls).toEqual([[`/analysis?symbol=${WITHOUT_REPORT}`]])
    })

    it('点按钮以外的格子不跳转：入口只有这个按钮', async () => {
        renderBoard()
        const button = await screen.findByRole('button', { name: /未分析 · 去分析/ })
        const cell = button.parentElement as HTMLElement
        fireEvent.click(cell.firstElementChild as Element) // 按钮上方那行“TA 状态”的标签

        expect(navigate).not.toHaveBeenCalled()
    })
})
