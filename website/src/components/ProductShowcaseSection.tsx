import { useState } from 'react'
import {
  Check,
  CheckCheck,
  Compass,
  FileText,
  FolderArchive,
  MessageCircle,
  RotateCcw,
  ScanText,
  ShieldCheck,
  Sparkles,
  Wrench,
} from 'lucide-react'
import { useScrollReveal } from '../lib/useScrollReveal'
import { SlidingTabs } from './SlidingTabs'

type ShowcaseTab = 'chat' | 'cockpit' | 'ocr' | 'vault'

const COCKPIT_INIT = [
  { id: 'c1', domain: '学业', colorBg: 'var(--notion-cyan-bg)', colorText: 'var(--notion-cyan-text)', title: '数字信号处理 Lab 3 实验报告', ddl: '明天 23:59', done: false },
  { id: 'c2', domain: '科研', colorBg: 'var(--notion-purple-bg)', colorText: 'var(--notion-purple-text)', title: '精读 2 篇多模态医学影像新论文并整理要点', ddl: '周五', done: true },
  { id: 'c3', domain: '造物', colorBg: 'var(--notion-blue-bg)', colorText: 'var(--notion-blue-text)', title: '完成 Will 官网离线二维码下载模块验收', ddl: '本周', done: false },
  { id: 'c4', domain: '升学求职', colorBg: 'var(--notion-rose-bg)', colorText: 'var(--notion-rose-text)', title: '更新暑期科研实习简历与项目作品集', ddl: '下周二', done: false },
]

const OCR_ITEMS = [
  { urgency: '紧急必做', bg: 'var(--notion-rose-bg)', color: 'var(--notion-rose-text)', title: '提交《生物医学传感器》期中大作业 PDF', ddl: '周四 22:00', tag: '课程作业' },
  { urgency: '近期推进', bg: 'var(--notion-amber-bg)', color: 'var(--notion-amber-text)', title: '周六上午 9:30 东校园工学院 B302 组会汇报', ddl: '周六 09:30', tag: '课题组会' },
  { urgency: '计划安排', bg: 'var(--notion-emerald-bg)', color: 'var(--notion-emerald-text)', title: '报名下月全国大学生生物医学工程创新设计竞赛', ddl: '下周截止', tag: '学科竞赛' },
]

const VAULT_FILES = [
  { name: 'BRIEF.md', path: 'projects/lab-imaging/', meta: '项目定位与核心目标 · 已自动注入对话上下文', tag: '记忆大脑' },
  { name: 'MEMORY.md', path: 'projects/lab-imaging/', meta: '一键从对话提炼的 14 条关键实验结论', tag: '自动沉淀' },
  { name: 'DSP_Lab3_Notes.pdf', path: 'vault/uploads/', meta: '2.4 MB · 上传于今天 14:20', tag: '课程资料' },
  { name: 'Weekly_Digest_1203.md', path: 'vault/generated/', meta: 'AI 自动整理的本周科研简报与文献摘要', tag: '近期生成' },
]

export function ProductShowcaseSection() {
  const { ref, visible } = useScrollReveal()
  const [tab, setTab] = useState<ShowcaseTab>('chat')
  const [chatNonce, setChatNonce] = useState(0)
  const [tasks, setTasks] = useState(COCKPIT_INIT)

  function toggleTask(id: string) {
    setTasks((prev) => prev.map((t) => (t.id === id ? { ...t, done: !t.done } : t)))
  }

  const doneCount = tasks.filter((t) => t.done).length
  const progressPct = Math.round((doneCount / tasks.length) * 100)

  return (
    <section id="showcase" className="py-12 sm:py-20">
      <div
        ref={ref}
        data-visible={visible ? 'true' : 'false'}
        className="reveal-up max-w-5xl mx-auto px-5 sm:px-8"
      >
        <div className="text-center max-w-2xl mx-auto mb-8">
          <h2 className="text-2xl sm:text-3xl font-semibold tracking-tight">
            不止能聊天，更是一套会协作的个人工作台
          </h2>
          <p className="mt-2.5 text-sm sm:text-[15px]" style={{ color: 'var(--text-secondary)' }}>
            点击切换下方真实使用场景，体验 Will 的交互节奏与核心模块。
          </p>
        </div>

        {/* Scenario Switcher */}
        <div className="flex justify-center mb-6 overflow-x-auto pb-1">
          <SlidingTabs<ShowcaseTab>
            value={tab}
            onChange={(next) => {
              setTab(next)
              if (next === 'chat') setChatNonce((n) => n + 1)
            }}
            size="sm"
            rounded="2xl"
            bordered
            items={[
              { id: 'chat', label: '自然分泡对话', icon: <MessageCircle size={14} /> },
              { id: 'cockpit', label: '6 维驾驶舱', icon: <Compass size={14} /> },
              { id: 'ocr', label: '离线截图识待办', icon: <ScanText size={14} /> },
              { id: 'vault', label: '记忆与文件仓', icon: <FolderArchive size={14} /> },
            ]}
          />
        </div>

        {/* Desktop App Window Mockup */}
        <div
          className="rounded-3xl overflow-hidden"
          style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            boxShadow: 'var(--shadow-stage)',
          }}
        >
          {/* Window Chrome */}
          <div
            className="h-11 px-4 flex items-center justify-between"
            style={{ background: 'var(--bg-sidebar)', borderBottom: '1px solid var(--border-subtle)' }}
          >
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full" style={{ background: 'var(--border-strong)' }} />
              <span className="w-2.5 h-2.5 rounded-full" style={{ background: 'var(--border-strong)' }} />
              <span className="w-2.5 h-2.5 rounded-full" style={{ background: 'var(--border-strong)' }} />
              <span className="ml-2 text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
                ameii-will.top:18760 — Will 工作台
              </span>
            </div>
            {tab === 'chat' && (
              <button
                type="button"
                onClick={() => setChatNonce((n) => n + 1)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11.5px] font-medium pressable cursor-pointer hover:bg-[var(--bg-hover)]"
                style={{ color: 'var(--text-secondary)' }}
              >
                <RotateCcw size={12} />
                <span>重播动效</span>
              </button>
            )}
          </div>

          {/* Stage Body */}
          <div className="grid grid-cols-1 md:grid-cols-[210px_minmax(0,1fr)] min-h-[390px]">
            {/* Mini Sidebar */}
            <aside
              className="hidden md:flex flex-col justify-between p-4"
              style={{ background: 'var(--bg-sidebar)', borderRight: '1px solid var(--border-subtle)' }}
            >
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 px-2 py-1.5 mb-3">
                  <img src="/brand/app-icon.svg" alt="" className="w-6 h-6 rounded-lg" />
                  <span className="text-sm font-semibold">Will</span>
                  <span
                    className="ml-auto w-2 h-2 rounded-full"
                    style={{ background: 'var(--success)' }}
                    title="助手在线"
                  />
                </div>
                {(
                  [
                    { id: 'chat', label: '主对话', icon: MessageCircle },
                    { id: 'cockpit', label: '全局驾驶舱', icon: Compass },
                    { id: 'ocr', label: '截图识待办', icon: ScanText },
                    { id: 'vault', label: '知识文件仓', icon: FolderArchive },
                  ] as const
                ).map(({ id, label, icon: Icon }) => {
                  const active = tab === id
                  return (
                    <button
                      key={id}
                      type="button"
                      onClick={() => setTab(id)}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[13px] font-medium text-left cursor-pointer transition-colors"
                      style={{
                        background: active ? 'var(--bg-active)' : 'transparent',
                        color: active ? 'var(--text-primary)' : 'var(--text-secondary)',
                      }}
                    >
                      <Icon size={14} style={{ color: active ? 'var(--accent)' : 'var(--text-muted)' }} />
                      <span>{label}</span>
                    </button>
                  )
                })}
              </div>

              <div
                className="rounded-xl p-3 text-[11.5px] space-y-1"
                style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
              >
                <div className="flex items-center gap-1.5 font-medium" style={{ color: 'var(--accent)' }}>
                  <ShieldCheck size={13} />
                  <span>专属沙箱已隔离</span>
                </div>
                <p style={{ color: 'var(--text-muted)' }}>独立智能体 · 独立知识库</p>
              </div>
            </aside>

            {/* Interactive Main Panel */}
            <div className="p-5 sm:p-7 flex flex-col justify-center" style={{ background: 'var(--bg-page)' }}>
              {tab === 'chat' && (
                <div key={chatNonce} className="max-w-xl mx-auto w-full space-y-4">
                  {/* User Bubble */}
                  <div className="flex flex-col items-end gap-1 animate-user-send">
                    <div
                      className="px-4 py-2.5 rounded-2xl rounded-br-md text-[13.5px] leading-relaxed max-w-[85%]"
                      style={{
                        background: 'var(--bg-user-bubble)',
                        color: 'var(--text-user-bubble)',
                        boxShadow: 'var(--shadow-user-bubble)',
                      }}
                    >
                      这周四晚上要交信号处理 Lab3，周六上午还有课题组会汇报，帮我拆一下节奏并同步到工作台吧
                    </div>
                    <span className="inline-flex items-center gap-1 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      <CheckCheck size={12} style={{ color: 'var(--accent)' }} />
                      已送达
                    </span>
                  </div>

                  {/* Tool Pill */}
                  <div className="flex items-center gap-2 animate-asst-arrive" style={{ animationDelay: '180ms' }}>
                    <span
                      className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11.5px] font-medium"
                      style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
                    >
                      <Wrench size={12} />
                      <span>已写入 2 条日程到「专注清单」并关联至学业/科研域</span>
                    </span>
                  </div>

                  {/* Assistant Split Bubbles */}
                  <div className="space-y-2.5">
                    <div
                      className="px-4 py-3 rounded-2xl rounded-tl-md text-[13.5px] leading-relaxed max-w-[90%] animate-asst-arrive"
                      style={{
                        animationDelay: '300ms',
                        background: 'var(--bg-assistant-bubble)',
                        border: '1px solid var(--border-assistant-bubble)',
                        color: 'var(--text-primary)',
                      }}
                    >
                      帮你把两条 DDL 都收进专注清单了，别紧张，时间完全来得及。
                    </div>
                    <div
                      className="px-4 py-3 rounded-2xl rounded-tl-md text-[13.5px] leading-relaxed max-w-[90%] space-y-1.5 animate-asst-arrive"
                      style={{
                        animationDelay: '480ms',
                        background: 'var(--bg-assistant-bubble)',
                        border: '1px solid var(--border-assistant-bubble)',
                        color: 'var(--text-primary)',
                      }}
                    >
                      <p>建议按这两步稳稳推进：</p>
                      <p style={{ color: 'var(--text-secondary)' }}>
                        1. <strong>今晚 – 明晚</strong>：先跑通 Lab3 滤波仿真图并导出结果，周四白天只做润色提交；
                      </p>
                      <p style={{ color: 'var(--text-secondary)' }}>
                        2. <strong>周五下午</strong>：用 2 个番茄钟把组会 PPT 框架拉出来，需要的话我可以先帮你列 5 页提纲。
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {tab === 'cockpit' && (
                <div className="space-y-4 animate-asst-arrive">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="text-base font-semibold">高校 6 维全局驾驶舱</h3>
                      <p className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
                        点击下方任务可直接勾选，实时联动完成进度
                      </p>
                    </div>
                    <div className="flex items-center gap-2.5">
                      <div className="w-28 h-2 rounded-full overflow-hidden" style={{ background: 'var(--bg-elevated)' }}>
                        <div
                          className="h-full rounded-full transition-all duration-300"
                          style={{ width: `${progressPct}%`, background: 'var(--accent)' }}
                        />
                      </div>
                      <span className="text-xs font-semibold tabular-nums" style={{ color: 'var(--accent)' }}>
                        {doneCount}/{tasks.length} ({progressPct}%)
                      </span>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {tasks.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => toggleTask(item.id)}
                        className="p-3.5 rounded-2xl text-left flex items-start gap-3 pressable cursor-pointer"
                        style={{
                          background: 'var(--bg-surface)',
                          border: '1px solid var(--border-subtle)',
                          opacity: item.done ? 0.72 : 1,
                        }}
                      >
                        <span
                          className="mt-0.5 w-5 h-5 rounded-md flex items-center justify-center shrink-0 transition-colors"
                          style={{
                            background: item.done ? 'var(--accent)' : 'transparent',
                            border: item.done ? '1px solid var(--accent)' : '1.5px solid var(--border-strong)',
                            color: 'var(--accent-contrast)',
                          }}
                        >
                          {item.done && <Check size={12} strokeWidth={2.8} />}
                        </span>
                        <div className="min-w-0 flex-1 space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span
                              className="px-2 py-0.5 rounded-md text-[11px] font-medium"
                              style={{ background: item.colorBg, color: item.colorText }}
                            >
                              {item.domain}
                            </span>
                            <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                              {item.ddl}
                            </span>
                          </div>
                          <p
                            className={`text-[13px] font-medium leading-snug ${item.done ? 'line-through' : ''}`}
                            style={{ color: 'var(--text-primary)' }}
                          >
                            {item.title}
                          </p>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {tab === 'ocr' && (
                <div className="grid grid-cols-1 lg:grid-cols-[0.9fr_1.1fr] gap-4 items-center animate-asst-arrive">
                  {/* Mock WeChat/Notice Screenshot Card */}
                  <div
                    className="rounded-2xl p-4 space-y-2.5"
                    style={{ background: 'var(--bg-surface)', border: '1px dashed var(--border-strong)' }}
                  >
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium" style={{ color: 'var(--text-secondary)' }}>
                        粘贴课程群 / 通知截图
                      </span>
                      <span
                        className="px-2 py-0.5 rounded-full text-[10.5px] font-medium"
                        style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
                      >
                        纯内存离线识别
                      </span>
                    </div>
                    <div
                      className="rounded-xl p-3 text-xs leading-relaxed space-y-1.5"
                      style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                    >
                      <p className="font-semibold" style={{ color: 'var(--text-primary)' }}>
                        【2026 级课程通知群】
                      </p>
                      <p>1. 《生物医学传感器》期中大作业请于本周四 22:00 前提交 PDF 至教学网；</p>
                      <p>2. 课题组会调整至周六上午 9:30（工学院 B302）；</p>
                      <p>3. 生医工创新设计竞赛下周截止报名。</p>
                    </div>
                    <div className="flex items-center gap-1.5 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      <ShieldCheck size={13} style={{ color: 'var(--accent)' }} />
                      <span>本地 RapidOCR 解析，原图不落盘、不发往外部云端</span>
                    </div>
                  </div>

                  {/* Extracted Cards */}
                  <div className="space-y-2.5">
                    {OCR_ITEMS.map((item) => (
                      <div
                        key={item.title}
                        className="rounded-2xl p-3.5 flex items-start justify-between gap-3"
                        style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
                      >
                        <div className="space-y-1 min-w-0">
                          <div className="flex items-center gap-2">
                            <span
                              className="px-2 py-0.5 rounded-md text-[10.5px] font-medium"
                              style={{ background: item.bg, color: item.color }}
                            >
                              {item.urgency}
                            </span>
                            <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                              {item.tag}
                            </span>
                          </div>
                          <p className="text-[13px] font-medium">{item.title}</p>
                        </div>
                        <span
                          className="shrink-0 text-[11px] font-medium px-2 py-1 rounded-lg"
                          style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                        >
                          {item.ddl}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {tab === 'vault' && (
                <div className="space-y-3 animate-asst-arrive">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="text-base font-semibold">透明可审计的 Markdown 记忆与文件仓</h3>
                      <p className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
                        每一条对话沉淀、项目简报与个人文件都以标准文件存储在你的专属目录
                      </p>
                    </div>
                    <span
                      className="hidden sm:inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium"
                      style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
                    >
                      <Sparkles size={12} />
                      自动同步
                    </span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {VAULT_FILES.map((file) => (
                      <div
                        key={file.name}
                        className="rounded-2xl p-3.5 flex items-start gap-3"
                        style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
                      >
                        <span
                          className="w-9 h-9 rounded-xl flex items-center justify-center shrink-0"
                          style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
                        >
                          <FileText size={16} />
                        </span>
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[13px] font-semibold truncate">{file.name}</span>
                            <span
                              className="px-2 py-0.5 rounded-md text-[10.5px] shrink-0"
                              style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                            >
                              {file.tag}
                            </span>
                          </div>
                          <div className="text-[11px] font-mono truncate" style={{ color: 'var(--text-muted)' }}>
                            {file.path}
                          </div>
                          <p className="text-xs" style={{ color: 'var(--text-secondary)' }}>
                            {file.meta}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
