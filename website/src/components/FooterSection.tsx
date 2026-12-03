import { ArrowRight, ArrowUpRight, Search, Sparkles } from 'lucide-react'
import { WILL_APP_URL, type MobileReleaseInfo } from '../lib/api'

interface Props {
  release: MobileReleaseInfo | null
  onOpenApply: () => void
  onOpenStatus: () => void
}

export function FooterSection({ release, onOpenApply, onOpenStatus }: Props) {
  const versionText = release?.available && release.version_name ? `v${release.version_name}` : 'v1.3'

  return (
    <>
      {/* Closing Botanical CTA Banner */}
      <section className="py-12 sm:py-20 px-5 sm:px-8">
        <div
          className="will-cta-canvas max-w-5xl mx-auto rounded-[32px] p-8 sm:p-14 text-center space-y-6"
          style={{ border: '1px solid var(--border-subtle)', boxShadow: 'var(--shadow-card)' }}
        >
          <img
            src="/brand/wordmark.svg"
            alt="will."
            className="h-10 sm:h-12 mx-auto select-none"
          />
          <h2 className="text-2xl sm:text-4xl font-semibold tracking-tight leading-tight">
            准备好回到自己的节奏了吗？
          </h2>
          <p className="text-sm sm:text-base max-w-xl mx-auto leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            提交 1 分钟内测申请，解锁属于你的独立 AI 学习与科研工作台。
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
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
              <span>立即申请内测</span>
              <ArrowRight size={16} />
            </button>
            <button
              type="button"
              onClick={onOpenStatus}
              className="inline-flex items-center gap-2 px-5 h-12 rounded-2xl text-sm font-medium pressable cursor-pointer hover:bg-[var(--bg-hover)]"
              style={{
                background: 'var(--bg-surface)',
                color: 'var(--text-primary)',
                border: '1px solid var(--border-strong)',
              }}
            >
              <Search size={15} />
              <span>查询申请进度</span>
            </button>
            <a
              href={WILL_APP_URL}
              className="inline-flex items-center gap-1.5 px-5 h-12 rounded-2xl text-sm font-medium pressable hover:bg-[var(--bg-hover)]"
              style={{ color: 'var(--text-secondary)' }}
            >
              <span>进入工作台</span>
              <ArrowUpRight size={15} />
            </a>
          </div>
        </div>
      </section>

      {/* Minimal Footer */}
      <footer
        className="py-10 px-5 sm:px-8"
        style={{ borderTop: '1px solid var(--border-subtle)' }}
      >
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-4 text-xs" style={{ color: 'var(--text-muted)' }}>
          <div className="flex items-center gap-2.5">
            <img src="/brand/app-icon.svg" alt="Will" className="w-6 h-6 rounded-lg" />
            <span className="font-semibold text-[13px]" style={{ color: 'var(--text-primary)' }}>
              Will
            </span>
            <span>·</span>
            <span>个人 AI 学习与项目工作台（{versionText}）</span>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-x-5 gap-y-1.5">
            <a href="#features" className="hover:underline">核心能力</a>
            <a href="#download" className="hover:underline">客户端下载</a>
            <a href={WILL_APP_URL} className="hover:underline">工作台登录</a>
            <span>校内私有部署 · 仅限受邀内测使用</span>
          </div>
        </div>
      </footer>
    </>
  )
}
