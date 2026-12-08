/**
 * Warm, varied, human-feeling thinking & activity copy for Donut / Will.
 *
 * Design principles:
 * - Zero robotic script/tool jargon ("正在运行脚本", "第 3 步", "已完成 4 步").
 * - Never announces "连接正常" — only surfaces connection notices when abnormal.
 * - Deterministic per-turn variation (seeded by `startedAt`) with calm ~7–8s
 *   rotation during longer waits so the bubble feels alive without flickering.
 */

export interface WaitingPresenceResult {
  /** Semantic key that changes ONLY when text changes (drives smooth fade). */
  phaseKey: string
  /** Primary warm status text. */
  label: string
  /** Optional subtle elapsed seconds indicator. */
  showSec: boolean
  /** True when displaying a genuine connection anomaly warning. */
  isWarning: boolean
}

export type ConnectionWarningKind = 'offline' | 'gateway_down' | 'stalled' | null

function pickFromPool(pool: readonly string[], seed: number, step = 0): string {
  if (pool.length === 0) return '正在思考与整理'
  const hash = Math.abs((seed * 2654435761) ^ (seed >>> 7))
  return pool[(hash + step) % pool.length]
}

const VIEWING_TEMPLATES: readonly ((name: string) => string)[] = [
  (n) => `${n} 正在查看消息…`,
  (n) => `${n} 收到啦，先看看…`,
  (n) => `${n} 正在读你的消息…`,
]

const THINKING_PHRASES: readonly string[] = [
  '正在思考与整理',
  '正在梳理思路中',
  '正在认真琢磨一下',
  '正在把想法串起来',
  '正在构思怎么答更清楚',
]

const CONTINUING_PHRASES: readonly string[] = [
  '正在继续思考与整理',
  '顺着思路再理一理',
  '稍等，马上把后面补全',
  '正在接着把剩下的写完',
]

const DEEP_THINKING_PHRASES: readonly string[] = [
  '内容有点丰富，正在细细梳理',
  '正在把关键细节再核对一遍',
  '有点烧脑，再给我一点点时间',
  '正在把零散的头绪拼完整',
  '快理顺啦，正在组织回复',
]

const TOOL_POOLS = {
  notion: [
    '正在翻看 Notion 里的内容',
    '正在对照 Notion 记录',
    '正在和 Notion 核对细节',
  ],
  memory: [
    '正在翻翻之前的记忆本',
    '正在回忆你提过的细节',
    '正在翻找以前的记录',
  ],
  web: [
    '正在帮你去查一查最新信息',
    '正在搜集相关的参考资料',
    '正在顺着线索往外找找',
  ],
  write: [
    '正在把整理好的内容记下来',
    '正在仔细更新相关记录',
    '正在一笔一划落盘保存',
  ],
  read: [
    '正在翻阅相关的笔记与资料',
    '正在仔细对照手边的文档',
    '正在查一下之前存下的内容',
  ],
  work: [
    '正在翻找与核对相关资料',
    '正在核对工作台里的记录',
    '正在把零散的线索串起来',
    '正在顺手把细节理清楚',
    '正在安静地忙活手头的事',
    '正在认真整理手边的信息',
  ],
} as const

type ToolCategory = keyof typeof TOOL_POOLS

function classifyTool(toolName: string): ToolCategory {
  const low = (toolName || '').toLowerCase()
  if (low.includes('notion')) return 'notion'
  if (low.includes('memory') || low.includes('wiki')) return 'memory'
  if (low.includes('search') || low.includes('web') || low.includes('fetch') || low.includes('browser')) {
    return 'web'
  }
  if (low.includes('write') || low.includes('edit') || low.includes('patch')) return 'write'
  if (low.includes('read') || low.includes('file') || low.includes('grep') || low.includes('find')) {
    return 'read'
  }
  return 'work'
}

export function resolveWaitingPresence({
  assistantName,
  startedAt,
  elapsedSec,
  runningToolName,
  inlineAfterText = false,
  connectionWarning = null,
}: {
  assistantName: string
  startedAt: number
  elapsedSec: number
  runningToolName?: string | null
  inlineAfterText?: boolean
  connectionWarning?: ConnectionWarningKind
}): WaitingPresenceResult {
  // 1. Only mention connection status when something is genuinely abnormal
  if (connectionWarning === 'offline') {
    return {
      phaseKey: 'warn:offline',
      label: '网络好像断开了，正在等待恢复…',
      showSec: false,
      isWarning: true,
    }
  }
  if (connectionWarning === 'gateway_down') {
    return {
      phaseKey: 'warn:gateway',
      label: '服务连接有点异常，正在尝试重连…',
      showSec: false,
      isWarning: true,
    }
  }
  if (connectionWarning === 'stalled') {
    return {
      phaseKey: 'warn:stalled',
      label: '连接响应有点慢，正在等待恢复…',
      showSec: elapsedSec >= 5,
      isWarning: true,
    }
  }

  const seed = Math.floor(startedAt / 1000)

  // 2. Active tool work -> warm, human activity copy rotating calmly every ~7s
  if (runningToolName) {
    const cat = classifyTool(runningToolName)
    const pool = TOOL_POOLS[cat]
    const step = Math.floor(elapsedSec / 7)
    const label = pickFromPool(pool, seed + cat.length * 13, step)
    return {
      phaseKey: `tool:${cat}:${step % pool.length}`,
      label,
      showSec: elapsedSec >= 3,
      isWarning: false,
    }
  }

  // 3. Initial arrival breath (0–2s)
  if (!inlineAfterText && elapsedSec < 2) {
    const tmpl = VIEWING_TEMPLATES[Math.abs(seed) % VIEWING_TEMPLATES.length]
    return {
      phaseKey: 'viewing',
      label: tmpl(assistantName),
      showSec: false,
      isWarning: false,
    }
  }

  // 4. Longer thinking (15s+) -> gentle, varied, reassuring phrases every ~8s
  if (elapsedSec >= 15) {
    const step = Math.floor((elapsedSec - 15) / 8)
    const label = pickFromPool(DEEP_THINKING_PHRASES, seed + 29, step)
    return {
      phaseKey: `deep:${step % DEEP_THINKING_PHRASES.length}`,
      label,
      showSec: true,
      isWarning: false,
    }
  }

  // 5. Normal thinking / continuing between bubbles (2s–14s)
  const pool = inlineAfterText ? CONTINUING_PHRASES : THINKING_PHRASES
  const step = Math.floor(Math.max(0, elapsedSec - 2) / 6)
  const label = pickFromPool(pool, seed + (inlineAfterText ? 7 : 3), step)
  return {
    phaseKey: `${inlineAfterText ? 'cont' : 'think'}:${step % pool.length}`,
    label,
    showSec: elapsedSec >= 4,
    isWarning: false,
  }
}

/** Concise version for CompanionPanel header & collapsed floating pill. */
export function resolveCompanionLiveLabels({
  startedAt,
  elapsedSec,
  activeToolName,
}: {
  startedAt: number
  elapsedSec: number
  activeToolName?: string | null
}): { presenceText: string; compactLabel: string } {
  const seed = Math.floor(startedAt / 1000)
  if (activeToolName) {
    const cat = classifyTool(activeToolName)
    const pool = TOOL_POOLS[cat]
    const step = Math.floor(elapsedSec / 7)
    const phrase = pickFromPool(pool, seed + cat.length * 13, step)
    const shortMap: Record<ToolCategory, string> = {
      notion: '翻看 Notion',
      memory: '翻阅记忆',
      web: '查阅资料',
      write: '整理记录',
      read: '翻阅笔记',
      work: '忙碌整理中',
    }
    return {
      presenceText: elapsedSec >= 3 ? `${phrase}… (${elapsedSec}s)` : `${phrase}…`,
      compactLabel: elapsedSec >= 2 ? `${shortMap[cat]} ${elapsedSec}s` : shortMap[cat],
    }
  }
  if (elapsedSec < 2) {
    return {
      presenceText: '正在查看你的消息…',
      compactLabel: '看消息中',
    }
  }
  const pool = elapsedSec >= 15 ? DEEP_THINKING_PHRASES : THINKING_PHRASES
  const step = Math.floor(elapsedSec / 8)
  const phrase = pickFromPool(pool, seed + 3, step)
  return {
    presenceText: elapsedSec >= 4 ? `${phrase}… (${elapsedSec}s)` : `${phrase}…`,
    compactLabel: elapsedSec >= 2 ? `思考中 ${elapsedSec}s` : '思考中',
  }
}
