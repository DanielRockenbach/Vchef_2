import { useEffect, useRef, useState } from 'react'
import { Bookmark, Clock3, ShoppingBasket } from 'lucide-react'
import { consultarImagemReceita, gerarImagemReceita, mensagemErro, type Receita } from './api'
import { useColecaoReceitas } from './ColecaoReceitas'

const numero = new Intl.NumberFormat('pt-BR', { maximumSignificantDigits: 8 })

let filaImagens = Promise.resolve()

function gerarNaFila(versao: string, signal: AbortSignal) {
  const tarefa = filaImagens.then(() => {
    signal.throwIfAborted()
    return gerarImagemReceita(versao)
  })
  filaImagens = tarefa.then(() => {}, () => {})
  return tarefa
}

export function ReceitaCard({ receita, naColecao = false }: { receita: Receita; naColecao?: boolean }) {
  return <CardDaVersao key={receita.version_id} receita={receita} naColecao={naColecao} />
}

function CardDaVersao({ receita, naColecao }: { receita: Receita; naColecao: boolean }) {
  const estoque = receita.pantry
  const colecao = useColecaoReceitas()
  const [erro, setErro] = useState('')
  const elemento = useRef<HTMLElement>(null)
  const detalhes = useRef<HTMLDialogElement>(null)
  const [imagem, setImagem] = useState<string | null>(null)
  const [carregandoImagem, setCarregandoImagem] = useState(true)
  const versaoSalva = colecao.receitas?.[receita.recipe_id]
  const marcado = colecao.receitas === null ? !!receita.saved_version_id : !!versaoSalva
  const outraVersao = !!versaoSalva && versaoSalva.version_id !== receita.version_id
  const ocupado = colecao.pendentes.has(receita.recipe_id)
  const rotulo = marcado ? `Remover ${receita.title} das receitas salvas` : `Salvar ${receita.title}`

  useEffect(() => {
    const consulta = new AbortController()
    async function carregar() {
      try {
        const estado = await consultarImagemReceita(receita.version_id, consulta.signal)
        const resultado = estado.url || !estado.habilitada
          ? estado
          : await gerarNaFila(receita.version_id, consulta.signal)
        if (!consulta.signal.aborted) setImagem(resultado.url)
      } catch {
        // A receita permanece disponível com a imagem padrão.
      } finally {
        if (!consulta.signal.aborted) setCarregandoImagem(false)
      }
    }
    const observador = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return
      observador.disconnect()
      void carregar()
    }, { rootMargin: '120px' })
    if (elemento.current) observador.observe(elemento.current)
    return () => {
      observador.disconnect()
      consulta.abort()
    }
  }, [receita.version_id])

  async function acionar(acao: () => Promise<void>) {
    setErro('')
    try {
      await acao()
    } catch (falha) {
      setErro(mensagemErro(falha))
    }
  }

  return (
    <article className="card-receita" ref={elemento}>
      <button
        type="button" className="icone bandeirinha-receita" title={rotulo} aria-label={rotulo}
        aria-pressed={marcado} disabled={ocupado || colecao.receitas === null}
        onClick={() => void acionar(() => marcado ? colecao.remover(receita.recipe_id) : colecao.salvar(receita))}
      ><Bookmark size={20} fill={marcado ? 'currentColor' : 'none'} aria-hidden="true" /></button>
    <button type="button" className="painel receita-chat" aria-haspopup="dialog" onClick={() => detalhes.current?.showModal()}>
      <span className="resumo-receita">
        {carregandoImagem
          ? <span className="espaco-imagem-receita" aria-hidden="true" />
          : <img src={imagem ?? receita.image_ref} alt="" onError={() => { if (imagem) setImagem(null) }} />}
        <span className="receita-categoria">{receita.category}</span>
        <strong>{receita.title}</strong>
        {receita.prep_minutes !== null && <small><Clock3 size={14} /> {receita.prep_minutes} min</small>}
      </span>
    </button>
    <dialog className="painel modal-receita" ref={detalhes} aria-label={receita.title}
      onClick={evento => { if (evento.target === evento.currentTarget) detalhes.current?.close() }}>
      <div className="receita-detalhes">
        <div className="topo-modal-receita">
          <h2>{receita.title}</h2>
          <button type="button" className="secundario" onClick={() => detalhes.current?.close()}>Fechar</button>
        </div>
        {outraVersao && !naColecao && <div className="versao-receita">
          <p className="texto-suave">Outra versão está na sua coleção.</p>
          <button type="button" className="secundario" disabled={ocupado} onClick={() => void acionar(() => colecao.salvar(receita))}>Salvar esta versão</button>
        </div>}
        <p>{receita.description}</p>
        <p className="texto-suave">{receita.difficulty} · {receita.yield}</p>
        <h3>Ingredientes</h3>
        <ul>{receita.ingredients.map((item, index) => <li key={index}>{item.display}</li>)}</ul>
        <h3>Modo de preparo</h3>
        <ol>{receita.steps.map((passo, index) => <li key={index}>{passo}</li>)}</ol>
        {estoque && <section className="lista-compras">
          <h3><ShoppingBasket size={19} aria-hidden="true" /> Lista de compras</h3>
          <p className="texto-suave">Estoque no momento do pedido</p>
          <time dateTime={estoque.compared_at}>{new Date(estoque.compared_at).toLocaleString('pt-BR')}</time>
          {estoque.missing.length ? <ul>
            {estoque.missing.map((item, index) => <li key={index}>{numero.format(item.quantidade)} {item.unidade} de {item.nome}</li>)}
          </ul> : <p>Nenhum ingrediente faltante nas quantidades comparáveis.</p>}
          {!!estoque.needs_review.length && <>
            <h4>Conferir quantidade ou unidade</h4>
            <ul>{estoque.needs_review.map((item, index) => <li key={index}>{item.display ?? item.nome}</li>)}</ul>
          </>}
        </section>}
      </div>
    </dialog>
      {erro && <p className="erro retorno-card" role="alert">{erro}</p>}
      {colecao.erro && !naColecao && <button type="button" className="secundario retorno-card" onClick={colecao.recarregar}>Recarregar receitas salvas</button>}
    </article>
  )
}
