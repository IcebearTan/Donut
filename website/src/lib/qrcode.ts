/**
 * Zero-dependency ISO/IEC 18004 QR Code matrix generator (Versions 1–5, ECC Level L, Byte mode).
 * Supports URLs up to 106 UTF-8 bytes with single-block GF(256) Reed-Solomon error correction.
 */

interface VersionSpec {
  size: number
  dataCw: number
  ecCw: number
  align: number[]
}

const VERSIONS: VersionSpec[] = [
  { size: 21, dataCw: 19, ecCw: 7, align: [] },
  { size: 25, dataCw: 34, ecCw: 10, align: [6, 18] },
  { size: 29, dataCw: 55, ecCw: 15, align: [6, 22] },
  { size: 33, dataCw: 80, ecCw: 20, align: [6, 26] },
  { size: 37, dataCw: 108, ecCw: 26, align: [6, 30] },
]

// ECC Level L (01) + Mask 0 (000) -> BCH(15,5) XOR 0x5412 = 0x77C4
const FORMAT_BITS_L_MASK0 = 0x77c4

function gfMul(a: number, b: number): number {
  let res = 0
  let x = a
  let y = b
  while (y > 0) {
    if (y & 1) res ^= x
    x <<= 1
    if (x & 0x100) x ^= 0x11d
    y >>= 1
  }
  return res
}

function rsGenerator(degree: number): number[] {
  let poly = [1]
  let root = 1
  for (let i = 0; i < degree; i++) {
    const next = new Array<number>(poly.length + 1).fill(0)
    for (let j = 0; j < poly.length; j++) {
      next[j] ^= poly[j]
      next[j + 1] ^= gfMul(poly[j], root)
    }
    poly = next
    root = gfMul(root, 2)
  }
  return poly
}

function rsRemainder(data: number[], ecLen: number): number[] {
  const gen = rsGenerator(ecLen)
  const rem = new Array<number>(ecLen).fill(0)
  for (const byte of data) {
    const factor = byte ^ rem[0]
    rem.shift()
    rem.push(0)
    for (let i = 0; i < ecLen; i++) {
      rem[i] ^= gfMul(gen[i + 1], factor)
    }
  }
  return rem
}

function encodeData(bytes: Uint8Array, dataCw: number): number[] {
  const bits: number[] = []
  const pushBits = (val: number, len: number) => {
    for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1)
  }
  // Byte mode indicator (0100) + 8-bit length
  pushBits(0b0100, 4)
  pushBits(bytes.length, 8)
  for (const b of bytes) pushBits(b, 8)

  const maxBits = dataCw * 8
  const term = Math.min(4, maxBits - bits.length)
  for (let i = 0; i < term; i++) bits.push(0)
  while (bits.length % 8 !== 0) bits.push(0)

  const cw: number[] = []
  for (let i = 0; i < bits.length; i += 8) {
    let v = 0
    for (let j = 0; j < 8; j++) v = (v << 1) | bits[i + j]
    cw.push(v)
  }
  let padIdx = 0
  while (cw.length < dataCw) {
    cw.push(padIdx % 2 === 0 ? 0xec : 0x11)
    padIdx++
  }
  return cw
}

export function generateQrMatrix(text: string): boolean[][] | null {
  const bytes = new TextEncoder().encode(text)
  const spec = VERSIONS.find((v) => bytes.length <= v.dataCw - 2)
  if (!spec) return null

  const n = spec.size
  const mat: boolean[][] = Array.from({ length: n }, () => new Array<boolean>(n).fill(false))
  const reserved: boolean[][] = Array.from({ length: n }, () => new Array<boolean>(n).fill(false))

  const setFunc = (r: number, c: number, dark: boolean) => {
    if (r < 0 || r >= n || c < 0 || c >= n) return
    mat[r][c] = dark
    reserved[r][c] = true
  }

  // Finder patterns + separators
  const drawFinder = (top: number, left: number) => {
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const r = top + dr
        const c = left + dc
        if (r < 0 || r >= n || c < 0 || c >= n) continue
        const inOuter = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6
        const border = dr === 0 || dr === 6 || dc === 0 || dc === 6
        const inner = dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4
        setFunc(r, c, inOuter && (border || inner))
      }
    }
  }
  drawFinder(0, 0)
  drawFinder(0, n - 7)
  drawFinder(n - 7, 0)

  // Timing patterns
  for (let i = 8; i < n - 8; i++) {
    setFunc(6, i, i % 2 === 0)
    setFunc(i, 6, i % 2 === 0)
  }

  // Alignment pattern (center of bottom-right for V2–V5)
  if (spec.align.length === 2) {
    const pos = spec.align[1]
    for (let dr = -2; dr <= 2; dr++) {
      for (let dc = -2; dc <= 2; dc++) {
        const dark = Math.max(Math.abs(dr), Math.abs(dc)) !== 1
        setFunc(pos + dr, pos + dc, dark)
      }
    }
  }

  // Dark module + format info areas
  setFunc(n - 8, 8, true)
  const formatBit = (i: number) => ((FORMAT_BITS_L_MASK0 >> i) & 1) === 1
  for (let i = 0; i <= 5; i++) setFunc(8, i, formatBit(14 - i))
  setFunc(8, 7, formatBit(8))
  setFunc(8, 8, formatBit(7))
  setFunc(7, 8, formatBit(6))
  for (let i = 9; i < 15; i++) setFunc(14 - i, 8, formatBit(14 - i))

  for (let i = 0; i < 8; i++) setFunc(8, n - 1 - i, formatBit(i))
  for (let i = 0; i < 7; i++) setFunc(n - 1 - i, 8, formatBit(14 - i))

  // Build full codeword bitstream
  const data = encodeData(bytes, spec.dataCw)
  const ec = rsRemainder(data, spec.ecCw)
  const allBytes = [...data, ...ec]
  const stream: boolean[] = []
  for (const b of allBytes) {
    for (let i = 7; i >= 0; i--) stream.push(((b >> i) & 1) === 1)
  }

  // Zigzag placement + Mask 0: (r + c) % 2 === 0
  let bitIdx = 0
  let upward = true
  for (let col = n - 1; col >= 1; col -= 2) {
    if (col === 6) col--
    for (let step = 0; step < n; step++) {
      const r = upward ? n - 1 - step : step
      for (let dx = 0; dx < 2; dx++) {
        const c = col - dx
        if (reserved[r][c]) continue
        const raw = bitIdx < stream.length ? stream[bitIdx++] : false
        mat[r][c] = (r + c) % 2 === 0 ? !raw : raw
      }
    }
    upward = !upward
  }

  return mat
}
