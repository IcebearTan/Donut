import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles/themes.css'
import { EDITION_CONFIG, IS_WILL } from './edition'
import { App } from './App'

if (IS_WILL) {
  document.documentElement.setAttribute('data-brand', 'will')
  document.title = EDITION_CONFIG.brandName
  void import('./edition/will/will-brand.css')
}

if ('serviceWorker' in navigator && (window.isSecureContext || location.hostname === 'localhost')) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {
      // Ignore registration failure on non-HTTPS transition hosts
    })
  })
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
