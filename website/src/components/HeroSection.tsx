import { ArrowRight, Download, ShieldCheck, Smartphone, Sparkles, Terminal } from 'lucide-react'
import { WILL_APP_URL, type MobileReleaseInfo } from '../lib/api'
import { InteractiveWillMark } from './InteractiveWillMark'

interface Props {
  release: MobileReleaseInfo | null
  onOpenApply: () => void
}

const HIGHLIGHTS = [
  { icon: ShieldCheck, text: '校内私有部署 · 账号数据物理隔离' },
  { icon: Terminal, text: '独立 OpenClaw 智能体与知识文件仓' },
  { icon: Smartphone, text: 'Web · PWA · Android 多端无缝同步' },
]

export function HeroSection({ release, onOpenApply }: Props) {
  const versionTag = release?.available && release.version_name ? `v${release.version_name}` : 'v1.3'

  return (
    <section id="top" className="will-hero-canvas relative pt-28 pb-16 sm:pt-32 sm:pb-20 overflow-hidden">
      <div className="max-w-5xl mx-auto px-5 sm:px-8 flex flex-col items-center text-center">
        {/* Eyebrow Pill */}
        <div
          className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-medium mb-6"
          style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            color: 'var(--text-secondary)',
            boxShadow: 'var(--shadow-sm)',
          }}
        >
          <span className="w-2 h-2 rounded-full animate-soft-pulse" style={{ background: 'var(--accent)' }} />
          <span>中山大学校园网内测开放中</span>
          <span style={{ color: 'var(--border-strong)' }}>·</span>
          <span style={{ color: 'var(--accent)' }}>Android {versionTag} 已上线</span>
        </div>

        {/* Interactive Q-Elastic `will.` Mark */}
        <div className="w-full max-w-[300px] mb-5">
          <InteractiveWillMark />
        </div>

        {/* Display Headline */}
        <h1
          className="text-3xl sm:text-5xl lg:text-[54px] font-semibold tracking-[-0.03em] leading-[1.16] max-w-3xl"
          style={{ color: 'var(--text-primary)' }}
        >
          把对话、计划与专注
          <br />
          收进你的
          <span style={{ color: 'var(--accent)' }}>专属 AI 空间</span>
        </h1>

        <p
          className="mt-5 text-[15.5px] sm:text-[17px] leading-relaxed max-w-2xl"
          style={{ color: 'var(--text-secondary)' }}
        >
          Will 是为高校学习、科研与项目推进打造的个人 AI 工作台。将自然分泡对话、6 维项目驾驶舱、离线截图识待办、时光简报与独立文件仓融为一体，让思考与执行回到自己的节奏。
        </p>

        {/* Primary CTA Row */}
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            onClick={onOpenApply}
            className="inline-flex items-center gap-2 px-6 h-12 rounded-2xl text-[15px] font-medium pressable cursor-pointer"
            style={{
              background: 'var(--accent)',
              color: 'var(--accent-contrast)',
              boxShadow: 'var(--shadow-user-bubble)',
            }}
          >
            <Sparkles size={16} />
            <span>申请内测资格</span>
            <ArrowRight size={16} />
          </button>

          <a
            href="#download"
            className="inline-flex items-center gap-2 px-6 h-12 rounded-2xl text-[15px] font-medium pressable hover:bg-[var(--bg-hover)]"
            style={{
              background: 'var(--bg-surface)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border-strong)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <Download size={16} />
            <span>下载客户端</span>
          </a>
        </div>

        <a
          href={WILL_APP_URL}
          className="mt-4 inline-flex items-center gap-1 text-xs font-medium hover:underline transition-opacity opacity-85 hover:opacity-100"
          style={{ color: 'var(--text-muted)' }}
        >
          <span>已有内测邀请码或账号？直接进入工作台</span>
          <ArrowRight size={13} />
        </a>

        {/* Subtle Trust Strip */}
        <div className="mt-10 flex flex-wrap items-center justify-center gap-x-6 gap-y-2.5">
          {HIGHLIGHTS.map(({ icon: Icon, text }) => (
            <div key={text} className="inline-flex items-center gap-2 text-xs" style={{ color: 'var(--text-muted)' }}>
              <Icon size={14} style={{ color: 'var(--accent)' }} />
              <span>{text}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
