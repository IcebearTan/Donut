import { Cpu, FileCode2, Lock, Server } from 'lucide-react'
import { useScrollReveal } from '../lib/useScrollReveal'

const PILLARS = [
  {
    icon: Server,
    accentBg: 'var(--accent-soft)',
    accentColor: 'var(--accent)',
    title: '校园网私有独立部署',
    desc: '部署于校内独立服务器，全链路 TLS 1.3 加密传输。你的学习记录、科研笔记与项目进度留在可控边界内，不流向公网营销平台。',
  },
  {
    icon: Lock,
    accentBg: 'var(--notion-blue-bg)',
    accentColor: 'var(--notion-blue-text)',
    title: '账号级物理隔离沙箱',
    desc: '每位受邀用户拥有专属 OpenClaw 智能体、独立 SQLite 账本与隔离文件仓。系统在底层强制校验会话与路径边界，绝不跨号越权。',
  },
  {
    icon: Cpu,
    accentBg: 'var(--notion-amber-bg)',
    accentColor: 'var(--notion-amber-text)',
    title: '纯内存离线 OCR 识别',
    desc: '无论是课程群截图识待办，还是支付截图随手记账，均由本地 RapidOCR 子进程在内存瞬时完成解析，原始图片不落盘、不上传外部云端。',
  },
  {
    icon: FileCode2,
    accentBg: 'var(--notion-purple-bg)',
    accentColor: 'var(--notion-purple-text)',
    title: '透明可迁移的纯文本记忆',
    desc: '没有黑盒锁定。助手人设、项目记忆（MEMORY.md）与技能库均以标准 Markdown 保存，你随时可以查阅、编辑或一键打包带走。',
  },
]

export function ArchitectureSection() {
  const { ref, visible } = useScrollReveal()

  return (
    <section id="security" className="py-16 sm:py-24">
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
            <Lock size={12} />
            <span>隐私与工程基座</span>
          </span>
          <h2 className="text-2xl sm:text-4xl font-semibold tracking-tight leading-tight">
            安心把重要思考交出去的前提，
            <br className="hidden sm:inline" />
            是每一层边界都经得起审视
          </h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 sm:gap-5">
          {PILLARS.map(({ icon: Icon, accentBg, accentColor, title, desc }) => (
            <article key={title} className="bento-card rounded-3xl p-6 space-y-3">
              <span
                className="w-10 h-10 rounded-2xl inline-flex items-center justify-center"
                style={{ background: accentBg, color: accentColor }}
              >
                <Icon size={18} />
              </span>
              <h3 className="text-lg font-semibold tracking-tight">{title}</h3>
              <p className="text-sm leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                {desc}
              </p>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}
