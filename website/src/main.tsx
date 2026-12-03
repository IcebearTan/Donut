import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './styles/will-site.css'
import { App } from './App'

document.documentElement.setAttribute('data-brand', 'will')

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
