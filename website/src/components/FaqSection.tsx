import { useState } from 'react'
import { ChevronDown, HelpCircle } from 'lucide-react'
import { useScrollReveal } from '../lib/useScrollReveal'

const FAQS = [
  {
    q: '如何获得 Will 的内测邀请码？',
    a: '点击页面任意「申请内测资格」按钮，填写你的姓名、常用邮箱（推荐使用校内邮箱）与使用场景即可提交申请。提交后会立即获得专属回执码，管理员审核通过后将通过邮箱或联系渠道发放邀请码，你也可以随时凭邮箱与回执码在弹窗中查询审核进度。',
  },
  {
    q: '校园网外可以正常访问 Will 吗？',
    a: 'Will 部署在中山大学校园网服务器上，在校内无线/有线网下可极速直连；离校时连接学校 VPN 即可正常使用 Web 工作台与 Android 客户端，所有数据均实时同步。',
  },
  {
    q: 'Android 安装 APK 时提示「未知来源应用」怎么办？',
    a: '由于 Will 目前面向校内小范围受邀内测、暂未上架商业应用商店，安装时系统会例行提示允许浏览器安装未知应用。我们的正式 APK 均由独立密钥签名，并在下载区公开 SHA-256 校验值供核验；安装完成后支持应用内自动检查与静默更新。',
  },
  {
    q: 'iPhone / iPad 和 Mac / Windows 电脑如何使用？',
    a: '目前可以直接通过浏览器访问 https://ameii-will.top:18760，并按下载区指引将其作为 PWA 轻应用安装到桌面或 iOS 主屏幕，获得与原生应用几乎一致的全屏沉浸体验。Windows / macOS 原生桌面端已在规划中，可在下载区预约上线通知。',
  },
  {
    q: '内测期间使用是否收费？有对话次数限制吗？',
    a: '校内试点内测阶段免费面向受邀同学与老师开放。为保障校园服务器与模型算力的稳定供给，系统设置了宽松的每日对话额度护栏（零点自动刷新），随手记账、番茄钟、专注清单与离线 OCR 等本地工具完全不消耗额度。',
  },
  {
    q: '我的对话、笔记和上传的文件会被别人看到吗？',
    a: '不会。Will 为每位注册用户独立创建专属 OpenClaw 工作区、文件仓与隔离数据库，后端所有接口均严格绑定登录态与个人目录路径，账号之间完全物理隔离。',
  },
]

export function FaqSection() {
  const { ref, visible } = useScrollReveal()
  const [openIdx, setOpenIdx] = useState<number | null>(0)

  return (
    <section id="faq" className="py-16 sm:py-24">
      <div
        ref={ref}
        data-visible={visible ? 'true' : 'false'}
        className="reveal-up max-w-3xl mx-auto px-5 sm:px-8"
      >
        <div className="text-center mb-10">
          <span
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium mb-3"
            style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
          >
            <HelpCircle size={12} />
            <span>常见问题</span>
          </span>
          <h2 className="text-2xl sm:text-3xl font-semibold tracking-tight">你可能关心的问题</h2>
        </div>

        <div className="space-y-3">
          {FAQS.map((item, idx) => {
            const isOpen = openIdx === idx
            return (
              <div
                key={item.q}
                className="rounded-2xl px-5 py-4 transition-colors"
                style={{
                  background: 'var(--bg-surface)',
                  border: `1px solid ${isOpen ? 'var(--border-strong)' : 'var(--border-subtle)'}`,
                  boxShadow: 'var(--shadow-sm)',
                }}
              >
                <button
                  type="button"
                  onClick={() => setOpenIdx(isOpen ? null : idx)}
                  aria-expanded={isOpen}
                  className="w-full flex items-center justify-between gap-4 text-left cursor-pointer"
                >
                  <span className="text-[15px] font-medium leading-snug" style={{ color: 'var(--text-primary)' }}>
                    {item.q}
                  </span>
                  <ChevronDown
                    size={16}
                    className="shrink-0 transition-transform duration-200"
                    style={{
                      color: 'var(--text-muted)',
                      transform: isOpen ? 'rotate(180deg)' : 'rotate(0deg)',
                    }}
                  />
                </button>
                <div className="accordion-grid" data-open={isOpen ? 'true' : 'false'}>
                  <div className="accordion-inner">
                    <p
                      className="pt-3 text-sm leading-relaxed"
                      style={{ color: 'var(--text-secondary)' }}
                    >
                      {item.a}
                    </p>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </section>
  )
}
