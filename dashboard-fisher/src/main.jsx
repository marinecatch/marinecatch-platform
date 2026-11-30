import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@marinecatch/design-system/src/fonts.css'
import '@marinecatch/design-system/src/shell.css'
import './index.css'
import App from './App.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
