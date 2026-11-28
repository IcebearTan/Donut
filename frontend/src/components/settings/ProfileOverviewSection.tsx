import {
  CalendarDays,
  ChevronRight,
  Flame,
  FolderArchive,
  FolderKanban,
  Layers,
  MessageSquare,
  Sparkles,
  Wrench,
} from 'lucide-react'
import type { AnnualActivityResponse, UserProfile } from '../../api/client'
import { ActivityHeatmapCard } from './ActivityHeatmapCard'
import { SectionHeader } from './SettingsPrimitives'

interface Props {
  user: UserProfile
  activity: AnnualActivityResponse | null
  loadingActivity: boolean
  onSelectYear: (year: number) => void
  onOpenAssistant: () => void
  onOpenSkills: () => void
  onNavigateVault: () => void
  onOpenChat: () => void
}

export function ProfileOverviewSection({
  user,
  activity,
  loadingActivity,
  onSelectYear,
  onOpenAssistant,
  onOpenSkills,
  onNavigateVault,
  onOpenChat,
}: Props) {
  const calYear = activity?.year || new Date().getFullYear()
  const summary = activity?.summary

  const kpis = [
    {
      label: `${calYear} 对话轮次`,
      value: summary?.year_turns ?? 0,
      suffix: '轮',
      icon: MessageSquare,
    },
    {
      label: `${calYear} 处理任务`,
      value: summary?.year_tasks ?? 0,
      suffix: '次',
      icon: Wrench,
    },
    {
      label: '年度活跃',
      value: summary?.active_days ?? 0,
      suffix: '天',
      icon: CalendarDays,
    },
    {
      label: '当前连续',
      value: summary?.current_streak ?? 0,
      suffix: `天 · 最长 ${summary?.longest_streak ?? 0}`,
      icon: Flame,
    },
  ]

  const assetLinks = [
    {
      label: '已掌握技能',
      value: `${summary?.skills_count ?? 0} 项`,
      hint: '查阅与微调规则',
      icon: Layers,
      onClick: onOpenSkills,
    },
    {
      label: '隔离文件仓',
      value: `${summary?.vault_files_count ?? 0} 个文件`,
      hint: '管理私有归档与产出',
      icon: FolderArchive,
      onClick: onNavigateVault,
    },
    {
      label: '项目记忆空间',
      value: `${summary?.projects_count ?? 0} 个项目`,
      hint: '回到对话侧栏查看',
      icon: FolderKanban,
      onClick: onOpenChat,
    },
  ]

  return (
    <div className="space-y-5 animate-msg-in">
      <SectionHeader
        title="个人主页"
        description="回顾你与专属助手的年度陪伴轨迹，以及当前独立空间的资产概览"
      />

      {/* Profile Identity Card */}
      <section
        className="rounded-2xl p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-card)',
        }}
      >
        <div className="flex items-center gap-4 min-w-0">
          <div
            className="w-14 h-14 rounded-2xl flex items-center justify-center text-2xl shrink-0"
            style={{
              background: 'var(--bg-elevated)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            {user.avatar_emoji}
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="text-lg font-semibold tracking-tight truncate">{user.display_name}</h3>
              <span
                className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs"
                style={{
                  background: 'var(--bg-elevated)',
                  color: 'var(--text-secondary)',
                }}
              >
                <span>{user.assistant_emoji || '🍩'}</span>
                <span>
                  与 {user.assistant_name || 'Donut'} 相伴第 {summary?.companion_days ?? 1} 天
                </span>
              </span>
            </div>
            <p className="text-xs mt-1" style={{ color: 'var(--text-muted)' }}>
              独立长期记忆 · 专属技能库 · 隔离文件仓
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={onOpenAssistant}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-medium sidebar-row pressable cursor-pointer shrink-0 self-start sm:self-auto"
          style={{
            background: 'var(--bg-elevated)',
            border: '1px solid var(--border-subtle)',
            color: 'var(--text-primary)',
          }}
        >
          <Sparkles size={13} />
          <span>定制助手人设</span>
        </button>
      </section>

      {/* Annual KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {kpis.map(({ label, value, suffix, icon: Icon }) => (
          <div
            key={label}
            className="p-4 rounded-2xl"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <div className="flex items-center gap-1.5 text-xs" style={{ color: 'var(--text-muted)' }}>
              <Icon size={13} className="shrink-0" />
              <span className="truncate">{label}</span>
            </div>
            <div className="mt-2 flex items-baseline gap-1 tabular-nums">
              <span className="text-2xl font-semibold tracking-tight">{value}</span>
              <span className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>
                {suffix}
              </span>
            </div>
          </div>
        ))}
      </div>

      {/* 365-Day Heatmap */}
      <ActivityHeatmapCard
        activity={activity}
        loading={loadingActivity}
        onSelectYear={onSelectYear}
      />

      {/* Space Assets Quick Entry */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        {assetLinks.map(({ label, value, hint, icon: Icon, onClick }) => (
          <button
            key={label}
            type="button"
            onClick={onClick}
            className="group p-4 rounded-2xl text-left flex items-center justify-between gap-3 sidebar-row pressable cursor-pointer"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <div className="flex items-center gap-3 min-w-0">
              <span
                className="w-9 h-9 rounded-xl flex items-center justify-center shrink-0"
                style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
              >
                <Icon size={16} />
              </span>
              <div className="min-w-0">
                <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                  {label}
                </div>
                <div className="text-[15px] font-semibold mt-0.5 tabular-nums">{value}</div>
                <div className="text-[11px] mt-0.5 truncate" style={{ color: 'var(--text-muted)' }}>
                  {hint}
                </div>
              </div>
            </div>
            <ChevronRight
              size={15}
              className="shrink-0 opacity-45 group-hover:opacity-90 transition-opacity"
              style={{ color: 'var(--text-muted)' }}
            />
          </button>
        ))}
      </div>
    </div>
  )
}
