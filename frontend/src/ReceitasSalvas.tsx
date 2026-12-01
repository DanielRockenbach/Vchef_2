import { useState } from 'react'
import { Bookmark, Search } from 'lucide-react'
import { Link } from 'react-router'
import { useColecaoReceitas } from './ColecaoReceitas'
import { ReceitaCard } from './ReceitasChat'

const chave = (valor: string) => valor.normalize('NFD').replace(/\p{M}/gu, '').trim().toLocaleLowerCase('pt-BR')
type Ordem = 'recentes' | 'nome' | 'tempo'
const compararNome = new Intl.Collator('pt-BR', { sensitivity: 'base' }).compare

export function ReceitasSalvas() {
  const { receitas, erro, recarregar } = useColecaoReceitas()
  const [busca, setBusca] = useState('')
  const [categoria, setCategoria] = useState('')
  const [ordem, setOrdem] = useState<Ordem>('recentes')
  const lista = Object.values(receitas ?? {})
  const categorias = [...new Map(lista.map((item) => [chave(item.category), item.category])).entries()]
    .sort((a, b) => compararNome(a[1], b[1]))
  const categoriaAtiva = categorias.some(([valor]) => valor === categoria) ? categoria : ''
  const encontradas = lista.filter((item) => (
    chave(item.title).includes(chave(busca)) && (!categoriaAtiva || chave(item.category) === categoriaAtiva)
  )).sort((a, b) => {
    if (ordem === 'nome') return compararNome(a.title, b.title)
    if (ordem === 'tempo') {
      if (a.prep_minutes === null) return b.prep_minutes === null ? compararNome(a.title, b.title) : 1
      if (b.prep_minutes === null) return -1
      return a.prep_minutes - b.prep_minutes || compararNome(a.title, b.title)
    }
    return b.saved_at.localeCompare(a.saved_at) || compararNome(a.title, b.title)
  })

  return <section className="pagina">
    <h1>Receitas salvas</h1>
    {erro && <div className="painel painel-vazio">
      <p className="erro" role="alert">{erro}</p>
      <button type="button" className="secundario" onClick={recarregar}>Tentar novamente</button>
    </div>}
    {!receitas && !erro && <p role="status">Carregando receitas salvas…</p>}
    {receitas && !lista.length && <div className="painel painel-vazio">
      <Bookmark size={26} aria-hidden="true" />
      <p>Você ainda não tem receitas salvas.</p>
      <Link className="secundario" to="/chat">Encontrar receitas</Link>
    </div>}
    {!!lista.length && <>
      <div className="filtros-colecao">
        <div className="form-estoque">
          <label htmlFor="receita-busca">Buscar receita</label>
          <div className="campo-busca"><Search size={18} aria-hidden="true" />
            <input id="receita-busca" type="search" value={busca} onChange={(e) => setBusca(e.target.value)} />
          </div>
        </div>
        <div className="form-estoque">
          <label htmlFor="receita-categoria">Categoria</label>
          <select id="receita-categoria" value={categoriaAtiva} onChange={(e) => setCategoria(e.target.value)}>
            <option value="">Todas</option>
            {categorias.map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
          </select>
        </div>
        <div className="form-estoque">
          <label htmlFor="receita-ordem">Ordenar por</label>
          <select id="receita-ordem" value={ordem} onChange={(e) => setOrdem(e.target.value as Ordem)}>
            <option value="recentes">Mais recentes</option>
            <option value="nome">Nome</option>
            <option value="tempo">Tempo de preparo</option>
          </select>
        </div>
      </div>
      {encontradas.length ? <div className="grade-estoque chat-receitas">
        {encontradas.map((receita) => <ReceitaCard key={receita.version_id} receita={receita} naColecao />)}
      </div> : <div className="painel painel-vazio">
        <p>Nenhuma receita corresponde aos filtros.</p>
        <button type="button" className="secundario" onClick={() => { setBusca(''); setCategoria('') }}>Limpar filtros</button>
      </div>}
    </>}
  </section>
}
