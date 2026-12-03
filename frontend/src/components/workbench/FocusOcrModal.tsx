import { useEffect, useRef, useState } from 'react'
import { Check, Loader2, ScanText, Trash2, Upload, X } from 'lucide-react'
import {
  api,
  type CockpitProject,
  type FocusOcrCandidate,
  type FocusState,
} from '../../api/client'
import { URGENCY_META } from './focusMeta'
import { BACK_PRIORITY, useBackHandler } from '../../utils/nativeBridge'

export function FocusOcrModal({
  onClose,
  onConfirmed,
}: {
  onClose: () => void
  onConfirmed: (next: FocusState, msg: string) => void
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [extracting, setExtracting] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [summary, setSummary] = useState('')
  const [candidates, setCandidates] = useState<FocusOcrCandidate[]>([])
  const [projects, setProjects] = useState<CockpitProject[]>([])
  const [targetProjectId, setTargetProjectId] = useState('')
  const [err, setErr] = useState('')
  useBackHandler(true, () => { if (!extracting && !confirming) onClose() }, BACK_PRIORITY.MODAL)

  useEffect(() => {
    void api
      .getCockpitState()
      .then((res) => setProjects(res.projects.filter((p) => p.status !== '已结项')))
      .catch(() => {})
  }, [])

  async function handleFile(file: File | null | undefined) {
    if (!file) return
    setExtracting(true)
    setErr('')
    try {
      const res = await api.extractFocusFromScreenshot(file)
      setSummary(res.summary)
      setCandidates(res.candidates)
    } catch (error) {
      setErr(error instanceof Error ? error.message : '截图识别失败')
    } finally {
      setExtracting(false)
    }
  }

  function updateCandidate(idx: number, patch: Partial<FocusOcrCandidate>) {
    setCandidates((prev) => prev.map((c, i) => (i === idx ? { ...c, ...patch } : c)))
  }

  function removeCandidate(idx: number) {
    setCandidates((prev) => prev.filter((_, i) => i !== idx))
  }

  async function handleConfirm() {
    const valid = candidates.filter((c) => c.title.trim())
    if (valid.length === 0) return
    setConfirming(true)
    setErr('')
    try {
      const res = await api.confirmFocusOcr(valid, targetProjectId || null)
      const extra =
        res.synced_cockpit_tasks > 0 ? `，并同步 ${res.synced_cockpit_tasks} 项至项目驾驶舱` : ''
      onConfirmed(res.focus, `已导入 ${res.added_count} 项到今日焦点${extra}`)
    } catch (error) {
      setErr(error instanceof Error ? error.message : '导入失败')
    } finally {
      setConfirming(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 animate-backdrop-in"
      style={{ background: 'rgba(18, 26, 21, 0.48)' }}
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-xl max-h-[85vh] flex flex-col rounded-3xl overflow-hidden animate-modal-in"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-md)',
        }}
      >
        <div
          className="px-5 py-4 flex items-center justify-between"
          style={{ borderBottom: '1px solid var(--border-subtle)' }}
        >
          <div className="flex items-center gap-2">
            <ScanText size={17} style={{ color: 'var(--accent)' }} />
            <h3 className="text-sm font-semibold">截图提取待办与 DDL（离线 RapidOCR）</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-xl sidebar-row cursor-pointer"
            style={{ color: 'var(--text-muted)' }}
          >
            <X size={16} />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4">
          <input
            ref={inputRef}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            className="hidden"
            onChange={(e) => void handleFile(e.target.files?.[0])}
          />

          <button
            type="button"
            disabled={extracting}
            onClick={() => inputRef.current?.click()}
            className="w-full rounded-2xl p-6 flex flex-col items-center justify-center gap-2 text-center cursor-pointer transition-colors"
            style={{
              background: 'var(--bg-elevated)',
              border: '1.5px dashed var(--border-strong)',
              color: 'var(--text-secondary)',
            }}
          >
            {extracting ? (
              <>
                <Loader2 size={20} className="animate-spin" style={{ color: 'var(--accent)' }} />
                <span className="text-xs">正在离线识别截图中的课表 / 课程群通知…</span>
              </>
            ) : (
              <>
                <Upload size={20} style={{ color: 'var(--accent)' }} />
                <span className="text-sm font-medium" style={{ color: 'var(--text-primary)' }}>
                  选择课程群通知、作业 DDL 或课表截图
                </span>
                <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
                  本地零 Token 识别，仅在确认后写入今日焦点，原图不落盘
                </span>
              </>
            )}
          </button>

          {err && (
            <div
              className="px-3.5 py-2.5 rounded-xl text-xs"
              style={{ background: 'var(--notion-rose-bg)', color: 'var(--danger)' }}
            >
              {err}
            </div>
          )}

          {candidates.length > 0 && (
            <div className="space-y-3">
              {summary && (
                <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
                  {summary}
                </p>
              )}
              {candidates.map((item, idx) => (
                <div
                  key={idx}
                  className="p-3.5 rounded-2xl space-y-2.5"
                  style={{
                    background: 'var(--bg-page)',
                    border: '1px solid var(--border-subtle)',
                  }}
                >
                  <div className="flex items-center gap-2">
                    <input
                      value={item.title}
                      onChange={(e) => updateCandidate(idx, { title: e.target.value })}
                      className="portal-field flex-1 px-3 py-1.5 rounded-xl text-xs font-medium outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => removeCandidate(idx)}
                      className="p-1.5 rounded-lg sidebar-row cursor-pointer"
                      style={{ color: 'var(--text-muted)' }}
                      title="移除"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <select
                      value={item.urgency}
                      onChange={(e) =>
                        updateCandidate(idx, {
                          urgency: e.target.value as FocusOcrCandidate['urgency'],
                        })
                      }
                      className="portal-field px-2.5 py-1.5 rounded-xl text-xs outline-none"
                    >
                      {(['must', 'soon', 'plan'] as const).map((u) => (
                        <option key={u} value={u}>
                          {URGENCY_META[u].label}
                        </option>
                      ))}
                    </select>
                    <input
                      value={item.tag}
                      onChange={(e) => updateCandidate(idx, { tag: e.target.value })}
                      placeholder="标签"
                      className="portal-field px-2.5 py-1.5 rounded-xl text-xs outline-none"
                    />
                    <input
                      value={item.countdown}
                      onChange={(e) => updateCandidate(idx, { countdown: e.target.value })}
                      placeholder="截止 / 倒计时"
                      className="portal-field px-2.5 py-1.5 rounded-xl text-xs outline-none"
                    />
                  </div>
                </div>
              ))}

              {projects.length > 0 && (
                <label
                  className="flex items-center justify-between gap-3 pt-1 text-xs"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  <span>同时归入项目驾驶舱（可选）</span>
                  <select
                    value={targetProjectId}
                    onChange={(e) => setTargetProjectId(e.target.value)}
                    className="portal-field px-3 py-1.5 rounded-xl text-xs outline-none"
                  >
                    <option value="">仅导入今日焦点</option>
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.domain} · {p.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>
          )}
        </div>

        <div
          className="px-5 py-3.5 flex justify-end gap-2"
          style={{ borderTop: '1px solid var(--border-subtle)' }}
        >
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl text-xs sidebar-row cursor-pointer"
            style={{ color: 'var(--text-secondary)' }}
          >
            取消
          </button>
          <button
            type="button"
            disabled={confirming || candidates.length === 0}
            onClick={() => void handleConfirm()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-45"
            style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
          >
            {confirming ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}
            <span>确认导入（{candidates.length}）</span>
          </button>
        </div>
      </div>
    </div>
  )
}
