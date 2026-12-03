export type PreviewFileKind =
  | 'image'
  | 'pdf'
  | 'docx'
  | 'sheet'
  | 'pptx'
  | 'markdown'
  | 'text'
  | 'audio'
  | 'video'
  | 'unsupported'

export interface PreviewFileTarget {
  url: string
  name: string
  ext?: string
  size?: number
}

export interface FilePreviewOpenPayload {
  file: PreviewFileTarget
  siblings?: PreviewFileTarget[]
}

const IMAGE_EXTS = new Set(['.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg', '.bmp', '.ico', '.avif'])
const SHEET_EXTS = new Set(['.xlsx', '.xls', '.csv', '.tsv', '.ods', '.xlsb'])
const AUDIO_EXTS = new Set(['.mp3', '.wav', '.m4a', '.ogg', '.aac', '.flac'])
const VIDEO_EXTS = new Set(['.mp4', '.webm', '.mov', '.m4v'])
const MARKDOWN_EXTS = new Set(['.md', '.markdown', '.mdx'])
const TEXT_EXTS = new Set([
  '.txt',
  '.json',
  '.jsonl',
  '.log',
  '.xml',
  '.html',
  '.htm',
  '.css',
  '.scss',
  '.js',
  '.mjs',
  '.cjs',
  '.jsx',
  '.ts',
  '.tsx',
  '.py',
  '.sh',
  '.bash',
  '.ps1',
  '.yaml',
  '.yml',
  '.toml',
  '.ini',
  '.cfg',
  '.conf',
  '.sql',
  '.env',
  '.tex',
  '.r',
  '.java',
  '.c',
  '.cpp',
  '.h',
  '.go',
  '.rs',
  '.vue',
  '.svelte',
])

export const MAX_INLINE_PREVIEW_BYTES = 30 * 1024 * 1024

export function normalizeExt(name: string, ext?: string): string {
  const raw = (ext || '').trim().toLowerCase()
  if (raw) return raw.startsWith('.') ? raw : `.${raw}`
  const clean = name.split('?')[0].split('#')[0]
  const dot = clean.lastIndexOf('.')
  if (dot <= 0 || dot === clean.length - 1) return ''
  return clean.slice(dot).toLowerCase()
}

export function extractFilenameFromUrl(url: string, fallback = '未命名文件'): string {
  try {
    const clean = url.split('?')[0].split('#')[0]
    const seg = clean.split('/').filter(Boolean).pop()
    if (seg) return decodeURIComponent(seg)
  } catch {
    // ignore malformed URI encoding
  }
  return fallback
}

export function detectPreviewKind(name: string, ext?: string): PreviewFileKind {
  const e = normalizeExt(name, ext)
  if (!e) return 'unsupported'
  if (IMAGE_EXTS.has(e)) return 'image'
  if (e === '.pdf') return 'pdf'
  if (e === '.docx') return 'docx'
  if (SHEET_EXTS.has(e)) return 'sheet'
  if (e === '.pptx') return 'pptx'
  if (MARKDOWN_EXTS.has(e)) return 'markdown'
  if (TEXT_EXTS.has(e)) return 'text'
  if (AUDIO_EXTS.has(e)) return 'audio'
  if (VIDEO_EXTS.has(e)) return 'video'
  return 'unsupported'
}

export function previewKindLabel(kind: PreviewFileKind): string {
  switch (kind) {
    case 'image':
      return '图片预览'
    case 'pdf':
      return 'PDF 文档'
    case 'docx':
      return 'Word 文档'
    case 'sheet':
      return '电子表格'
    case 'pptx':
      return '演示文稿'
    case 'markdown':
      return 'Markdown'
    case 'text':
      return '文本内容'
    case 'audio':
      return '音频播放'
    case 'video':
      return '视频播放'
    default:
      return '暂不支持在线预览'
  }
}

export function decodeTextSmart(buffer: ArrayBuffer): { text: string; encoding: string } {
  const bytes = new Uint8Array(buffer)
  // UTF-8 BOM
  if (bytes.length >= 3 && bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf) {
    return { text: new TextDecoder('utf-8').decode(bytes.subarray(3)), encoding: 'UTF-8' }
  }
  // UTF-16 LE / BE BOM
  if (bytes.length >= 2 && bytes[0] === 0xff && bytes[1] === 0xfe) {
    return { text: new TextDecoder('utf-16le').decode(bytes.subarray(2)), encoding: 'UTF-16LE' }
  }
  if (bytes.length >= 2 && bytes[0] === 0xfe && bytes[1] === 0xff) {
    return { text: new TextDecoder('utf-16be').decode(bytes.subarray(2)), encoding: 'UTF-16BE' }
  }
  try {
    const utf8 = new TextDecoder('utf-8', { fatal: true }).decode(bytes)
    return { text: utf8, encoding: 'UTF-8' }
  } catch {
    try {
      const gbk = new TextDecoder('gb18030').decode(bytes)
      return { text: gbk, encoding: 'GB18030' }
    } catch {
      return { text: new TextDecoder('utf-8').decode(bytes), encoding: 'UTF-8' }
    }
  }
}

type Listener = (payload: FilePreviewOpenPayload) => void
const listeners = new Set<Listener>()

export function openFilePreview(file: PreviewFileTarget, siblings?: PreviewFileTarget[]): void {
  const payload: FilePreviewOpenPayload = { file, siblings }
  for (const fn of listeners) {
    try {
      fn(payload)
    } catch {
      // isolate subscriber errors
    }
  }
}

export function subscribeFilePreview(fn: Listener): () => void {
  listeners.add(fn)
  return () => {
    listeners.delete(fn)
  }
}
