import { useMemo, useState } from 'react'
import {
  ArrowUpRight,
  BellRing,
  Check,
  ChevronDown,
  Copy,
  Download,
  Globe,
  Laptop,
  ShieldCheck,
  Smartphone,
} from 'lucide-react'
import { WILL_APP_URL, type MobileReleaseInfo } from '../lib/api'
import { generateQrMatrix } from '../lib/qrcode'
import { useScrollReveal } from '../lib/useScrollReveal'
import { SlidingTabs } from './SlidingTabs'

interface Props {
  release: MobileReleaseInfo | null
  loadingRelease: boolean
  onReserveDesktop: () => void
}

type PwaGuideTab = 'desktop' | 'ios' | 'android'

const PWA_STEPS: Record<PwaGuideTab, { title: string; steps: string[] }> = {
  desktop: {
    title: 'Chrome / Edge 桌面一键安装（推荐）',
    steps: [
      '使用 Chrome 或 Edge 打开 Will 工作台（https://ameii-will.top:18760）',
      '点击地址栏右侧的「安装应用」图标，或打开设置页点击「安装到桌面」',
      '安装后将以独立无边框应用窗口运行，支持 Dock / 任务栏固定',
    ],
  },
  ios: {
    title: 'iPhone / iPad Safari 添加到主屏幕',
    steps: [
      '使用系统自带 Safari 浏览器访问 https://ameii-will.top:18760',
      '点击底部工具栏中间的「分享」按钮，向下滑动选择「添加到主屏幕」',
      '点击右上角「添加」，即可像原生 App 一样全屏沉浸使用',
    ],
  },
  android: {
    title: 'Android 优先推荐安装下方正式版 APK',
    steps: [
      '原生 APK 已深度适配 Android 15 全面屏、系统返回手势、番茄专注常亮与应用内自动更新',
      '如暂不便安装 APK，也可用 Chrome 访问工作台并选择「添加到主屏幕」',
    ],
  },
}

function formatBytes(bytes?: number): string {
  if (!bytes || bytes <= 0) return '约 3.0 MB'
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function formatDate(raw?: string): string {
  if (!raw) return '近期更新'
  const d = new Date(raw)
  if (Number.isNaN(d.getTime())) return raw.slice(0, 10)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function DownloadSection({ release, loadingRelease, onReserveDesktop }: Props) {
  const { ref, visible } = useScrollReveal()
  const [guideTab, setGuideTab] = useState<PwaGuideTab>('desktop')
  const [notesOpen, setNotesOpen] = useState(false)
  const [copiedSha, setCopiedSha] = useState(false)

  const apkUrl = release?.available && release.apk_url ? release.apk_url : ''
  const absoluteApkUrl = useMemo(() => {
    if (!apkUrl) return ''
    if (typeof window === 'undefined') return `https://ameii-will.top${apkUrl}`
    return `${window.location.origin}${apkUrl}`
  }, [apkUrl])

  const qrMatrix = useMemo(() => {
    if (!absoluteApkUrl) return null
    return generateQrMatrix(absoluteApkUrl)
  }, [absoluteApkUrl])

  function copySha() {
    if (!release?.sha256) return
    navigator.clipboard.writeText(release.sha256).then(() => {
      setCopiedSha(true)
      window.setTimeout(() => setCopiedSha(false), 1800)
    })
  }

  return (
    <section id="download" className="py-16 sm:py-24">
      <div
        ref={ref}
        data-visible={visible ? 'true' : 'false'}
        className="reveal-up max-w-6xl mx-auto px-5 sm:px-8"
      >
        <div className="text-center max-w-2xl mx-auto mb-12">
          <span
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium mb-3"
            style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
          >
            <Download size={12} />
            <span>多端协同与客户端下载</span>
          </span>
          <h2 className="text-2xl sm:text-4xl font-semibold tracking-tight">
            在手机、平板与电脑上，无缝接续你的节奏
          </h2>
          <p className="mt-2.5 text-sm sm:text-[15px]" style={{ color: 'var(--text-secondary)' }}>
            全端实时同步对话、专注清单与文件仓。Android 客户端支持应用内静默检查与一键热更新。
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
          {/* Featured Card: Android Native APK (7 cols) */}
          <div className="bento-card lg:col-span-7 rounded-3xl p-6 sm:p-7 flex flex-col justify-between gap-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <span
                    className="w-9 h-9 rounded-2xl inline-flex items-center justify-center"
                    style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
                  >
                    <Smartphone size={18} />
                  </span>
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-lg font-semibold tracking-tight">Android 原生客户端</h3>
                      <span
                        className="px-2 py-0.5 rounded-full text-[11px] font-medium"
                        style={{ background: 'var(--notion-emerald-bg)', color: 'var(--notion-emerald-text)' }}
                      >
                        {loadingRelease
                          ? '读取版本中…'
                          : release?.available && release.version_name
                            ? `正式版 v${release.version_name}`
                            : '内测发行版'}
                      </span>
                    </div>
                    <p className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
                      {release?.available
                        ? `${formatBytes(release.size_bytes)} · 发布于 ${formatDate(release.published_at)} · 支持应用内自动更新`
                        : '适配 Android 10+ · Edge-to-Edge 全面屏与番茄常亮'}
                    </p>
                  </div>
                </div>
                <p className="text-sm leading-relaxed pt-1" style={{ color: 'var(--text-secondary)' }}>
                  深度集成 Android 系统返回分级手势、主题沉浸状态栏、MediaStore 零权限导出文件与后台下载更新气泡。
                </p>
              </div>

              {/* Offline Generated SVG QR Code */}
              {qrMatrix && (
                <div
                  className="hidden sm:flex flex-col items-center gap-1.5 p-2.5 rounded-2xl shrink-0"
                  style={{ background: '#ffffff', border: '1px solid var(--border-subtle)' }}
                  title="手机扫码直接下载最新版 APK"
                >
                  <svg
                    viewBox={`0 0 ${qrMatrix.length + 4} ${qrMatrix.length + 4}`}
                    className="w-24 h-24 block"
                    shapeRendering="crispEdges"
                    aria-label="Android APK 下载二维码"
                  >
                    <rect width="100%" height="100%" fill="#ffffff" />
                    {qrMatrix.map((row, r) =>
                      row.map((dark, c) =>
                        dark ? (
                          <rect key={`${r}-${c}`} x={c + 2} y={r + 2} width={1} height={1} fill="#23302a" />
                        ) : null,
                      ),
                    )}
                  </svg>
                  <span className="text-[10.5px] font-medium" style={{ color: '#56685e' }}>
                    扫码下载 APK
                  </span>
                </div>
              )}
            </div>

            {/* Download Action + SHA256 */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3">
                {apkUrl ? (
                  <a
                    href={apkUrl}
                    download={release?.filename || 'Will.apk'}
                    className="inline-flex items-center gap-2 px-5 h-11 rounded-2xl text-sm font-medium pressable"
                    style={{
                      background: 'var(--accent)',
                      color: 'var(--accent-contrast)',
                      boxShadow: 'var(--shadow-user-bubble)',
                    }}
                  >
                    <Download size={16} />
                    <span>下载 Will-{release?.version_name ? `v${release.version_name}` : 'latest'}.apk</span>
                  </a>
                ) : (
                  <a
                    href={WILL_APP_URL}
                    className="inline-flex items-center gap-2 px-5 h-11 rounded-2xl text-sm font-medium pressable"
                    style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
                  >
                    <Globe size={16} />
                    <span>前往 Web 端查看最新包</span>
                  </a>
                )}

                {release?.sha256 && (
                  <button
                    type="button"
                    onClick={copySha}
                    className="inline-flex items-center gap-1.5 px-3.5 h-11 rounded-2xl text-xs font-mono pressable cursor-pointer hover:bg-[var(--bg-hover)]"
                    style={{
                      background: 'var(--bg-elevated)',
                      color: 'var(--text-secondary)',
                      border: '1px solid var(--border-subtle)',
                    }}
                    title="点击复制完整 SHA-256 校验值"
                  >
                    <ShieldCheck size={14} style={{ color: 'var(--accent)' }} />
                    <span>SHA-256: {release.sha256.slice(0, 12)}…</span>
                    {copiedSha ? <Check size={13} style={{ color: 'var(--success)' }} /> : <Copy size={12} />}
                  </button>
                )}
              </div>

              {/* Release Notes Accordion */}
              {release?.release_notes && release.release_notes.length > 0 && (
                <div
                  className="rounded-2xl px-4 py-3"
                  style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
                >
                  <button
                    type="button"
                    onClick={() => setNotesOpen((v) => !v)}
                    className="w-full flex items-center justify-between text-xs font-medium cursor-pointer"
                    style={{ color: 'var(--text-secondary)' }}
                  >
                    <span>查看 v{release.version_name} 更新日志（{release.release_notes.length} 项）</span>
                    <ChevronDown
                      size={15}
                      className="transition-transform duration-200"
                      style={{ transform: notesOpen ? 'rotate(180deg)' : 'rotate(0deg)' }}
                    />
                  </button>
                  <div className="accordion-grid" data-open={notesOpen ? 'true' : 'false'}>
                    <div className="accordion-inner">
                      <ul className="pt-2.5 space-y-1.5 text-xs list-disc pl-4" style={{ color: 'var(--text-secondary)' }}>
                        {release.release_notes.map((line) => (
                          <li key={line}>{line}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Right Column: Web/PWA + Desktop Planned (5 cols) */}
          <div className="lg:col-span-5 flex flex-col gap-5">
            {/* Web & PWA Card */}
            <div className="bento-card rounded-3xl p-6 flex-1 flex flex-col justify-between gap-4">
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <span
                      className="w-9 h-9 rounded-2xl inline-flex items-center justify-center"
                      style={{ background: 'var(--notion-blue-bg)', color: 'var(--notion-blue-text)' }}
                    >
                      <Globe size={18} />
                    </span>
                    <div>
                      <h3 className="text-base font-semibold">Web 工作台与 PWA 轻应用</h3>
                      <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
                        Windows · macOS · iOS · iPadOS 即开即用
                      </p>
                    </div>
                  </div>
                  <a
                    href={WILL_APP_URL}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl text-xs font-medium pressable"
                    style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)' }}
                  >
                    <span>打开</span>
                    <ArrowUpRight size={13} />
                  </a>
                </div>

                <SlidingTabs<PwaGuideTab>
                  size="xs"
                  rounded="xl"
                  layout="grid"
                  value={guideTab}
                  onChange={setGuideTab}
                  items={[
                    { id: 'desktop', label: '桌面 PWA' },
                    { id: 'ios', label: 'iOS Safari' },
                    { id: 'android', label: 'Android 说明' },
                  ]}
                />

                <div
                  className="rounded-2xl p-3.5 space-y-1.5 text-xs"
                  style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
                >
                  <div className="font-medium" style={{ color: 'var(--text-primary)' }}>
                    {PWA_STEPS[guideTab].title}
                  </div>
                  <ol className="space-y-1 list-decimal pl-4 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                    {PWA_STEPS[guideTab].steps.map((step) => (
                      <li key={step}>{step}</li>
                    ))}
                  </ol>
                </div>
              </div>
            </div>

            {/* Windows / macOS Native Planned Card */}
            <div className="bento-card rounded-3xl p-5 flex items-center justify-between gap-4">
              <div className="flex items-start gap-3 min-w-0">
                <span
                  className="w-9 h-9 rounded-2xl inline-flex items-center justify-center shrink-0"
                  style={{ background: 'var(--notion-amber-bg)', color: 'var(--notion-amber-text)' }}
                >
                  <Laptop size={17} />
                </span>
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <h3 className="text-sm font-semibold">Windows / macOS 原生客户端</h3>
                    <span
                      className="px-2 py-0.5 rounded-full text-[10.5px] font-medium"
                      style={{ background: 'var(--bg-elevated)', color: 'var(--text-muted)' }}
                    >
                      规划中
                    </span>
                  </div>
                  <p className="text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                    支持全局快捷键呼出、系统托盘常驻与本地目录桥接。
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onReserveDesktop}
                className="shrink-0 inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-medium pressable cursor-pointer"
                style={{
                  background: 'var(--bg-elevated)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                <BellRing size={13} style={{ color: 'var(--accent)' }} />
                <span>预约通知</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
