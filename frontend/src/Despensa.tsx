import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { Minus, Plus, Search, X } from 'lucide-react'
import { adicionarIngrediente, consultarDespensa, editarIngrediente, mensagemErro, removerIngrediente, type Ingrediente } from './api'

const categorias = ['Vegetais', 'Frutas', 'Carnes', 'Temperos', 'Laticínios', 'Grãos', 'Outros']
const unidades = ['un', 'g', 'kg', 'ml', 'l']
const formatar = new Intl.NumberFormat('pt-BR', { maximumSignificantDigits: 12 })
const chave = (nome: string) => nome.normalize('NFD').replace(/\p{M}/gu, '').trim().toLocaleLowerCase('pt-BR')

type DialogoProps = {
  rapido?: boolean
  item?: Ingrediente
  fechar: () => void
  aoSalvar: (item: Ingrediente) => void
}

export function DialogoIngrediente({ rapido, item, fechar, aoSalvar }: DialogoProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const campoNome = useRef<HTMLInputElement>(null)
  const id = useId()
  const [nome, setNome] = useState(item?.nome ?? '')
  const [quantidade, setQuantidade] = useState(String(item?.quantidade ?? 1))
  const [unidade, setUnidade] = useState(item?.unidade ?? 'un')
  const [categoria, setCategoria] = useState(item?.categoria ?? 'Outros')
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState('')

  useEffect(() => {
    const dialogo = ref.current
    const anterior = document.activeElement
    dialogo?.showModal()
    campoNome.current?.focus()
    return () => {
      if (dialogo?.open) dialogo.close()
      if (anterior instanceof HTMLElement && anterior.isConnected) anterior.focus()
    }
  }, [])

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setOcupado(true)
    setErro('')
    try {
      const dados = { nome, quantidade: Number(quantidade), unidade }
      const salvo = item
        ? await editarIngrediente(item.id, { ...dados, categoria })
        : await adicionarIngrediente(rapido ? dados : { ...dados, categoria })
      aoSalvar(salvo)
      fechar()
    } catch (falha) {
      setErro(mensagemErro(falha))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <dialog
      ref={ref}
      className="dialogo-estoque"
      aria-labelledby={`${id}-titulo`}
      onCancel={(e) => { e.preventDefault(); if (!ocupado) fechar() }}
    >
      <div className="linha-titulo">
        <h2 id={`${id}-titulo`}>{item ? 'Editar ingrediente' : 'Adicionar ingrediente'}</h2>
        <button className="icone" type="button" aria-label="Fechar" disabled={ocupado} onClick={fechar}><X size={20} /></button>
      </div>
      <form className="form-estoque" onSubmit={enviar} aria-busy={ocupado}>
        <fieldset disabled={ocupado}>
          <label htmlFor={`${id}-nome`}>Ingrediente</label>
          <input ref={campoNome} id={`${id}-nome`} value={nome} onChange={(e) => setNome(e.target.value)} maxLength={100} required />
          <div className="duas-colunas">
            <div className="form-estoque">
              <label htmlFor={`${id}-qtd`}>Quantidade</label>
              <input id={`${id}-qtd`} type="number" step="any" required value={quantidade} onChange={(e) => setQuantidade(e.target.value)} />
            </div>
            <div className="form-estoque">
              <label htmlFor={`${id}-unidade`}>Unidade</label>
              <select id={`${id}-unidade`} value={unidade} onChange={(e) => setUnidade(e.target.value)}>
                {!unidades.includes(unidade) && <option value={unidade}>{unidade} (legado)</option>}
                {unidades.map((valor) => <option key={valor} value={valor}>{valor === 'un' ? 'Unidades' : valor}</option>)}
              </select>
            </div>
          </div>
          {!rapido && <>
            <label htmlFor={`${id}-categoria`}>Categoria</label>
            <select id={`${id}-categoria`} value={categoria} onChange={(e) => setCategoria(e.target.value)}>
              {[...new Set([...categorias, categoria])].map((valor) => <option key={valor}>{valor}</option>)}
            </select>
          </>}
        </fieldset>
        {erro && <p className="erro" role="alert">{erro}</p>}
        <button className="primario" disabled={ocupado} type="submit">{ocupado ? 'Salvando…' : 'Salvar ingrediente'}</button>
      </form>
    </dialog>
  )
}

export function Despensa() {
  const [itens, setItens] = useState<Ingrediente[] | null>(null)
  const [busca, setBusca] = useState('')
  const [filtro, setFiltro] = useState('')
  const [dialogo, setDialogo] = useState<Ingrediente | 'novo' | null>(null)
  const [remocao, setRemocao] = useState<Ingrediente | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState('')
  const [aviso, setAviso] = useState('')
  const [consulta, setConsulta] = useState(0)
  const refRemocao = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    let ativo = true
    consultarDespensa().then((dados) => {
      if (ativo) setItens(dados)
    }).catch((falha) => {
      if (ativo) setErro(mensagemErro(falha))
    })
    return () => { ativo = false }
  }, [consulta])

  useEffect(() => {
    if (!remocao) return
    const dialogo = refRemocao.current
    const anterior = document.activeElement
    dialogo?.showModal()
    return () => {
      if (dialogo?.open) dialogo.close()
      if (anterior instanceof HTMLElement && anterior.isConnected) anterior.focus()
    }
  }, [remocao])

  function atualizar(item: Ingrediente) {
    setItens((lista) => [...(lista ?? []).filter((anterior) => anterior.id !== item.id), item]
      .sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR')))
  }

  async function executar(acao: () => Promise<void>) {
    setOcupado(true)
    setErro('')
    setAviso('')
    try {
      await acao()
    } catch (falha) {
      setErro(mensagemErro(falha))
    } finally {
      setOcupado(false)
    }
  }

  const filtrados = itens?.filter((item) => (!filtro || filtro === item.categoria) && chave(item.nome).includes(chave(busca)))

  return (
    <section className="pagina">
      <h1>Despensa</h1>
      <div className="estoque-ferramentas">
        <div className="campo-busca"><Search size={18} aria-hidden="true" /><input aria-label="Buscar ingrediente" placeholder="Buscar ingrediente" value={busca} onChange={(e) => setBusca(e.target.value)} /></div>
        <button className="primario" type="button" disabled={itens === null || ocupado} onClick={() => { setAviso(''); setErro(''); setDialogo('novo') }}><Plus size={18} /> Adicionar ingrediente</button>
      </div>
      <div className="categorias-estoque" aria-label="Categorias">
        <button type="button" aria-pressed={!filtro} onClick={() => setFiltro('')}>Todas</button>
        {[...new Set([...categorias, ...(itens ?? []).map((item) => item.categoria)])].map((nome) =>
          <button type="button" key={nome} aria-pressed={filtro === nome} onClick={() => setFiltro(nome)}>{nome}</button>
        )}
      </div>
      {aviso && <p role="status">{aviso}</p>}
      {erro && <p className="erro" role="alert">{erro}</p>}
      {itens === null && (erro
        ? <button className="secundario" type="button" onClick={() => { setErro(''); setConsulta(consulta + 1) }}>Tentar novamente</button>
        : <p role="status">Carregando despensa…</p>)}
      {filtrados?.length === 0 && <div className="painel painel-vazio">
        {itens?.length ? <><p>Nenhum ingrediente encontrado.</p><button className="secundario" type="button" onClick={() => { setBusca(''); setFiltro('') }}>Limpar filtros</button></> : <p>Sua despensa está vazia.</p>}
      </div>}
      {!!filtrados?.length && <ul className="grade-estoque">
        {filtrados.map((item) => <li key={item.id} className="painel item-estoque">
          <h2>{item.nome}</h2>
          <p className="texto-suave">{item.categoria}</p>
          <div className="ajustes-estoque">
            <button className="icone" type="button" disabled={ocupado || item.quantidade <= 1} aria-label={`Diminuir quantidade de ${item.nome}`} onClick={() => void executar(async () => atualizar(await editarIngrediente(item.id, { ajuste: -1 })))}><Minus size={18} /></button>
            <span>{formatar.format(item.quantidade)} {item.unidade}</span>
            <button className="icone" type="button" disabled={ocupado} aria-label={`Aumentar quantidade de ${item.nome}`} onClick={() => void executar(async () => atualizar(await editarIngrediente(item.id, { ajuste: 1 })))}><Plus size={18} /></button>
          </div>
          <div className="acoes-linha">
            <button className="secundario" type="button" disabled={ocupado} onClick={() => { setAviso(''); setErro(''); setDialogo(item) }}>Editar</button>
            <button className="secundario" type="button" disabled={ocupado} onClick={() => { setAviso(''); setErro(''); setRemocao(item) }}>Remover</button>
          </div>
        </li>)}
      </ul>}
      {dialogo && <DialogoIngrediente item={dialogo === 'novo' ? undefined : dialogo} fechar={() => setDialogo(null)} aoSalvar={(item) => { atualizar(item); setAviso(`${item.nome} salvo na despensa.`) }} />}
      {remocao && <dialog className="dialogo-estoque" ref={refRemocao} aria-labelledby="titulo-remocao" onCancel={(e) => { e.preventDefault(); if (!ocupado) setRemocao(null) }}>
        <h2 id="titulo-remocao">Remover {remocao.nome}?</h2>
        {erro && <p className="erro" role="alert">{erro}</p>}
        <div className="acoes-linha">
          <button className="secundario" type="button" disabled={ocupado} onClick={() => { setRemocao(null); setErro('') }} autoFocus>Cancelar</button>
          <button className="primario" type="button" disabled={ocupado} onClick={() => void executar(async () => {
            await removerIngrediente(remocao.id)
            setItens((lista) => lista?.filter((item) => item.id !== remocao.id) ?? [])
            setAviso(`${remocao.nome} removido.`)
            setRemocao(null)
          })}>Remover ingrediente</button>
        </div>
      </dialog>}
    </section>
  )
}
