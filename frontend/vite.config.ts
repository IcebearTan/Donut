import fs from 'node:fs'
import path from 'node:path'
import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

function pdfjsStaticAssetsPlugin(): Plugin {
  let rootDir = process.cwd()
  let outDir = 'dist'
  return {
    name: 'portal-pdfjs-static-assets',
    configResolved(cfg) {
      rootDir = cfg.root
      outDir = cfg.build.outDir
    },
    writeBundle() {
      const pdfRoot = path.resolve(rootDir, 'node_modules/pdfjs-dist')
      const destBase = path.resolve(rootDir, outDir, 'portal-assets/pdfjs')
      for (const sub of ['cmaps', 'standard_fonts']) {
        const src = path.join(pdfRoot, sub)
        if (!fs.existsSync(src)) continue
        fs.cpSync(src, path.join(destBase, sub), { recursive: true })
      }
    },
  }
}

function editionHtmlPlugin(): Plugin {
  const isWill = process.env.VITE_EDITION === 'will'
  return {
    name: 'portal-edition-html',
    transformIndexHtml(html) {
      if (!isWill) return html
      return html
        .replace('<html lang="zh-CN" data-theme="light">', '<html lang="zh-CN" data-theme="light" data-brand="will">')
        .replace('<meta name="theme-color" content="#ffffff" />', '<meta name="theme-color" content="#FBFCF9" />')
        .replace('<meta name="apple-mobile-web-app-title" content="Donut" />', '<meta name="apple-mobile-web-app-title" content="Will" />')
        .replace('<link rel="icon" type="image/png" href="/icons/favicon.png" />', '<link rel="icon" type="image/svg+xml" href="/brand/app-icon.svg" />')
        .replace('<link rel="apple-touch-icon" sizes="180x180" href="/icons/apple-touch-icon.png" />', '<link rel="apple-touch-icon" sizes="180x180" href="/brand/apple-touch-icon.png" />')
        .replace('<link rel="manifest" href="/manifest.webmanifest" />', '<link rel="manifest" href="/manifest-will.webmanifest" />')
        .replace('<title>Donut</title>', '<title>Will</title>')
        .replace("'#212121'", "'#141A16'")
        .replace('background: #ffffff;', 'background: #FBFCF9;')
        .replace('background: #212121;', 'background: #141A16;')
        .replace(/<div class="boot-icon">[\s\S]*?<\/div>/, '<div class="boot-icon" style="border:none;box-shadow:none;background:transparent;"><img src="/brand/symbol.svg" alt="Will" style="display:block;width:100%;height:100%;object-fit:contain;" /></div>')
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), editionHtmlPlugin(), pdfjsStaticAssetsPlugin()],
  build: {
    assetsDir: 'portal-assets',
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return
          if (id.includes('react-markdown') || id.includes('remark') || id.includes('rehype') || id.includes('micromark') || id.includes('mdast') || id.includes('hast') || id.includes('unist')) {
            return 'vendor-markdown'
          }
          if (id.includes('lucide-react')) {
            return 'vendor-icons'
          }
          if (id.includes('/react/') || id.includes('/react-dom/') || id.includes('scheduler')) {
            return 'vendor-react'
          }
        },
      },
    },
  },
  server: {
    port: 5175,
    proxy: {
      '/portal-api': {
        target: 'http://127.0.0.1:8080',
        changeOrigin: true,
      },
    },
  },
})
