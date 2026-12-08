/**
 * Warm, concise, varied thinking & activity copy for Donut / Will.
 *
 * Design principles:
 * - Short, airy phrases (avoid repetitive "正在" prefixes and long sentences).
 * - Zero robotic script/tool jargon or step counters.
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
  if (pool.length === 0) return '思考与整理中'
  const hash = Math.abs((seed * 2654435761) ^ (seed >>> 7))
  return pool[(hash + step) % pool.length]
}

const VIEWING_TEMPLATES: readonly ((name: string) => string)[] = [
  (n) => `${n} 正在查看消息…`,
  (n) => `${n} 收到啦，先看看…`,
  (n) => `${n} 读一下你的消息…`,
]

const THINKING_PHRASES: readonly string[] = [
  '正在思考与整理',
  '梳理一下思路',
  '认真琢磨中',
  '把想法串起来',
  '构思回复中',
]

const CONTINUING_PHRASES: readonly string[] = [
  '继续整理后面内容',
  '顺着思路再理一理',
  '稍等，马上补全',
  '接着把剩下的写完',
]

const DEEP_THINKING_PHRASES: readonly string[] = [
  '内容较多，细细梳理中',
  '再核对一遍细节',
  '有点烧脑，稍等片刻',
  '把零散头绪拼完整',
  '快理顺啦，组织回复中',
]

const TOOL_POOLS = {
  notion: ['翻看 Notion 中', '对照 Notion 记录', '核对 Notion 细节'],
  memory: ['翻翻记忆本', '回忆之前提过的事', '翻找过往记录'],
  web: ['查一下最新信息', '搜集参考资料中', '顺着线索找找看'],
  write: ['记下整理好的内容', '更新相关记录中', '落盘保存中'],
  read: ['翻阅笔记与资料', '对照手边文档', '查一下存下的内容'],
  work: [
    '翻找核对资料中',
    '核对工作台记录',
    '把线索串起来',
    '顺手理清细节',
    '安静忙活中',
    '整理手边信息',
  ],
} as const

type ToolCategory = keyof typeof TOOL_POOLS

function classifyTool(toolName: string): ToolCategory {
  const low = (toolName || '').toLowerCase()
  if (low.includes('notion')) return 'notion'
  if (low.includes('memory') || low.includes('wiki')) return 'memory'
  if (
    low.includes('search') ||
    low.includes('web') ||
    low.includes('fetch') ||
    low.includes('browser')
  ) {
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
      label: '网络似乎断开了，等待恢复…',
      showSec: false,
      isWarning: true,
    }
  }
  if (connectionWarning === 'gateway_down') {
    return {
      phaseKey: 'warn:gateway',
      label: '服务连接异常，尝试重连中…',
      showSec: false,
      isWarning: true,
    }
  }
  if (connectionWarning === 'stalled') {
    return {
      phaseKey: 'warn:stalled',
      label: '连接响应较慢，等待恢复…',
      showSec: elapsedSec >= 5,
      isWarning: true,
    }
  }

  const seed = Math.floor(startedAt / 1000)

  // 2. Active tool work -> concise human activity copy rotating calmly every ~7s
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

  // 4. Longer thinking (15s+) -> calm, reassuring short phrases every ~8s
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
      work: '忙碌整理',
    }
    return {
      presenceText: elapsedSec >= 3 ? `${phrase} (${elapsedSec}s)` : phrase,
      compactLabel: elapsedSec >= 2 ? `${shortMap[cat]} ${elapsedSec}s` : shortMap[cat],
    }
  }
  if (elapsedSec < 2) {
    return {
      presenceText: '查看消息中…',
      compactLabel: '看消息中',
    }
  }
  const pool = elapsedSec >= 15 ? DEEP_THINKING_PHRASES : THINKING_PHRASES
  const step = Math.floor(elapsedSec / 8)
  const phrase = pickFromPool(pool, seed + 3, step)
  return {
    presenceText: elapsedSec >= 4 ? `${phrase} (${elapsedSec}s)` : phrase,
    compactLabel: elapsedSec >= 2 ? `思考中 ${elapsedSec}s` : '思考中',
  }
}
