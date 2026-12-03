import type { LucideIcon } from 'lucide-react'
import {
  BookOpen,
  Briefcase,
  Code2,
  Compass,
  FlaskConical,
  FolderKanban,
  HeartHandshake,
  Layers,
  Sparkles,
  Sprout,
  Trophy,
  Wallet,
} from 'lucide-react'
import type { CockpitProject } from '../../../api/client'

export type NotionColorKey =
  | 'purple'
  | 'blue'
  | 'emerald'
  | 'amber'
  | 'rose'
  | 'cyan'
  | 'indigo'
  | 'stone'

export interface NotionTone {
  key: NotionColorKey
  bg: string
  text: string
  border: string
  accent: string
  Icon: LucideIcon
}

const COLOR_KEYS: NotionColorKey[] = [
  'blue',
  'purple',
  'emerald',
  'amber',
  'rose',
  'cyan',
  'indigo',
  'stone',
]

function makeTone(key: NotionColorKey, Icon: LucideIcon): NotionTone {
  return {
    key,
    bg: `var(--notion-${key}-bg)`,
    text: `var(--notion-${key}-text)`,
    border: `var(--notion-${key}-border)`,
    accent: `var(--notion-${key}-accent)`,
    Icon,
  }
}

const DOMAIN_RULES: Array<{ test: RegExp; key: NotionColorKey; Icon: LucideIcon }> = [
  { test: /科研|学术|论文|实验|课题|研|硕|博/i, key: 'purple', Icon: FlaskConical },
  { test: /学业|课程|学习|阅读|知识|英语|考|笔记/i, key: 'cyan', Icon: BookOpen },
  { test: /造物|项目|开发|工程|产品|技术|代码|donut|系统|工具|ai|agent/i, key: 'blue', Icon: Code2 },
  { test: /辅导员|学生工作|社团|班委|竞赛|比赛|挑战|职规|答辩|奖项/i, key: 'amber', Icon: Trophy },
  { test: /恋爱|情感|小岛|两人|旅行|纪念|关系|她/i, key: 'rose', Icon: HeartHandshake },
  { test: /升学|求职|保研|考研|留学|实习|职业|事业|规划/i, key: 'rose', Icon: Briefcase },
  { test: /生活|杂项|日常|健康|习惯|运动|财务|报销|预算|账单/i, key: 'stone', Icon: Sprout },
  { test: /工作|管理/i, key: 'indigo', Icon: Briefcase },
  { test: /理财|账户/i, key: 'emerald', Icon: Wallet },
]

function hashString(input: string): number {
  let h = 0
  for (let i = 0; i < input.length; i += 1) {
    h = (h * 31 + input.charCodeAt(i)) >>> 0
  }
  return h
}

export function getDomainTone(domain: string): NotionTone {
  const normalized = (domain || '').trim()
  if (!normalized || normalized === '全部') {
    return makeTone('indigo', FolderKanban)
  }
  for (const rule of DOMAIN_RULES) {
    if (rule.test.test(normalized)) {
      return makeTone(rule.key, rule.Icon)
    }
  }
  const idx = hashString(normalized) % COLOR_KEYS.length
  const fallbackIcons: LucideIcon[] = [
    Layers,
    Compass,
    Sparkles,
    FolderKanban,
    BookOpen,
    Code2,
    Sprout,
    Briefcase,
  ]
  return makeTone(COLOR_KEYS[idx], fallbackIcons[idx])
}

export function getNotionTone(key: NotionColorKey, Icon: LucideIcon = Layers): NotionTone {
  return makeTone(key, Icon)
}

export interface ProjectProgressSummary {
  done: number
  active: number
  total: number
  percent: number
  activePhaseName: string
  focusLine: string
  focusDate: string
  focusKind: 'next_node' | 'task' | 'fact' | 'empty'
}

export function getProjectProgress(project: CockpitProject): ProjectProgressSummary {
  const done = project.counts.resolved_total
  const active = project.counts.active
  const total = done + active
  const percent = total > 0 ? Math.round((done / total) * 100) : 0

  const activePhase =
    project.phases.find((ph) => ph.state === 'active') ||
    project.phases.find((ph) => ph.state === 'next') ||
    project.phases[project.phases.length - 1]

  const hasNextNode =
    Boolean(project.next_node?.label) && project.next_node.label.trim() !== ''
  if (hasNextNode) {
    return {
      done,
      active,
      total,
      percent,
      activePhaseName: activePhase?.name || '持续推进',
      focusLine: project.next_node.label,
      focusDate: project.next_node.date || '',
      focusKind: 'next_node',
    }
  }

  const doingTask = project.tasks.find((t) => t.status === '进行中' && !t.parked)
  const todoTask = project.tasks.find((t) => t.status === '待办' && !t.parked)
  const fallbackTask = doingTask || todoTask
  if (fallbackTask) {
    return {
      done,
      active,
      total,
      percent,
      activePhaseName: activePhase?.name || '持续推进',
      focusLine: fallbackTask.title,
      focusDate: fallbackTask.deadline ? fallbackTask.deadline.slice(5, 10) : fallbackTask.status,
      focusKind: 'task',
    }
  }

  const fact = project.snapshot?.facts?.[0]
  if (fact) {
    return {
      done,
      active,
      total,
      percent,
      activePhaseName: activePhase?.name || '持续推进',
      focusLine: fact,
      focusDate: '近况',
      focusKind: 'fact',
    }
  }

  return {
    done,
    active,
    total,
    percent,
    activePhaseName: activePhase?.name || '持续推进',
    focusLine: project.north_star || '暂无进行中节点，点击进入项目补充下一步',
    focusDate: '',
    focusKind: 'empty',
  }
}
