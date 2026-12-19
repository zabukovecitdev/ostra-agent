import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { locale, t } from './i18n'

document.documentElement.lang = locale
document.title = t.pageTitle
document.querySelector('meta[name="description"]')?.setAttribute('content', t.pageDescription)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
