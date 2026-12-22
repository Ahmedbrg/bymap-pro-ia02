import { createRoot } from 'react-dom/client'
import '@fontsource-variable/manrope'
import '@fontsource-variable/noto-sans-arabic'
import './style.css'
import './responsive.css'
import App from './App'

createRoot(document.getElementById('root')!).render(<App />)
