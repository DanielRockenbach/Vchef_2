import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { App } from './App'
import './styles.css'

const raiz = createRoot(document.getElementById('root')!)

if (import.meta.env.DEV && window.location.pathname === '/__dev/analise-nutricional') {
  void import('./analise/PreviaAnalise').then(({ PreviaAnalise }) => raiz.render(<PreviaAnalise />))
} else {
  raiz.render(
    <BrowserRouter>
      <App />
    </BrowserRouter>,
  )
}
