import { useState } from 'react'
import {
  Blocks,
  CalendarDays,
  Newspaper,
  Pause,
  Play,
  Sparkles,
  Timer,
  Wallet,
} from 'lucide-react'
import { useScrollReveal } from '../lib/useScrollReveal'

const PERSONAS = [
  {
    id: 'senior',
    label: '清醒学长',
    desc: '利落不绕弯，拆解课程实验、科研推进与 DDL 时直给可执行下一步。',
    sample: '“先把文献综述的 3 个对照维度列出来，其余细节别纠结，30 分钟就能出初稿。”',
  },
  {
    id: 'warm',
    label: '温和陪伴',
    desc: '细腻有温度，缓解赶 DDL 与考试周焦虑，接住情绪也给轻巧方案。',
    sample: '“今天已经推进很多啦，先喝口水休息十分钟，剩下的明天上午再接着看。”',
  },
  {
    id: 'coach',
    label: '高效教练',
    desc: '先讲核心直觉再给步骤例子，帮你梳理实验卡点与复习节奏。',
    sample: '“这道频域卷积题的核心直觉是‘时域相乘等于频域卷积’，我们一步步推。”',
  },
] as const

const HEATMAP_LEVELS = [
  0, 1, 2, 1, 3, 2, 0, 1, 2, 4, 3, 2, 1, 0, 2, 3, 4, 2, 1, 2, 3, 4, 3, 1,
  1, 2, 3, 2, 4, 3, 1, 0, 2, 3, 2, 4, 3, 2, 1, 3, 4, 4, 2, 1, 2, 3, 2, 3,
  0, 1, 2, 3, 2, 1, 2, 3, 4, 3, 2, 1, 2, 3, 4, 3, 2, 1, 3, 4, 3, 2, 4, 3,
]

const HEAT_COLORS = ['var(--heat-0)', 'var(--heat-1)', 'var(--heat-2)', 'var(--heat-3)', 'var(--heat-4)']

export function BentoFeaturesSection() {
  const { ref, visible } = useScrollReveal()
  const [personaIdx, setPersonaIdx] = useState(0)
  const [pomoRunning, setPomoRunning] = useState(false)
  const [pomoMin, setPomoMin] = useState(25)

  const activePersona = PERSONAS[personaIdx]

  return (
    <section id="features" className="py-16 sm:py-24">
      <div
        ref={ref}
        data-visible={visible ? 'true' : 'false'}
        className="reveal-up max-w-6xl mx-auto px-5 sm:px-8"
      >
        <div className="max-w-2xl mb-10">
          <span
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium mb-3"
            style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
          >
            <Sparkles size={12} />
            <span>模块化能力矩阵</span>
          </span>
          <h2 className="text-2xl sm:text-4xl font-semibold tracking-tight leading-tight">
            把学习与生活的高频小事，
            <br className="hidden sm:inline" />
            打磨成顺手的轻量工具
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-4 sm:gap-5">
          {/* Card 1: Pomodoro + Focus (7 cols) */}
          <article className="bento-card md:col-span-7 rounded-3xl p-6 flex flex-col justify-between gap-6">
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-xs font-medium" style={{ color: 'var(--accent)' }}>
                <Timer size={15} />
                <span>番茄专注与沉浸节奏</span>
              </div>
              <h3 className="text-xl font-semibold tracking-tight">进入心流，不必被消息打断</h3>
              <p className="text-sm leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                专注清单与番茄钟原生联动。Android 客户端支持专注期屏幕常亮，完成即自动计入个人活跃轨迹。
              </p>
            </div>

            <div
              className="rounded-2xl p-4 flex flex-wrap items-center justify-between gap-4"
              style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
            >
              <div className="flex items-center gap-3.5">
                <div
                  className="w-12 h-12 rounded-2xl flex items-center justify-center font-mono text-base font-semibold tabular-nums"
                  style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
                >
                  {String(pomoMin).padStart(2, '0')}:00
                </div>
                <div>
                  <div className="text-sm font-medium">深度论文阅读 · 专注中</div>
                  <div className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
                    {pomoRunning ? '已开启防打扰节奏' : '点击右侧按钮体验切换时长'}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setPomoMin((m) => (m === 25 ? 45 : m === 45 ? 15 : 25))}
                  className="px-3 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer"
                  style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
                >
                  切换 {pomoMin === 25 ? '45m' : pomoMin === 45 ? '15m' : '25m'}
                </button>
                <button
                  type="button"
                  onClick={() => setPomoRunning((v) => !v)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer"
                  style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
                >
                  {pomoRunning ? <Pause size={13} /> : <Play size={13} />}
                  <span>{pomoRunning ? '暂停' : '开始'}</span>
                </button>
              </div>
            </div>
          </article>

          {/* Card 2: Custom Persona & Skills (5 cols) */}
          <article className="bento-card md:col-span-5 rounded-3xl p-6 flex flex-col justify-between gap-5">
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-xs font-medium" style={{ color: 'var(--accent-berry)' }}>
                <Sparkles size={15} />
                <span>专属人设与技能库</span>
              </div>
              <h3 className="text-xl font-semibold tracking-tight">懂你脾气的学习搭子</h3>
              <p className="text-sm leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                自由切换性格预设，或直接编辑 Markdown 规则与个人技能，让 AI 越用越顺手。
              </p>
            </div>

            <div className="space-y-3">
              <div className="flex flex-wrap gap-1.5">
                {PERSONAS.map((p, i) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => setPersonaIdx(i)}
                    className="px-3 py-1 rounded-full text-xs font-medium pressable cursor-pointer"
                    style={{
                      background: personaIdx === i ? 'var(--accent)' : 'var(--bg-elevated)',
                      color: personaIdx === i ? 'var(--accent-contrast)' : 'var(--text-secondary)',
                    }}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
              <div
                className="rounded-2xl p-3.5 text-xs leading-relaxed space-y-1.5"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              >
                <p style={{ color: 'var(--text-primary)' }}>{activePersona.sample}</p>
                <p style={{ color: 'var(--text-muted)' }}>{activePersona.desc}</p>
              </div>
            </div>
          </article>

          {/* Card 3: 0-Token Quick Ledger (5 cols) */}
          <article className="bento-card md:col-span-5 rounded-3xl p-6 flex flex-col justify-between gap-5">
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-xs font-medium" style={{ color: 'var(--accent-warm)' }}>
                <Wallet size={15} />
                <span>0 Token 随手记账</span>
              </div>
              <h3 className="text-xl font-semibold tracking-tight">一句话记多笔，截图也能离线识</h3>
              <p className="text-sm leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                不消耗任何大模型额度，支持中文自然语句解析、支付截图离线识别与微信/支付宝账单导入去重。
              </p>
            </div>

            <div
              className="rounded-2xl p-3.5 space-y-2.5"
              style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
            >
              <div className="text-xs font-mono px-2.5 py-1.5 rounded-xl" style={{ background: 'var(--bg-surface)', color: 'var(--text-secondary)' }}>
                “食堂午饭 16.5 瑞幸咖啡 12 打印实验报告 6”
              </div>
              <div className="flex flex-wrap gap-1.5">
                {[
                  { label: '餐饮 ¥16.5', bg: 'var(--notion-amber-bg)', fg: 'var(--notion-amber-text)' },
                  { label: '饮品 ¥12.0', bg: 'var(--notion-cyan-bg)', fg: 'var(--notion-cyan-text)' },
                  { label: '学习 ¥6.0', bg: 'var(--notion-emerald-bg)', fg: 'var(--notion-emerald-text)' },
                ].map((chip) => (
                  <span
                    key={chip.label}
                    className="px-2.5 py-1 rounded-lg text-[11.5px] font-medium"
                    style={{ background: chip.bg, color: chip.fg }}
                  >
                    {chip.label}
                  </span>
                ))}
              </div>
            </div>
          </article>

          {/* Card 4: Time Briefings (7 cols) */}
          <article className="bento-card md:col-span-7 rounded-3xl p-6 flex flex-col justify-between gap-5">
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-xs font-medium" style={{ color: 'var(--accent-sky)' }}>
                <Newspaper size={15} />
                <span>时光简报与信源采集</span>
              </div>
              <h3 className="text-xl font-semibold tracking-tight">把杂乱信息流，收束成安静的一页简报</h3>
              <p className="text-sm leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                订阅 ArXiv 论文方向、RSS 博客或项目更新，自动去重提炼为结构化杂志式简报，读到重点还能一键引用进对话追问。
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {[
                { badge: 'ArXiv 每日速递', title: '3 篇值得精读的生物医学多模态新论文', meta: '今日 08:30 · 已提炼核心方法' },
                { badge: '个人项目周报', title: '本周完成 9 项焦点任务，活跃 6 天', meta: '周日 20:00 · 含下周建议' },
              ].map((issue) => (
                <div
                  key={issue.title}
                  className="rounded-2xl p-3.5 space-y-1.5"
                  style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
                >
                  <span
                    className="inline-block px-2 py-0.5 rounded-md text-[10.5px] font-medium"
                    style={{ background: 'var(--notion-blue-bg)', color: 'var(--notion-blue-text)' }}
                  >
                    {issue.badge}
                  </span>
                  <div className="text-[13px] font-medium leading-snug">{issue.title}</div>
                  <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    {issue.meta}
                  </div>
                </div>
              ))}
            </div>
          </article>

          {/* Card 5: Self-evolving Micro-Apps (6 cols) */}
          <article className="bento-card md:col-span-6 rounded-3xl p-6 space-y-3">
            <div className="flex items-center gap-2 text-xs font-medium" style={{ color: 'var(--accent)' }}>
              <Blocks size={15} />
              <span>自进化个人微应用</span>
            </div>
            <h3 className="text-lg font-semibold tracking-tight">在对话里“长”出你的专属小工具</h3>
            <p className="text-sm leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              无论是实验数据打卡表、背词卡片还是课题进度看板，直接告诉 Will，它就能在安全隔离沙箱中为你即时生成并持久保存在工作台里。
            </p>
          </article>

          {/* Card 6: Annual Activity Heatmap (6 cols) */}
          <article className="bento-card md:col-span-6 rounded-3xl p-6 flex flex-col justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex items-center gap-2 text-xs font-medium" style={{ color: 'var(--accent)' }}>
                <CalendarDays size={15} />
                <span>年度活跃热力图</span>
              </div>
              <h3 className="text-lg font-semibold tracking-tight">看得见的长期主义足迹</h3>
              <p className="text-sm" style={{ color: 'var(--text-secondary)' }}>
                一屏无滚动年度热力图与月历视图，温柔记录每一次思考与坚持。
              </p>
            </div>
            <div className="grid grid-cols-18 gap-1.5 pt-1" aria-hidden>
              {HEATMAP_LEVELS.map((lv, idx) => (
                <span
                  key={idx}
                  className="aspect-square rounded-[4px]"
                  style={{ background: HEAT_COLORS[lv] }}
                />
              ))}
            </div>
          </article>
        </div>
      </div>
    </section>
  )
}
