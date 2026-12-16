import { FormEvent, useState, useRef, useEffect } from 'react'
import {
    Bot, Loader2, Send, Sparkles, FileText, ChevronRight, Trash2,
    TrendingUp, MessageCircle, Newspaper, Calculator, BarChart2, DollarSign,
    ArrowBigUp, ArrowBigDown, Brain, Briefcase, Flame, Scale, Shield, CheckCircle2,
    Activity,
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { api } from '@/services/api'
import { useAnalysisStore } from '@/stores/analysisStore'
import {
    classifyRecoveredJobStatus,
    DEFAULT_OVERTIME_NOTICE,
    getJobLifecycleUpdate,
    hasRecoveryPollingReachedLimit,
    RECOVERY_POLL_INTERVAL_MS,
    RECOVERY_POLL_TIMEOUT_MESSAGE,
} from '@/utils/jobLifecycle'
import type {
    AgentReportEvent,
    AgentSnapshotEvent,
    AgentStatusEvent,
    AnalysisReport,
    ReportChunkEvent,
    Report,
} from '@/types'

interface ChatCopilotPanelProps {
    onSymbolDetected: (symbol: string) => void
    onShowReport?: (section?: string) => void
    initialInput?: string
    horizon?: 'short' | 'medium'
    intent?: string
    hasPosition?: boolean
    fullTaConfirmed?: boolean  // [PERF-004]
}

interface StreamEvent {
    event: string
    data: Record<string, unknown>
}

const PRESET_PROMPTS = [
    '分析一下贵州茅台(600519.SH)今天走势',
    '请分析稀土ETF嘉实(516150)在2026-03-03的情况',
    '分析宁德时代300750.SZ，给出交易建议',
]

const REPORT_SECTION_TITLES: Record<string, string> = {
    market_report: '市场分析报告',
    sentiment_report: '舆情分析报告',
    news_report: '新闻分析报告',
    fundamentals_report: '基本面分析报告',
    macro_report: '宏观分析报告',
    smart_money_report: '主力资金分析报告',
    volume_price_report: '量价分析报告',
    investment_plan: '研究团队投资计划',
    trader_investment_plan: '交易员计划',
    final_trade_decision: '最终交易决策',
}

// Section → Lucide 图标 + 颜色（与 AGENT_META_MAP 保持一致）
const SECTION_META: Record<string, { Icon: React.FC<{ className?: string }>; iconCls: string; bgCls: string }> = {
    market_report:          { Icon: TrendingUp,    iconCls: 'text-blue-500',    bgCls: 'bg-blue-100 dark:bg-blue-500/20' },
    sentiment_report:       { Icon: MessageCircle, iconCls: 'text-fuchsia-500', bgCls: 'bg-fuchsia-100 dark:bg-fuchsia-500/20' },
    news_report:            { Icon: Newspaper,     iconCls: 'text-cyan-500',    bgCls: 'bg-cyan-100 dark:bg-cyan-500/20' },
    fundamentals_report:    { Icon: Calculator,    iconCls: 'text-emerald-500', bgCls: 'bg-emerald-100 dark:bg-emerald-500/20' },
    macro_report:           { Icon: BarChart2,     iconCls: 'text-violet-500',  bgCls: 'bg-violet-100 dark:bg-violet-500/20' },
    smart_money_report:     { Icon: DollarSign,    iconCls: 'text-amber-500',   bgCls: 'bg-amber-100 dark:bg-amber-500/20' },
    volume_price_report:    { Icon: Activity,      iconCls: 'text-rose-500',    bgCls: 'bg-rose-100 dark:bg-rose-500/20' },
    investment_plan:        { Icon: Brain,         iconCls: 'text-indigo-500',  bgCls: 'bg-indigo-100 dark:bg-indigo-500/20' },
    trader_investment_plan: { Icon: Briefcase,     iconCls: 'text-orange-500',  bgCls: 'bg-orange-100 dark:bg-orange-500/20' },
    final_trade_decision:   { Icon: CheckCircle2,  iconCls: 'text-teal-500',    bgCls: 'bg-teal-100 dark:bg-teal-500/20' },
}

// 与 AgentCollaboration.tsx 保持一致的图标 + 颜色体系
const AGENT_META_MAP: Record<string, { Icon: React.FC<{ className?: string }>; iconCls: string; bgCls: string; label: string }> = {
    'Market Analyst':       { Icon: TrendingUp,   iconCls: 'text-blue-500',    bgCls: 'bg-blue-100 dark:bg-blue-500/20',    label: '技术面' },
    'Social Analyst':       { Icon: MessageCircle, iconCls: 'text-fuchsia-500', bgCls: 'bg-fuchsia-100 dark:bg-fuchsia-500/20', label: '舆情' },
    'News Analyst':         { Icon: Newspaper,     iconCls: 'text-cyan-500',    bgCls: 'bg-cyan-100 dark:bg-cyan-500/20',    label: '新闻' },
    'Fundamentals Analyst': { Icon: Calculator,    iconCls: 'text-emerald-500', bgCls: 'bg-emerald-100 dark:bg-emerald-500/20', label: '基本面' },
    'Macro Analyst':        { Icon: BarChart2,     iconCls: 'text-violet-500',  bgCls: 'bg-violet-100 dark:bg-violet-500/20', label: '宏观' },
    'Smart Money Analyst':  { Icon: DollarSign,    iconCls: 'text-amber-500',   bgCls: 'bg-amber-100 dark:bg-amber-500/20',  label: '主力资金' },
    'Volume Price Analyst': { Icon: Activity,      iconCls: 'text-rose-500',    bgCls: 'bg-rose-100 dark:bg-rose-500/20',    label: '量价' },
    'Bull Researcher':      { Icon: ArrowBigUp,    iconCls: 'text-emerald-500', bgCls: 'bg-emerald-100 dark:bg-emerald-500/20', label: '多头' },
    'Bear Researcher':      { Icon: ArrowBigDown,  iconCls: 'text-rose-500',    bgCls: 'bg-rose-100 dark:bg-rose-500/20',    label: '空头' },
    'Research Manager':     { Icon: Brain,         iconCls: 'text-indigo-500',  bgCls: 'bg-indigo-100 dark:bg-indigo-500/20', label: '研究总监' },
    'Trader':               { Icon: Briefcase,     iconCls: 'text-orange-500',  bgCls: 'bg-orange-100 dark:bg-orange-500/20', label: '交易员' },
    'Aggressive Analyst':   { Icon: Flame,         iconCls: 'text-red-500',     bgCls: 'bg-red-100 dark:bg-red-500/20',      label: '激进' },
    'Neutral Analyst':      { Icon: Scale,         iconCls: 'text-slate-500',   bgCls: 'bg-slate-100 dark:bg-slate-500/20',  label: '中性' },
    'Conservative Analyst': { Icon: Shield,        iconCls: 'text-amber-500',   bgCls: 'bg-amber-100 dark:bg-amber-500/20',  label: '稳健' },
    'Portfolio Manager':    { Icon: CheckCircle2,  iconCls: 'text-teal-500',    bgCls: 'bg-teal-100 dark:bg-teal-500/20',    label: '组合经理' },
    '意图解析':             { Icon: Bot,            iconCls: 'text-slate-400',   bgCls: 'bg-slate-100 dark:bg-slate-700',     label: '意图解析' },
}

function ReportCard({
    section,
    content,
    streaming,
    onOpen,
}: {
    section: string
    content: string
    streaming: boolean
    onOpen: () => void
}) {
    const title = REPORT_SECTION_TITLES[section] || section
    const meta = SECTION_META[section]
    const preview = content.replace(/^#+\s*/gm, '').replace(/\*\*/g, '').slice(0, 80)

    const IconEl = meta?.Icon || FileText
    const iconCls = meta?.iconCls || 'text-slate-400'
    const bgCls = meta?.bgCls || 'bg-slate-100 dark:bg-slate-700'

    if (streaming) {
        return (
            <div className="flex items-center gap-2.5 px-3 py-2 rounded-xl bg-blue-500/10 border border-blue-500/20 text-sm">
                <span className={`inline-flex items-center justify-center w-7 h-7 rounded-lg ${bgCls} shrink-0`}>
                    <IconEl className={`w-4 h-4 ${iconCls}`} />
                </span>
                <span className="text-blue-300 font-medium text-xs">{title}</span>
                <Loader2 className="w-3.5 h-3.5 text-blue-400 animate-spin shrink-0 ml-auto" />
            </div>
        )
    }

    return (
        <button
            onClick={onOpen}
            className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/50 hover:border-blue-400 dark:hover:border-blue-500/40 hover:bg-blue-50 dark:hover:bg-slate-800 transition-all text-left group"
        >
            <span className={`inline-flex items-center justify-center w-7 h-7 rounded-lg ${bgCls} shrink-0`}>
                <IconEl className={`w-4 h-4 ${iconCls}`} />
            </span>
            <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-slate-700 dark:text-slate-200 group-hover:text-blue-600 dark:group-hover:text-blue-300 transition-colors">{title}</p>
                <p className="text-xs text-slate-500 truncate mt-0.5">{preview}...</p>
            </div>
            <ChevronRight className="w-4 h-4 text-slate-500 group-hover:text-blue-400 shrink-0 transition-colors" />
        </button>
    )
}

export default function ChatCopilotPanel({ onSymbolDetected, onShowReport, initialInput, horizon, intent, hasPosition: hasPositionProp, fullTaConfirmed }: ChatCopilotPanelProps) {
    const [input, setInput] = useState(initialInput || '')
    const [streaming, setStreaming] = useState(false)
    // Tracks agent bubbles waiting for their first token (shows "正在推理分析中..." spinner)
    const pendingAgentMsgIdsRef = useRef<Set<string>>(new Set())
    // Only used to trigger re-render when pending status changes
    const [, forceUpdate] = useState(0)
    const [expandedAgentMsgId, setExpandedAgentMsgId] = useState<string | null>(null)
    // Use global default analysts from Settings (read-only here)
    const selectedAnalysts = (() => {
        try {
            const stored = localStorage.getItem('tradingagents-settings')
            if (!stored) return ['market', 'social', 'news', 'fundamentals', 'macro', 'smart_money', 'volume_price']
            const parsed = JSON.parse(stored) as { defaultAnalysts?: string[] }
            if (Array.isArray(parsed.defaultAnalysts) && parsed.defaultAnalysts.length > 0) {
                return parsed.defaultAnalysts
            }
        } catch {}
        return ['market', 'social', 'news', 'fundamentals', 'macro', 'smart_money', 'volume_price']
    })()
    // track which section IDs have been added to chatMessages and whether they're done
    const streamingReportIds = useRef<Map<string, boolean>>(new Map()) // section → isComplete
    const agentMessageMapRef = useRef<Record<string, string>>({})
    const firstTokenMapRef = useRef<Record<string, boolean>>({})
    const sectionToMsgIdsRef = useRef<Record<string, string[]>>({}) // section → all agent bubble msgIds
    const typingIndicatorIdRef = useRef<string | null>(null)
    const abortControllerRef = useRef<AbortController | null>(null)
    const stopHandledRef = useRef(false)
    const terminalEventSeenRef = useRef(false)
    const recoveryAbortRef = useRef<AbortController | null>(null)
    const recoveryNotifiedRef = useRef(false) // [UPSTREAM-081-002-R2] 本次挂载是否已经提示过“正在回查”
    const messagesEndRef = useRef<HTMLDivElement>(null)
    const messagesContainerRef = useRef<HTMLDivElement>(null)

    const {
        chatMessages,
        isAnalyzing,
        analysisOvertimeNotice,
        setCurrentJobId,
        setCurrentSymbol,
        setIsAnalyzing,
        setIsConnected,
        setAnalysisRunState,
        setAnalysisOvertimeNotice,
        setCurrentHorizon,
        updateAgentStatus,
        updateAgentSnapshot,
        addAgentReport,
        addReportChunk,
        addChatMessage,
        appendToChatMessage,
        setMessageContent,
        setReport,
        setStructuredData,
        failRun,
        markAgentMessagesComplete,
        clearSession,
        addDebateMessage,
        appendDebateToken,
        reset,
    } = useAnalysisStore()

    const sleepUntilRetry = (ms: number, signal: AbortSignal) => new Promise<boolean>(resolve => {
        if (signal.aborted) {
            resolve(false)
            return
        }
        const timer = window.setTimeout(() => {
            signal.removeEventListener('abort', onAbort)
            resolve(true)
        }, ms)
        const onAbort = () => {
            window.clearTimeout(timer)
            resolve(false)
        }
        signal.addEventListener('abort', onAbort, { once: true })
    })

    const recoverInterruptedJob = async (signal: AbortSignal, notify = true): Promise<boolean> => {
        // [UPSTREAM-081-002] 断线/刷新后回查同一个 job，禁止重复提交昂贵分析。
        const { currentJobId } = useAnalysisStore.getState()
        if (!currentJobId) return false
        let recoveryPollAttempts = 0

        // [UPSTREAM-081-002-R2] 提示仍然同步发，排在任何收口提示之前；发不发由调用方决定。
        // 开发模式的 StrictMode 会把挂载副作用执行、清理（中止）、再执行一遍，同一次挂载的第二遍
        // 执行不再发第二条（见挂载副作用里的 recoveryNotifiedRef）；提交路径的两个调用点照常发。
        if (notify) pushSystem(`分析流中断，正在回查任务状态：${currentJobId}`)
        setIsConnected(false)
        setIsAnalyzing(true)
        setAnalysisRunState('running')

        while (!signal.aborted) {
            if (hasRecoveryPollingReachedLimit(recoveryPollAttempts)) {
                pushAssistant(RECOVERY_POLL_TIMEOUT_MESSAGE)
                setCurrentHorizon(null)
                setIsAnalyzing(false)
                setAnalysisRunState('failed', RECOVERY_POLL_TIMEOUT_MESSAGE)
                return true
            }
            recoveryPollAttempts += 1

            try {
                const status = await api.getJobStatus(currentJobId)
                if (signal.aborted) return false
                const disposition = classifyRecoveredJobStatus(status.status, status.error)

                if (disposition === 'completed') {
                    const result = await api.getJobResult(currentJobId)
                    if (signal.aborted) return false
                    setReport(result.result)

                    const symbol = result.result.symbol
                    const tradeDate = result.result.trade_date
                    if (symbol) {
                        setCurrentSymbol(symbol)
                        onSymbolDetected(symbol)
                    }

                    try {
                        const history = await api.getReports(symbol, 0, 10)
                        // [UPSTREAM-081-002-R2] 卸载恰好落在这段窗口时，不再把运行态写成完成并推入完成提示
                        if (signal.aborted) return false
                        const matched = history.reports.find((item: Report) => item.trade_date === tradeDate) ?? history.reports[0]
                        if (matched) {
                            setStructuredData({
                                riskItems: matched.risk_items,
                                keyMetrics: matched.key_metrics,
                                confidence: matched.confidence,
                                targetPrice: matched.target_price,
                                stopLoss: matched.stop_loss_price,
                            })
                        }
                    } catch {
                        // 历史报告回填失败时，至少保留主报告正文。卸载之后的失败同样到此为止：
                        // 离开再回来并提交新任务之后，旧任务这次迟到的失败会把新任务的运行态改成完成。
                        if (signal.aborted) return false
                    }

                    pendingAgentMsgIdsRef.current = new Set()
                    forceUpdate(n => n + 1)
                    markAgentMessagesComplete()
                    pushAssistant(
                        `**分析完成（已从中断连接恢复）**\n\n方向倾向：**${String(result.result.research_direction || result.result.direction || '未知')}**\n\n执行动作：**${String(result.result.action_label || result.decision || 'HOLD')}**\n\n> 免责声明：以上内容由模型基于公开数据与规则生成，仅供研究参考，不构成任何投资建议或收益承诺。`
                    )
                    setCurrentHorizon(null)
                    setIsAnalyzing(false)
                    setAnalysisRunState('completed')
                    return true
                }

                if (disposition === 'failed') {
                    const message = status.error || 'unknown error'
                    finalizeFailedRun(message)
                    pushAssistant(`分析失败：${message}`)
                    return true
                }

                // running / 软超时加班：持续提示后台继续，保持回查
                if (status.overtime || status.status === 'failed') {
                    setAnalysisOvertimeNotice(DEFAULT_OVERTIME_NOTICE)
                }
            } catch (error) {
                if (signal.aborted) return false
                // 任务记录不存在（服务重启清空了内存 store / 超过 TTL）：
                // 停止回查并按失败收口，避免无限轮询；不自动重新提交。
                const message = error instanceof Error ? error.message : String(error)
                if (/job not found|404/i.test(message)) {
                    finalizeFailedRun('任务状态已失效（服务端无此任务记录），请到历史报告中查看是否已生成报告。')
                    pushAssistant('任务状态已失效（服务端无此任务记录）。为避免重复消耗，未自动重新发起分析；请到历史报告中查看。')
                    return true
                }
                console.warn('任务状态回查失败，将继续重试:', error)
            }

            if (!await sleepUntilRetry(RECOVERY_POLL_INTERVAL_MS, signal)) return false
        }

        return false
    }

    useEffect(() => {
        const container = messagesContainerRef.current
        if (!container) return
        container.scrollTo({
            top: container.scrollHeight,
            behavior: 'smooth',
        })
    }, [chatMessages])

    // [UPSTREAM-081-002] 卸载时中止回查，避免离开页面后继续轮询。
    useEffect(() => () => {
        recoveryAbortRef.current?.abort()
    }, [])

    // [UPSTREAM-081-002] 刷新恢复：挂载时若存在仍在运行的 job，回查同一任务
    // 而不是让用户重新提交。running 态下 isAnalyzing=true 已阻止重复提交。
    // [UPSTREAM-081-002-R1] 这里不加“只执行一次”的守卫：开发模式的 StrictMode 会把副作用
    // 执行、清理、再执行一遍，上面的卸载清理会中止第一次发起的回查，第二次执行必须能重新
    // 发起，否则面板会一直停在“分析中”。
    useEffect(() => {
        const { currentJobId, analysisRunState } = useAnalysisStore.getState()
        if (!currentJobId || analysisRunState !== 'running') return
        const controller = new AbortController()
        recoveryAbortRef.current = controller
        // [UPSTREAM-081-002-R2] 每次挂载只提示一次（见 recoverInterruptedJob 里的说明）
        const notify = !recoveryNotifiedRef.current
        recoveryNotifiedRef.current = true
        void recoverInterruptedJob(controller.signal, notify).finally(() => {
            if (recoveryAbortRef.current === controller) {
                recoveryAbortRef.current = null
            }
        })
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [])

    const pushAssistant = (content: string) => {
        addChatMessage({
            id: `${Date.now()}-${Math.random()}`,
            role: 'assistant',
            content,
            timestamp: new Date().toISOString(),
        })
    }

    const pushSystem = (content: string) => {
        addChatMessage({
            id: `${Date.now()}-${Math.random()}`,
            role: 'system',
            content,
            timestamp: new Date().toISOString(),
        })
    }

    const clearTypingIndicator = () => {
        if (!typingIndicatorIdRef.current) return
        const id = typingIndicatorIdRef.current
        useAnalysisStore.setState(state => ({
            chatMessages: state.chatMessages.filter(m => m.id !== id)
        }))
        typingIndicatorIdRef.current = null
    }

    const finalizeFailedRun = (message: string) => {
        clearTypingIndicator()
        pendingAgentMsgIdsRef.current = new Set()
        forceUpdate(n => n + 1)
        markAgentMessagesComplete()
        failRun(message)
    }

    const parseAndDispatch = (event: StreamEvent) => {
        const { event: eventName, data } = event
        // [UPSTREAM-081-002] 运行态统一由生命周期映射维护，软超时不再误判为失败
        const lifecycleUpdate = getJobLifecycleUpdate(eventName, data)
        if (lifecycleUpdate) {
            setIsAnalyzing(lifecycleUpdate.isAnalyzing)
            setAnalysisRunState(
                lifecycleUpdate.runState,
                eventName === 'job.failed' ? String(data.error || 'unknown error') : null,
            )
            setAnalysisOvertimeNotice(lifecycleUpdate.overtimeNotice)
        }

        switch (eventName) {
            case 'job.ready':
                setIsConnected(true)
                if (data.job_id) setCurrentJobId(String(data.job_id))
                // 把 typing indicator 换成"解析中"提示，告知用户正在识别标的
                if (typingIndicatorIdRef.current) {
                    setMessageContent(typingIndicatorIdRef.current, '__parsing__')
                }
                break
            case 'job.created': {
                const jobId = String(data.job_id || '')
                const symbol = String(data.symbol || '')
                if (jobId) setCurrentJobId(jobId)
                if (symbol) {
                    setCurrentSymbol(symbol)
                    onSymbolDetected(symbol)
                }
                // 切换 indicator 到"采集数据"阶段
                if (typingIndicatorIdRef.current) {
                    setMessageContent(typingIndicatorIdRef.current, `__status:collecting:${symbol}__`)
                }
                streamingReportIds.current.clear()
                agentMessageMapRef.current = {}
                firstTokenMapRef.current = {}
                sectionToMsgIdsRef.current = {}
                pendingAgentMsgIdsRef.current = new Set(); forceUpdate(n => n + 1)
                break
            }
            case 'job.running':
                // 运行态已由 lifecycle hook 统一设置
                // 切换 indicator 到"分析启动"阶段
                if (typingIndicatorIdRef.current) {
                    setMessageContent(typingIndicatorIdRef.current, '__status:analyzing__')
                }
                break
            case 'job.overtime':
                // 软超时：保持流、进度与运行态不变，横幅提示由 lifecycle hook 设置
                break
            case 'agent.horizon_start': {
                const h = String(data.horizon || '')
                setCurrentHorizon(h || null)
                break
            }
            case 'agent.horizon_done':
                // keep currentHorizon until job completes so badge stays visible
                break
            case 'job.completed': {
                terminalEventSeenRef.current = true
                setCurrentHorizon(null)
                // 终态设置已由 lifecycle hook 统一处理
                // 任务结束：所有 agent 消息标记为已完成（持久化到 store）
                pendingAgentMsgIdsRef.current = new Set()
                forceUpdate(n => n + 1)
                markAgentMessagesComplete()
                if (typeof data.result === 'object' && data.result && 'symbol' in data.result) {
                    const symbol = String((data.result as Record<string, unknown>).symbol || '')
                    if (symbol) {
                        setCurrentSymbol(symbol)
                        onSymbolDetected(symbol)
                    }
                }
                setReport((data.result || null) as AnalysisReport | null)
                setStructuredData({
                    riskItems: data.risk_items as never,
                    keyMetrics: data.key_metrics as never,
                    confidence: data.confidence as number | null,
                    targetPrice: data.target_price as number | null,
                    stopLoss: data.stop_loss_price as number | null,
                })
                pushAssistant(
                    `**分析完成**\n\n方向倾向：**${String(data.research_direction || data.direction || '未知')}**\n\n执行动作：**${String(data.action_label || data.decision || 'HOLD')}**\n\n> 免责声明：以上内容由模型基于公开数据与规则生成，仅供研究参考，不构成任何投资建议或收益承诺。`
                )
                if ('Notification' in window && Notification.permission === 'granted') {
                    new Notification('TradingAgents 分析完成', {
                        body: (data.research_direction || data.direction) ? `方向：${String(data.research_direction || data.direction)} · 动作：${String(data.action_label || data.decision || 'HOLD')}` : '点击查看完整报告',
                        icon: '/favicon.ico',
                    })
                }
                break
            }
            case 'job.failed':
                // 历史软超时文案按“后台继续”处理：不算终态，不置 terminal 标记
                if (classifyRecoveredJobStatus('failed', typeof data.error === 'string' ? data.error : null) === 'running') {
                    break
                }
                terminalEventSeenRef.current = true
                setCurrentHorizon(null)
                {
                    const message = String(data.error || 'unknown error')
                    finalizeFailedRun(message)
                    pushAssistant(`分析失败：${message}`)
                }
                break
            case 'agent.status': {
                const statusData = data as unknown as { agent: string; status: string; horizon?: string }
                const agentKey2 = `${statusData.agent}-${statusData.horizon || 'main'}`

                if (statusData.status === 'in_progress') {
                    // 第一个 agent 开始工作，移除状态指示器
                    clearTypingIndicator()

                    const agentName = statusData.agent
                    const horizon = statusData.horizon ? `(${statusData.horizon === 'short' ? '短线' : '中线'})` : ''
                    const msgId = `chat-agent-msg-${agentName}-${statusData.horizon || 'main'}-${Date.now()}`

                    agentMessageMapRef.current[agentKey2] = msgId
                    firstTokenMapRef.current[msgId] = true

                    addChatMessage({
                        id: msgId,
                        role: 'assistant',
                        agent: agentName,
                        content: `**${agentName}** ${horizon} 正在思考并撰写报告中...`,
                        timestamp: new Date().toISOString()
                    })
                    pendingAgentMsgIdsRef.current.add(msgId); forceUpdate(n => n + 1)
                } else if (statusData.status === 'completed' || statusData.status === 'skipped') {
                    // Agent 完成/跳过 → 移出 pending，标记为已完成（持久化）
                    const existingMsgId = agentMessageMapRef.current[agentKey2]
                    if (existingMsgId) {
                        pendingAgentMsgIdsRef.current.delete(existingMsgId)
                        forceUpdate(n => n + 1)
                        markAgentMessagesComplete([existingMsgId])
                    }
                }
                updateAgentStatus(statusData as unknown as AgentStatusEvent)
                break
            }
            case 'agent.token': {
                const tokenData = data as unknown as { agent: string; report: string; token: string; horizon?: string }

                // 意图解析的原始 JSON 不在对话框显示（parsing indicator 已提供 UX）
                if (tokenData.agent === '意图解析') break

                // 第一个 agent token 到达时移除 parsing/typing indicator
                clearTypingIndicator()

                const agentKey = `${tokenData.agent}-${tokenData.horizon || 'main'}`
                let targetMsgId = agentMessageMapRef.current[agentKey]

                // Fallback: create bubble on first token if agent.status was missed or arrived late
                if (!targetMsgId) {
                    const horizonSuffix = tokenData.horizon ? `(${tokenData.horizon === 'short' ? '短线' : '中线'})` : ''
                    targetMsgId = `chat-agent-msg-${tokenData.agent}-${tokenData.horizon || 'main'}-${Date.now()}`
                    agentMessageMapRef.current[agentKey] = targetMsgId
                    firstTokenMapRef.current[targetMsgId] = true
                    addChatMessage({
                        id: targetMsgId,
                        role: 'assistant',
                        agent: tokenData.agent,
                        content: `**${tokenData.agent}** ${horizonSuffix} 正在思考并撰写报告中...`,
                        timestamp: new Date().toISOString(),
                    })
                    pendingAgentMsgIdsRef.current.add(targetMsgId); forceUpdate(n => n + 1)
                }

                // 记录 section → msgId 映射（多值），用于后续转换成 ReportCard
                if (tokenData.report) {
                    const ids = sectionToMsgIdsRef.current[tokenData.report] ||= []
                    if (!ids.includes(targetMsgId)) ids.push(targetMsgId)
                }

                if (firstTokenMapRef.current[targetMsgId]) {
                    const horizonText = tokenData.horizon ? `(${tokenData.horizon === 'short' ? '短线' : '中线'})` : ''
                    setMessageContent(targetMsgId, `### ${tokenData.agent} ${horizonText}\n\n${tokenData.token}`)
                    firstTokenMapRef.current[targetMsgId] = false
                    // 第一个 token 到达，移出 pending 状态
                    pendingAgentMsgIdsRef.current.delete(targetMsgId)
                } else {
                    appendToChatMessage(targetMsgId, tokenData.token)
                }
                break
            }
            case 'agent.snapshot':
                updateAgentSnapshot(data as unknown as AgentSnapshotEvent)
                break
            case 'agent.report':
                addAgentReport(data as unknown as AgentReportEvent)
                break
            case 'agent.report.chunk': {
                const chunkData = data as unknown as ReportChunkEvent
                const { section, is_complete } = chunkData
                addReportChunk(chunkData) // 更新报告面板的打字机效果

                if (is_complete && !streamingReportIds.current.get(section)) {
                    streamingReportIds.current.set(section, true)
                    const msgIds = sectionToMsgIdsRef.current[section] || []
                    const lastMsgId = msgIds[msgIds.length - 1]
                    const earlierMsgIds = msgIds.slice(0, -1)

                    if (lastMsgId) {
                        // 最后一个 agent bubble 转换成已完成的 ReportCard
                        useAnalysisStore.setState(state => ({
                            chatMessages: state.chatMessages.map(m =>
                                m.id === lastMsgId
                                    ? { ...m, role: 'report' as const, section, complete: true }
                                    : m
                            )
                        }))
                        // 早期 agent bubble 标记为已完成（保留为 assistant 卡片）
                        if (earlierMsgIds.length > 0) {
                            markAgentMessagesComplete(earlierMsgIds)
                        }
                    } else {
                        // 兜底：没找到对应气泡，直接创建 ReportCard
                        const buffer = useAnalysisStore.getState().streamingSections[section]?.buffer || ''
                        addChatMessage({
                            id: `stream:${section}`,
                            role: 'report',
                            section,
                            content: buffer,
                            complete: true,
                            timestamp: new Date().toISOString(),
                        })
                    }
                }
                break
            }
            case 'agent.tool_call':
                // 工具调用信息不再在对话框显示，减少噪音
                break
            case 'agent.writing':
                // 气泡已经表示 agent 正在撰写，不再额外发系统消息
                break
            case 'agent.milestone': {
                const { stage, title, summary } = data as { stage: string; title: string; summary: string }
                if (stage === 'final_decision') {
                    pushAssistant(`**${title}**\n\n${summary}`)
                }
                break
            }
            case 'agent.debate.token': {
                const raw = data as Record<string, unknown>
                const debate = raw.debate
                const token = raw.token
                if (
                    (debate !== 'research' && debate !== 'risk') ||
                    typeof raw.agent !== 'string' ||
                    typeof raw.round !== 'number' ||
                    typeof token !== 'string'
                ) break
                appendDebateToken(
                    debate, raw.agent, raw.round, token,
                    typeof raw.horizon === 'string' ? raw.horizon : undefined,
                )
                break
            }
            case 'agent.debate': {
                const raw = data as Record<string, unknown>
                const debate = raw.debate
                const agent = raw.agent
                const round = raw.round
                const content = raw.content
                if (
                    (debate !== 'research' && debate !== 'risk') ||
                    typeof agent !== 'string' ||
                    typeof round !== 'number' ||
                    typeof content !== 'string'
                ) {
                    console.warn('[SSE] Malformed agent.debate payload, skipping:', raw)
                    break
                }
                addDebateMessage({
                    debate,
                    agent,
                    round,
                    content,
                    isVerdict: raw.is_verdict === true,
                    horizon: typeof raw.horizon === 'string' ? raw.horizon : undefined,
                })
                break
            }
            default:
                break
        }
    }

    const streamChat = async (prompt: string, signal?: AbortSignal): Promise<boolean> => {
        // [TA-UI-001] analysis_console_horizon_intent - build user context from props
        const objectiveMap: Record<string, string> = {
            watch: '观察',
            entry: '建仓/入场研究',
            holding: '持仓复盘',
            add: '加仓判断',
            reduce: '减仓/止损',
        }
        const horizonLabel = horizon === 'medium' ? '中线' : '短线'
        const effectiveObjective = intent ? objectiveMap[intent] : undefined
        const effectiveHorizon = horizon === 'medium' ? '中线' : '短线'
        const userContext = {
            objective: effectiveObjective,
            investment_horizon: effectiveHorizon,
        }
        // Prepend structured context to prompt so intent parser sees it
        const contextPrefix = `[分析上下文] 周期=${horizonLabel}｜意图=${objectiveMap[intent || 'watch'] || '观察'}｜持仓=${hasPositionProp ? '是' : '否'}\n`
        const fullPrompt = contextPrefix + prompt
        const response = await api.chatCompletion(
            [{ role: 'user', content: fullPrompt }],
            true,
            selectedAnalysts,
            signal,
            userContext,
            fullTaConfirmed  // [PERF-004] full_ta_cost_gate
                ? { runtime_tier: 'FULL_TA', confirmed_full_ta: true, runtime_profile: 'FULL_TA' }
                : undefined,
        )

        if (!response.body) throw new Error('SSE stream unavailable')

        const reader = response.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ''
        let currentEvent = 'message'

        while (true) {
            const { value, done } = await reader.read()
            if (done) break
            buffer += decoder.decode(value, { stream: true })

            const blocks = buffer.split('\n\n')
            buffer = blocks.pop() || ''

            for (const block of blocks) {
                const lines = block.split('\n')
                let dataLine = ''
                for (const raw of lines) {
                    const line = raw.trim()
                    if (!line) continue
                    if (line.startsWith('event:')) currentEvent = line.slice(6).trim()
                    else if (line.startsWith('data:')) dataLine = line.slice(5).trim()
                }

                if (!dataLine) continue
                if (dataLine === '[DONE]' || currentEvent === 'done') {
                    setIsConnected(false)
                    // [UPSTREAM-081-002] 流结束≠任务结束：若未见终态事件，
                    // 保持运行态并交由回查流程收口，不在此关闭 analyzing。
                    return terminalEventSeenRef.current
                }
                
                if (currentEvent === 'ping') {
                    continue
                }

                try {
                    const data = JSON.parse(dataLine) as Record<string, unknown>
                    parseAndDispatch({ event: currentEvent, data })
                } catch {
                    console.error('SSE解析失败:', dataLine.slice(0, 120))
                }
            }
        }

        setIsConnected(false)
        return terminalEventSeenRef.current
    }

    const handleSubmit = async (e: FormEvent) => {
        e.preventDefault()
        const prompt = input.trim()
        // [UPSTREAM-081-002] isAnalyzing（含软超时加班与回查等待）时禁止重复提交昂贵分析
        if (!prompt || streaming || isAnalyzing) return

        // Inject custom analysis prompt from settings if set
        const customPrompt = localStorage.getItem('ta-custom-prompt')?.trim() || ''
        const fullPrompt = customPrompt ? `${prompt}\n\n[分析要求] ${customPrompt}` : prompt

        setInput('')
        addChatMessage({
            id: `${Date.now()}-${Math.random()}`,
            role: 'user',
            content: prompt,
            timestamp: new Date().toISOString(),
        })

        reset()
        streamingReportIds.current.clear()
        pendingAgentMsgIdsRef.current = new Set(); forceUpdate(n => n + 1)

        // 立刻插入 typing indicator，让用户知道系统正在响应
        const typingId = `typing-${Date.now()}`
        typingIndicatorIdRef.current = typingId
        addChatMessage({
            id: typingId,
            role: 'assistant',
            content: '__typing__',
            timestamp: new Date().toISOString(),
        })

        setStreaming(true)
        setIsAnalyzing(true)
        setIsConnected(false)
        setAnalysisRunState('running')
        terminalEventSeenRef.current = false
        const abortController = new AbortController()
        abortControllerRef.current = abortController
        stopHandledRef.current = false
        recoveryAbortRef.current?.abort()
        const recoveryController = new AbortController()
        recoveryAbortRef.current = recoveryController

        try {
            const sawTerminalEvent = await streamChat(fullPrompt, abortController.signal)
            if (!sawTerminalEvent && !abortController.signal.aborted) {
                // 流断了但后端任务可能仍在跑：回查同一个 job，不重复提交
                const recovered = await recoverInterruptedJob(recoveryController.signal)
                if (!recovered && !recoveryController.signal.aborted) {
                    finalizeFailedRun('分析流在任务编号返回前中断')
                    pushAssistant('请求中断：未能取得任务编号，无法继续回查任务状态。')
                }
            }
        } catch (error) {
            // 出错时清理 typing indicator
            clearTypingIndicator()
            const errorMessage = error instanceof Error ? error.message : 'unknown error'
            if (error instanceof DOMException && error.name === 'AbortError') {
                if (stopHandledRef.current) return
                finalizeFailedRun('用户已停止本次分析')
                pushAssistant('已停止本次分析。')
                return
            }
            const canRecover = Boolean(useAnalysisStore.getState().currentJobId)
            if (canRecover) {
                const recovered = await recoverInterruptedJob(recoveryController.signal)
                if (!recovered && !recoveryController.signal.aborted) {
                    finalizeFailedRun(errorMessage)
                    pushAssistant(`请求中断：${errorMessage}\n\n后端任务可能仍在执行，请稍后到历史报告中查看结果。`)
                }
            } else {
                finalizeFailedRun(errorMessage)
                pushAssistant(`请求失败：${errorMessage}`)
            }
        } finally {
            if (abortControllerRef.current === abortController) {
                abortControllerRef.current = null
            }
            if (recoveryAbortRef.current === recoveryController) {
                recoveryAbortRef.current = null
            }
            setStreaming(false)
        }
    }

    const handleStop = () => {
        if (!streaming && !isAnalyzing) return
        stopHandledRef.current = true
        abortControllerRef.current?.abort()
        recoveryAbortRef.current?.abort()
        finalizeFailedRun('用户已停止本次分析')
        pushAssistant('已停止本次分析。')
        setStreaming(false)
    }

    const hasAnyReport = chatMessages.some(m => m.role === 'report')

    return (
        <aside className="card h-full min-h-0 flex flex-col overflow-hidden">
            <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                    <Bot className="w-5 h-5 text-cyan-500" />
                    <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">智能分析</h2>
                </div>
                <div className="flex items-center gap-2">
                    {onShowReport && hasAnyReport && (
                        <button
                            onClick={() => onShowReport()}
                            className="text-xs px-2 py-1 rounded bg-blue-100 dark:bg-blue-500/20 text-blue-600 dark:text-blue-400 hover:bg-blue-200 dark:hover:bg-blue-500/30 transition-colors flex items-center gap-1"
                        >
                            <FileText className="w-3 h-3" />
                            查看报告
                        </button>
                    )}
                    <button
                        onClick={() => {
                            if (window.confirm('确定要清空对话和分析结果吗？')) {
                                clearSession()
                            }
                        }}
                        disabled={streaming || isAnalyzing}
                        className="text-xs px-2 py-1 rounded bg-slate-100 dark:bg-slate-700 text-slate-500 dark:text-slate-400 hover:bg-red-100 dark:hover:bg-red-500/20 hover:text-red-600 dark:hover:text-red-400 transition-colors flex items-center gap-1 disabled:opacity-30 disabled:cursor-not-allowed disabled:hover:bg-slate-100 dark:disabled:hover:bg-slate-700 disabled:hover:text-slate-500"
                        title="清空对话"
                    >
                        <Trash2 className="w-3 h-3" />
                    </button>
                    {(streaming || isAnalyzing) && (
                        <span className="badge-blue inline-flex items-center gap-1">
                            <Loader2 className="w-3 h-3 animate-spin" />
                            分析中
                        </span>
                    )}
                    {(streaming || isAnalyzing) && (
                        <button
                            type="button"
                            onClick={handleStop}
                            className="text-xs px-2 py-1 rounded border border-red-300 dark:border-red-500/40 bg-red-50 dark:bg-red-500/10 text-red-600 dark:text-red-400 hover:bg-red-100 dark:hover:bg-red-500/20 transition-colors"
                        >
                            停止
                        </button>
                    )}
                </div>
            </div>

            {/* [TA-UI-001] analysis_console_horizon_intent - context banner */}
            {horizon && (
                <div className="text-[11px] px-2.5 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 flex items-center gap-1.5 mb-2">
                    <span className="font-medium text-slate-700 dark:text-slate-300">本次分析：</span>
                    <span className="inline-flex items-center gap-0.5">
                        <span className={`font-medium ${horizon === 'medium' ? 'text-indigo-600 dark:text-indigo-400' : 'text-cyan-600 dark:text-cyan-400'}`}>
                            {horizon === 'medium' ? '中线' : '短线'}
                        </span>
                        <span className="text-slate-300 dark:text-slate-600">|</span>
                        <span className="font-medium text-slate-600 dark:text-slate-400">
                            {{ watch: '观察', entry: '入场研究', holding: '持仓复盘', add: '加仓判断', reduce: '减仓止损' }[intent || 'watch'] || '观察'}
                        </span>
                        <span className="text-slate-300 dark:text-slate-600">|</span>
                        <span className={`font-medium ${hasPositionProp ? 'text-amber-600 dark:text-amber-400' : 'text-slate-500 dark:text-slate-400'}`}>
                            {hasPositionProp ? '已持仓' : '未持仓'}
                        </span>
                    </span>
                </div>
            )}

            <div className="text-xs text-slate-500 dark:text-slate-400 mb-3 flex items-center gap-1">
                <Sparkles className="w-3 h-3" />
                示例：分析贵州茅台 600519.SH 今天走势
            </div>

            {/* 快速提示 */}
            <div className="flex flex-wrap gap-2 mb-3">
                {PRESET_PROMPTS.map((prompt) => (
                    <button
                        key={prompt}
                        onClick={() => setInput(prompt)}
                        className="text-xs px-2.5 py-1 rounded-md border border-slate-200 dark:border-slate-600 text-slate-600 dark:text-slate-400 hover:border-blue-400 dark:hover:border-blue-500 hover:text-slate-900 dark:hover:text-slate-200"
                    >
                        {prompt}
                    </button>
                ))}
            </div>

            {/* [UPSTREAM-081-002] 软超时提示：后台继续，非失败态 */}
            {analysisOvertimeNotice && (
                <div
                    role="status"
                    className="mb-3 flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300"
                >
                    <Loader2 className="mt-0.5 h-3.5 w-3.5 shrink-0 animate-spin" />
                    <span>{analysisOvertimeNotice}</span>
                </div>
            )}

            {/* 聊天内容 */}
            <div ref={messagesContainerRef} className="flex-1 min-h-0 overflow-y-auto space-y-2 pr-1">
                {chatMessages.map((msg) => {
                    // Report card
                    if (msg.role === 'report' && msg.section) {
                        return (
                            <ReportCard
                                key={msg.id}
                                section={msg.section}
                                content={msg.content}
                                streaming={!msg.complete}
                                onOpen={() => onShowReport?.(msg.section)}
                            />
                        )
                    }

                    // Status indicator（提交后立即显示，随 SSE 事件切换阶段）
                    if (msg.content.startsWith('__')) {
                        const c = msg.content
                        let label = ''
                        let icon: 'dots' | 'spin' = 'dots'
                        let colorCls = 'bg-slate-100 dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-500'

                        if (c === '__typing__') {
                            label = ''
                            icon = 'dots'
                        } else if (c === '__parsing__') {
                            label = '正在识别标的与意图...'
                            icon = 'spin'
                            colorCls = 'bg-blue-50 dark:bg-blue-500/10 border-blue-200 dark:border-blue-500/30 text-blue-500 dark:text-blue-400'
                        } else if (c.startsWith('__status:collecting:')) {
                            const sym = c.replace('__status:collecting:', '').replace('__', '')
                            label = `已识别 ${sym}，正在采集行情数据...`
                            icon = 'spin'
                            colorCls = 'bg-cyan-50 dark:bg-cyan-500/10 border-cyan-200 dark:border-cyan-500/30 text-cyan-500 dark:text-cyan-400'
                        } else if (c === '__status:analyzing__') {
                            label = '数据就绪，多智能体协作分析启动中...'
                            icon = 'spin'
                            colorCls = 'bg-emerald-50 dark:bg-emerald-500/10 border-emerald-200 dark:border-emerald-500/30 text-emerald-500 dark:text-emerald-400'
                        }

                        return (
                            <div key={msg.id} className="flex items-center gap-2">
                                <div className={`flex items-center gap-2 px-3 py-2 rounded-xl border text-xs transition-colors duration-300 ${colorCls}`}>
                                    {icon === 'spin' ? (
                                        <>
                                            <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />
                                            <span className="animate-pulse">{label}</span>
                                        </>
                                    ) : (
                                        <>
                                            <span className="w-1.5 h-1.5 rounded-full bg-current animate-bounce" style={{ animationDelay: '0ms' }} />
                                            <span className="w-1.5 h-1.5 rounded-full bg-current animate-bounce" style={{ animationDelay: '150ms' }} />
                                            <span className="w-1.5 h-1.5 rounded-full bg-current animate-bounce" style={{ animationDelay: '300ms' }} />
                                        </>
                                    )}
                                </div>
                            </div>
                        )
                    }

                    // Agent streaming messages → compact card with live preview
                    const agentMeta = msg.agent ? AGENT_META_MAP[msg.agent] : null
                    const isPending = pendingAgentMsgIdsRef.current.has(msg.id)
                    const isCompleted = !!msg.complete
                    const isExpanded = expandedAgentMsgId === msg.id

                    if (msg.agent && agentMeta && msg.role === 'assistant') {
                        // Extract preview text: strip markdown headers, bold, collapse whitespace
                        const textOnly = msg.content
                            .replace(/^#{1,4}\s+.*$/gm, '')
                            .replace(/\*\*/g, '')
                            .replace(/\n{2,}/g, ' ')
                            .trim()
                        const preview = textOnly.slice(0, 80)

                        // 已完成的 agent 卡片 → 和 ReportCard 视觉统一
                        if (isCompleted) {
                            return (
                                <div key={msg.id} className="rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/50 overflow-hidden transition-all">
                                    <button
                                        onClick={() => setExpandedAgentMsgId(prev => prev === msg.id ? null : msg.id)}
                                        className="w-full flex items-center gap-2.5 px-3 py-2.5 text-left hover:border-blue-400 dark:hover:bg-slate-800 transition-colors group"
                                    >
                                        <span className={`inline-flex items-center justify-center w-7 h-7 rounded-lg ${agentMeta.bgCls} shrink-0`}>
                                            <agentMeta.Icon className={`w-4 h-4 ${agentMeta.iconCls}`} />
                                        </span>
                                        <div className="flex-1 min-w-0">
                                            <p className="text-sm font-medium text-slate-700 dark:text-slate-200 group-hover:text-blue-600 dark:group-hover:text-blue-300 transition-colors">{agentMeta.label}</p>
                                            <p className="text-xs text-slate-500 truncate mt-0.5">{preview}...</p>
                                        </div>
                                        <ChevronRight className={`w-4 h-4 shrink-0 transition-transform ${isExpanded ? 'rotate-90 text-blue-400' : 'text-slate-500 group-hover:text-blue-400'}`} />
                                    </button>
                                    {isExpanded && (
                                        <div className="px-3 pb-2 border-t border-slate-200 dark:border-slate-700/50 max-h-60 overflow-y-auto">
                                            <div className="prose dark:prose-invert prose-xs max-w-none mt-2 text-[12px] leading-relaxed">
                                                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                                    {msg.content}
                                                </ReactMarkdown>
                                            </div>
                                        </div>
                                    )}
                                </div>
                            )
                        }

                        // 进行中的 agent 卡片（pending / streaming）
                        return (
                            <div key={msg.id} className="rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/50 transition-all overflow-hidden">
                                <button
                                    onClick={() => !isPending && setExpandedAgentMsgId(prev => prev === msg.id ? null : msg.id)}
                                    className="w-full flex items-center gap-2.5 px-3 py-2 text-left hover:bg-slate-100 dark:hover:bg-slate-700/30 transition-colors"
                                >
                                    <span className={`inline-flex items-center justify-center w-7 h-7 rounded-lg ${agentMeta.bgCls} shrink-0`}>
                                        <agentMeta.Icon className={`w-4 h-4 ${agentMeta.iconCls}`} />
                                    </span>
                                    <div className="flex-1 min-w-0">
                                        <p className="text-xs font-medium text-slate-600 dark:text-slate-300">{agentMeta.label}</p>
                                        {isPending ? (
                                            <p className="text-[11px] text-slate-400 dark:text-slate-500 animate-pulse">正在推理分析中...</p>
                                        ) : (
                                            <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate" dir="rtl">
                                                <bdi>{textOnly.slice(-120) || '撰写中...'}</bdi>
                                            </p>
                                        )}
                                    </div>
                                    {isPending ? (
                                        <Loader2 className="w-3.5 h-3.5 text-blue-400 animate-spin shrink-0" />
                                    ) : (
                                        <span className="text-[10px] text-emerald-500 dark:text-emerald-400 font-medium shrink-0 animate-pulse">撰写中</span>
                                    )}
                                </button>
                                {isExpanded && !isPending && (
                                    <div className="px-3 pb-2 border-t border-slate-200 dark:border-slate-700/50 max-h-60 overflow-y-auto">
                                        <div className="prose dark:prose-invert prose-xs max-w-none mt-2 text-[12px] leading-relaxed">
                                            <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                                {msg.content}
                                            </ReactMarkdown>
                                        </div>
                                    </div>
                                )}
                            </div>
                        )
                    }

                    // Normal messages (user / assistant without agent / system)
                    return (
                        <div key={msg.id} className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}>
                            <div
                                className={`max-w-[92%] rounded-xl px-3 py-2 text-sm leading-relaxed ${
                                    msg.role === 'user'
                                        ? 'bg-blue-100 dark:bg-blue-500/20 border border-blue-300 dark:border-blue-500/30 text-slate-900 dark:text-slate-100'
                                        : msg.role === 'system'
                                            ? 'bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 italic text-xs'
                                            : 'bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300'
                                }`}
                            >
                                {msg.role === 'user' ? (
                                    msg.content
                                ) : (
                                    <div className="prose dark:prose-invert prose-sm max-w-none">
                                        <ReactMarkdown
                                            remarkPlugins={[remarkGfm]}
                                            components={{
                                                table: ({ children }) => (
                                                    <table className="w-full border-collapse border border-slate-300 dark:border-slate-600 my-2 text-xs">{children}</table>
                                                ),
                                                thead: ({ children }) => (
                                                    <thead className="bg-slate-100 dark:bg-slate-700">{children}</thead>
                                                ),
                                                th: ({ children }) => (
                                                    <th className="border border-slate-300 dark:border-slate-600 px-2 py-1 text-left font-semibold text-slate-700 dark:text-slate-300">{children}</th>
                                                ),
                                                td: ({ children }) => (
                                                    <td className="border border-slate-300 dark:border-slate-600 px-2 py-1 text-slate-600 dark:text-slate-400">{children}</td>
                                                ),
                                                tr: ({ children }) => (
                                                    <tr className="even:bg-slate-50 dark:even:bg-slate-800/50">{children}</tr>
                                                ),
                                            }}
                                        >
                                            {msg.content}
                                        </ReactMarkdown>
                                    </div>
                                )}
                            </div>
                        </div>
                    )
                })}
                <div ref={messagesEndRef} />
            </div>

            {/* 输入框 */}
            <form onSubmit={handleSubmit} className="mt-3 shrink-0">
                <div className="flex items-center gap-2">
                    <input
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        onKeyDown={(e) => {
                            if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
                                e.preventDefault()
                                handleSubmit(e as unknown as FormEvent)
                            }
                        }}
                        placeholder="直接描述你的分析需求..."
                        className="input flex-1"
                        title="Enter 发送，Ctrl+Enter 也可发送"
                    />
                    <button
                        type="submit"
                        disabled={!input.trim() || streaming || isAnalyzing}
                        className="btn-primary px-3 py-2 inline-flex items-center gap-1"
                    >
                        <Send className="w-4 h-4" />
                        发送
                    </button>
                </div>
            </form>
        </aside>
    )
}
