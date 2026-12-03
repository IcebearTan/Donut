import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))
const mobileRoot = resolve(__dirname, '..')
const editions = JSON.parse(readFileSync(resolve(mobileRoot, 'editions.json'), 'utf8'))
const isProd = process.env.NODE_ENV === 'production'

for (const [key, ed] of Object.entries(editions)) {
  const config = {
    appId: ed.appId,
    appName: ed.appName,
    webDir: 'www',
    server: {
      url: ed.serverUrl,
      cleartext: ed.cleartext,
      allowNavigation: ed.allowNavigation,
      errorPath: 'offline.html',
    },
    android: {
      allowMixedContent: false,
      captureInput: false,
      webContentsDebuggingEnabled: !isProd,
    },
    plugins: {
      App: {
        disableBackButtonHandler: true,
      },
      SplashScreen: {
        launchAutoHide: true,
        launchShowDuration: 600,
        backgroundColor: ed.splashBg,
        showSpinner: false,
      },
      StatusBar: {
        overlaysWebView: false,
      },
    },
  }

  const outDir = resolve(mobileRoot, 'android', 'app', 'src', key, 'assets')
  mkdirSync(outDir, { recursive: true })
  const outPath = resolve(outDir, 'capacitor.config.json')
  writeFileSync(outPath, `${JSON.stringify(config, null, 2)}\n`, 'utf8')
  console.log(`[sync:flavors] wrote ${key} -> ${outPath}`)
}
