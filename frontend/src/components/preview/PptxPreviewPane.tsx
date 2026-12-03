import { useEffect, useMemo, useState } from 'react'
import { Loader2, Presentation, Search, StickyNote, X } from 'lucide-react'
import type { PreviewFileTarget } from '../../utils/filePreviewBus'

interface Props {
  file: PreviewFileTarget
}

interface ParsedSlide {
  index: number
  title: string
  paragraphs: string[]
  tables: string[][][]
  notes: string[]
  imageUrls: string[]
}

function getElementsByLocalName(root: Document | Element, localName: string): Element[] {
  const all = root.getElementsByTagName('*')
  const matched: Element[] = []
  for (let i = 0; i < all.length; i += 1) {
    const el = all[i]
    if (el.localName === localName) matched.push(el)
  }
  return matched
}

function extractParagraphsFromElement(el: Element): string[] {
  const paras: string[] = []
  const pNodes = getElementsByLocalName(el, 'p')
  for (const p of pNodes) {
    const texts = getElementsByLocalName(p, 't')
      .map((t) => t.textContent || '')
      .join('')
      .trim()
    if (texts) paras.push(texts)
  }
  return paras
}

function resolvePptxMediaPath(slideDir: string, target: string): string {
  const raw = target.startsWith('/') ? target.slice(1) : `${slideDir}/${target}`
  const parts: string[] = []
  for (const seg of raw.split('/')) {
    if (!seg || seg === '.') continue
    if (seg === '..') parts.pop()
    else parts.push(seg)
  }
  return parts.join('/')
}

export function PptxPreviewPane({ file }: Props) {
  const [slides, setSlides] = useState<ParsedSlide[]>([])
  const [searchTerm, setSearchTerm] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    const ctrl = new AbortController()
    const createdBlobUrls: string[] = []

    setLoading(true)
    setError(null)
    setSlides([])
    setSearchTerm('')

    async function load() {
      try {
        const res = await fetch(file.url, { credentials: 'include', signal: ctrl.signal })
        if (!res.ok) throw new Error(`读取 PPTX 失败 (${res.status})`)
        const buf = await res.arrayBuffer()
        if (cancelled) return

        const JSZip = (await import('jszip')).default
        if (cancelled) return

        const zip = await JSZip.loadAsync(buf)
        const slideFiles = Object.keys(zip.files)
          .filter((name) => /^ppt\/slides\/slide(\d+)\.xml$/i.test(name))
          .sort((a, b) => {
            const na = Number(a.match(/slide(\d+)\.xml$/i)?.[1] || 0)
            const nb = Number(b.match(/slide(\d+)\.xml$/i)?.[1] || 0)
            return na - nb
          })

        const parser = new DOMParser()
        const parsedSlides: ParsedSlide[] = []

        for (let i = 0; i < slideFiles.length; i += 1) {
          const slidePath = slideFiles[i]
          const slideXml = await zip.file(slidePath)?.async('string')
          if (!slideXml) continue

          const doc = parser.parseFromString(slideXml, 'application/xml')
          const tables: string[][][] = []
          const tableElements = getElementsByLocalName(doc, 'tbl')
          const tableCellNodes = new Set<Element>()
          for (const tbl of tableElements) {
            const rows: string[][] = []
            for (const tr of getElementsByLocalName(tbl, 'tr')) {
              const row: string[] = []
              for (const tc of getElementsByLocalName(tr, 'tc')) {
                tableCellNodes.add(tc)
                const cellText = extractParagraphsFromElement(tc).join('\n')
                row.push(cellText)
              }
              if (row.length > 0) rows.push(row)
            }
            if (rows.length > 0) tables.push(rows)
          }

          // Collect non-table paragraphs
          const paragraphs: string[] = []
          for (const p of getElementsByLocalName(doc, 'p')) {
            let parent: Element | null = p.parentElement
            let insideTable = false
            while (parent) {
              if (tableCellNodes.has(parent)) {
                insideTable = true
                break
              }
              parent = parent.parentElement
            }
            if (insideTable) continue
            const txt = getElementsByLocalName(p, 't')
              .map((t) => t.textContent || '')
              .join('')
              .trim()
            if (txt) paragraphs.push(txt)
          }

          // Parse relationships for embedded media & speaker notes
          const slideName = slidePath.split('/').pop() || ''
          const relsPath = `ppt/slides/_rels/${slideName}.rels`
          const relsXml = await zip.file(relsPath)?.async('string')
          const imageUrls: string[] = []
          const notes: string[] = []

          if (relsXml) {
            const relsDoc = parser.parseFromString(relsXml, 'application/xml')
            for (const rel of getElementsByLocalName(relsDoc, 'Relationship')) {
              const type = rel.getAttribute('Type') || ''
              const target = rel.getAttribute('Target') || ''
              if (!target) continue
              const resolved = resolvePptxMediaPath('ppt/slides', target)

              if (type.includes('/image')) {
                const mediaFile = zip.file(resolved)
                if (mediaFile && !/\.(emf|wmf)$/i.test(resolved)) {
                  const blob = await mediaFile.async('blob')
                  const url = URL.createObjectURL(blob)
                  createdBlobUrls.push(url)
                  imageUrls.push(url)
                }
              } else if (type.includes('/notesSlide')) {
                const notesXml = await zip.file(resolved)?.async('string')
                if (notesXml) {
                  const notesDoc = parser.parseFromString(notesXml, 'application/xml')
                  const extracted = extractParagraphsFromElement(notesDoc.documentElement).filter(
                    (line) => !/^\d+$/.test(line),
                  )
                  notes.push(...extracted)
                }
              }
            }
          }

          const title = paragraphs[0] || `第 ${i + 1} 页`
          const bodyParagraphs = paragraphs.length > 0 ? paragraphs.slice(1) : []
          parsedSlides.push({
            index: i + 1,
            title,
            paragraphs: bodyParagraphs,
            tables,
            notes,
            imageUrls,
          })
        }

        if (!cancelled) {
          setSlides(parsedSlides)
        }
      } catch (err) {
        if (cancelled || (err as { name?: string })?.name === 'AbortError') return
        setError(err instanceof Error ? err.message : 'PPTX 解析失败，请点击右上角下载查看')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    void load()
    return () => {
      cancelled = true
      ctrl.abort()
      for (const u of createdBlobUrls) URL.revokeObjectURL(u)
    }
  }, [file.url])

  const needle = searchTerm.trim().toLowerCase()
  const visibleSlides = useMemo(() => {
    if (!needle) return slides
    return slides.filter((s) => {
      const hay = [
        s.title,
        ...s.paragraphs,
        ...s.notes,
        ...s.tables.flatMap((t) => t.flat()),
      ]
        .join('\n')
        .toLowerCase()
      return hay.includes(needle)
    })
  }, [slides, needle])

  if (loading) {
    return (
      <div
        className="flex-1 flex flex-col items-center justify-center gap-2.5 py-20 text-sm"
        style={{ color: 'var(--text-muted)' }}
      >
        <Loader2 size={20} className="animate-spin" />
        <span>正在解析演示文稿…</span>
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

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <div
        className="flex flex-wrap items-center justify-between gap-2 px-3 sm:px-4 py-2 shrink-0"
        style={{
          background: 'var(--bg-sidebar)',
          borderBottom: '1px solid var(--border-subtle)',
        }}
      >
        <span className="inline-flex items-center gap-1.5 text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
          <Presentation size={13} />
          <span>共 {slides.length} 页幻灯片（逐页内容核对视图）</span>
        </span>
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
              placeholder="筛选幻灯片文字…"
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
          {needle && (
            <span className="text-[11px] tabular-nums shrink-0" style={{ color: 'var(--text-muted)' }}>
              命中 {visibleSlides.length} 页
            </span>
          )}
        </div>
      </div>

      <div className="flex-1 min-h-0 overflow-auto p-3 sm:p-5">
        {visibleSlides.length === 0 ? (
          <div className="py-16 text-center text-sm" style={{ color: 'var(--text-muted)' }}>
            {needle ? `未找到包含「${searchTerm}」的幻灯片` : '未在文件中检测到幻灯片内容'}
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-4 pb-6">
            {visibleSlides.map((slide) => (
              <article
                key={slide.index}
                className="rounded-2xl p-4 sm:p-5 space-y-3"
                style={{
                  background: 'var(--bg-surface)',
                  border: '1px solid var(--border-subtle)',
                  boxShadow: 'var(--shadow-sm)',
                }}
              >
                <div className="flex items-start gap-2.5">
                  <span
                    className="px-2 py-0.5 rounded-lg text-[11px] font-semibold tabular-nums shrink-0 mt-0.5"
                    style={{
                      background: 'var(--accent)',
                      color: 'var(--accent-contrast)',
                    }}
                  >
                    P{slide.index}
                  </span>
                  <h4
                    className="text-[15px] font-semibold leading-snug break-words"
                    style={{ color: 'var(--text-primary)' }}
                  >
                    {slide.title}
                  </h4>
                </div>

                {slide.paragraphs.length > 0 && (
                  <ul className="space-y-1.5 pl-4 list-disc text-[13.5px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                    {slide.paragraphs.map((line, i) => (
                      <li key={i} className="break-words">
                        {line}
                      </li>
                    ))}
                  </ul>
                )}

                {slide.tables.map((tbl, ti) => (
                  <div
                    key={ti}
                    className="overflow-x-auto rounded-xl"
                    style={{ border: '1px solid var(--border-subtle)' }}
                  >
                    <table className="w-full border-collapse text-xs">
                      <tbody>
                        {tbl.map((row, ri) => (
                          <tr
                            key={ri}
                            style={{
                              background: ri === 0 ? 'var(--bg-elevated)' : 'transparent',
                            }}
                          >
                            {row.map((cell, ci) => (
                              <td
                                key={ci}
                                className={`px-2.5 py-1.5 align-top whitespace-pre-wrap ${
                                  ri === 0 ? 'font-semibold' : ''
                                }`}
                                style={{
                                  borderBottom: '1px solid var(--border-subtle)',
                                  borderRight: '1px solid var(--border-subtle)',
                                  color: 'var(--text-primary)',
                                }}
                              >
                                {cell}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ))}

                {slide.imageUrls.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                    {slide.imageUrls.map((src, ii) => (
                      <img
                        key={ii}
                        src={src}
                        alt={`第 ${slide.index} 页配图 ${ii + 1}`}
                        className="rounded-xl max-h-60 w-auto object-contain mx-auto"
                        style={{ border: '1px solid var(--border-subtle)' }}
                      />
                    ))}
                  </div>
                )}

                {slide.notes.length > 0 && (
                  <div
                    className="rounded-xl px-3 py-2 text-xs space-y-1"
                    style={{
                      background: 'var(--bg-elevated)',
                      color: 'var(--text-muted)',
                    }}
                  >
                    <div className="inline-flex items-center gap-1 font-medium">
                      <StickyNote size={12} />
                      <span>演讲者备注</span>
                    </div>
                    {slide.notes.map((n, ni) => (
                      <p key={ni} className="leading-relaxed whitespace-pre-wrap">
                        {n}
                      </p>
                    ))}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
