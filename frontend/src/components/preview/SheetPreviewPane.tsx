import { useEffect, useMemo, useState } from 'react'
import { Loader2, Search, Table2, X } from 'lucide-react'
import {
  decodeTextSmart,
  normalizeExt,
  type PreviewFileTarget,
} from '../../utils/filePreviewBus'

interface Props {
  file: PreviewFileTarget
}

interface ParsedSheet {
  name: string
  rows: string[][]
  maxCols: number
}

const ROW_STEP = 300

function colLetter(index: number): string {
  let n = index
  let s = ''
  while (n >= 0) {
    s = String.fromCharCode((n % 26) + 65) + s
    n = Math.floor(n / 26) - 1
  }
  return s
}

export function SheetPreviewPane({ file }: Props) {
  const [sheets, setSheets] = useState<ParsedSheet[]>([])
  const [activeSheetIdx, setActiveSheetIdx] = useState(0)
  const [searchTerm, setSearchTerm] = useState('')
  const [rowLimit, setRowLimit] = useState(ROW_STEP)
  const [encodingNote, setEncodingNote] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const ext = normalizeExt(file.name, file.ext)

  useEffect(() => {
    let cancelled = false
    const ctrl = new AbortController()
    setLoading(true)
    setError(null)
    setSheets([])
    setActiveSheetIdx(0)
    setSearchTerm('')
    setRowLimit(ROW_STEP)
    setEncodingNote(null)

    async function load() {
      try {
        const res = await fetch(file.url, { credentials: 'include', signal: ctrl.signal })
        if (!res.ok) throw new Error(`读取表格失败 (${res.status})`)
        const buf = await res.arrayBuffer()
        if (cancelled) return

        const XLSX = await import('xlsx')
        if (cancelled) return

        let wb: ReturnType<typeof XLSX.read>
        if (ext === '.csv' || ext === '.tsv') {
          const decoded = decodeTextSmart(buf)
          setEncodingNote(decoded.encoding)
          wb = XLSX.read(decoded.text, {
            type: 'string',
            FS: ext === '.tsv' ? '\t' : undefined,
          })
        } else {
          wb = XLSX.read(new Uint8Array(buf), { type: 'array', cellDates: false })
        }

        const parsed: ParsedSheet[] = wb.SheetNames.map((name) => {
          const ws = wb.Sheets[name]
          const rawRows = XLSX.utils.sheet_to_json<unknown[]>(ws, {
            header: 1,
            raw: false,
            defval: '',
          })
          const rows = rawRows.map((r) =>
            Array.isArray(r) ? r.map((cell) => (cell == null ? '' : String(cell))) : [],
          )
          // Trim trailing completely empty rows
          while (rows.length > 0 && rows[rows.length - 1].every((c) => c === '')) {
            rows.pop()
          }
          let maxCols = 0
          for (const r of rows) {
            if (r.length > maxCols) maxCols = r.length
          }
          return { name, rows, maxCols: Math.min(Math.max(maxCols, 1), 80) }
        })

        setSheets(parsed)
      } catch (err) {
        if (cancelled || (err as { name?: string })?.name === 'AbortError') return
        setError(err instanceof Error ? err.message : '表格解析失败，请点击右上角下载查看')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    void load()
    return () => {
      cancelled = true
      ctrl.abort()
    }
  }, [file.url, ext])

  const activeSheet = sheets[activeSheetIdx]
  const needle = searchTerm.trim().toLowerCase()

  const filteredRows = useMemo(() => {
    if (!activeSheet) return []
    const indexed = activeSheet.rows.map((cells, idx) => ({ rowNo: idx + 1, cells }))
    if (!needle) return indexed
    return indexed.filter((r) => r.cells.some((c) => c.toLowerCase().includes(needle)))
  }, [activeSheet, needle])

  const visibleRows = filteredRows.slice(0, rowLimit)
  const hasMoreRows = filteredRows.length > rowLimit

  if (loading) {
    return (
      <div
        className="flex-1 flex flex-col items-center justify-center gap-2.5 py-20 text-sm"
        style={{ color: 'var(--text-muted)' }}
      >
        <Loader2 size={20} className="animate-spin" />
        <span>正在解析电子表格…</span>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex-1 flex items-center justify-center p-6 text-sm" style={{ color: 'var(--danger)' }}>
        {error}
      </div>
    )
  }

  if (!activeSheet) {
    return (
      <div className="flex-1 flex items-center justify-center p-6 text-sm" style={{ color: 'var(--text-muted)' }}>
        该表格文件没有可展示的工作表。
      </div>
    )
  }

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      {/* Toolbar: Sheet tabs + In-sheet Search */}
      <div
        className="flex flex-wrap items-center justify-between gap-2 px-3 sm:px-4 py-2 shrink-0"
        style={{
          background: 'var(--bg-sidebar)',
          borderBottom: '1px solid var(--border-subtle)',
        }}
      >
        <div className="flex items-center gap-1.5 overflow-x-auto max-w-full">
          {sheets.map((s, idx) => {
            const active = idx === activeSheetIdx
            return (
              <button
                key={`${s.name}:${idx}`}
                type="button"
                onClick={() => {
                  setActiveSheetIdx(idx)
                  setRowLimit(ROW_STEP)
                }}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium whitespace-nowrap cursor-pointer transition-colors"
                style={{
                  background: active ? 'var(--accent)' : 'var(--bg-surface)',
                  color: active ? 'var(--accent-contrast)' : 'var(--text-secondary)',
                  border: active ? '1px solid transparent' : '1px solid var(--border-subtle)',
                }}
              >
                <Table2 size={12} />
                <span>{s.name}</span>
                <span className="opacity-70 tabular-nums text-[10.5px]">({s.rows.length})</span>
              </button>
            )
          })}
        </div>

        <div className="flex items-center gap-2 flex-1 sm:flex-initial justify-end min-w-[180px]">
          <div
            className="flex items-center gap-1.5 px-2.5 h-8 rounded-lg flex-1 sm:w-52"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            <Search size={13} style={{ color: 'var(--text-muted)' }} className="shrink-0" />
            <input
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="核对单元格关键词…"
              className="flex-1 min-w-0 bg-transparent outline-none text-xs"
              style={{ color: 'var(--text-primary)' }}
            />
            {searchTerm && (
              <button
                type="button"
                onClick={() => setSearchTerm('')}
                className="cursor-pointer p-0.5"
                style={{ color: 'var(--text-muted)' }}
              >
                <X size={12} />
              </button>
            )}
          </div>
          <span className="text-[11px] tabular-nums shrink-0" style={{ color: 'var(--text-muted)' }}>
            {needle ? `命中 ${filteredRows.length} 行` : `${activeSheet.rows.length} 行`}
            {encodingNote ? ` · ${encodingNote}` : ''}
          </span>
        </div>
      </div>

      {/* Spreadsheet Grid */}
      <div className="flex-1 min-h-0 overflow-auto">
        {visibleRows.length === 0 ? (
          <div className="py-16 text-center text-sm" style={{ color: 'var(--text-muted)' }}>
            {needle ? `当前工作表中未找到包含「${searchTerm}」的行` : '当前工作表为空'}
          </div>
        ) : (
          <table className="border-collapse text-xs w-max min-w-full">
            <thead>
              <tr>
                <th
                  className="sticky top-0 left-0 z-20 px-2.5 py-1.5 text-center font-medium tabular-nums select-none"
                  style={{
                    background: 'var(--bg-elevated)',
                    color: 'var(--text-muted)',
                    borderRight: '1px solid var(--border-subtle)',
                    borderBottom: '1px solid var(--border-strong)',
                  }}
                >
                  #
                </th>
                {Array.from({ length: activeSheet.maxCols }, (_, ci) => (
                  <th
                    key={ci}
                    className="sticky top-0 z-10 px-3 py-1.5 text-left font-medium select-none"
                    style={{
                      background: 'var(--bg-elevated)',
                      color: 'var(--text-muted)',
                      borderRight: '1px solid var(--border-subtle)',
                      borderBottom: '1px solid var(--border-strong)',
                    }}
                  >
                    {colLetter(ci)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visibleRows.map(({ rowNo, cells }) => {
                const isFirstHeader = rowNo === 1 && !needle
                return (
                  <tr
                    key={rowNo}
                    style={{
                      background: isFirstHeader ? 'var(--bg-sidebar)' : 'var(--bg-surface)',
                    }}
                  >
                    <td
                      className="sticky left-0 z-10 px-2.5 py-1.5 text-center tabular-nums select-none"
                      style={{
                        background: 'var(--bg-elevated)',
                        color: 'var(--text-muted)',
                        borderRight: '1px solid var(--border-subtle)',
                        borderBottom: '1px solid var(--border-subtle)',
                      }}
                    >
                      {rowNo}
                    </td>
                    {Array.from({ length: activeSheet.maxCols }, (_, ci) => {
                      const val = cells[ci] ?? ''
                      const hit = Boolean(needle && val.toLowerCase().includes(needle))
                      return (
                        <td
                          key={ci}
                          className={`px-3 py-1.5 max-w-[320px] whitespace-pre-wrap break-words align-top ${
                            isFirstHeader ? 'font-semibold' : ''
                          }`}
                          style={{
                            color: 'var(--text-primary)',
                            background: hit ? 'var(--notion-amber-bg)' : undefined,
                            borderRight: '1px solid var(--border-subtle)',
                            borderBottom: '1px solid var(--border-subtle)',
                          }}
                        >
                          {val}
                        </td>
                      )
                    })}
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}

        {hasMoreRows && (
          <div className="py-4 flex justify-center">
            <button
              type="button"
              onClick={() => setRowLimit((n) => n + ROW_STEP)}
              className="px-4 py-2 rounded-xl text-xs font-medium sidebar-row pressable cursor-pointer"
              style={{
                background: 'var(--bg-elevated)',
                color: 'var(--text-primary)',
                border: '1px solid var(--border-subtle)',
              }}
            >
              加载更多行（已展示 {visibleRows.length} / {filteredRows.length} 行）
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
