import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import { consultarObservacoes, mensagemErro, salvarObservacoes, type Observacao } from './api'

const categorias = {
  restricao: 'Restrição alimentar',
  nao_gosta: 'Alimento que não gosto',
  preferencia: 'Preferência culinária',
}

type Rascunho = Observacao & { chave: number; revisar?: boolean }

export function Observacoes() {
  const [lista, setLista] = useState<Rascunho[] | null>(null)
  const [consulta, setConsulta] = useState(0)
  const [salvando, setSalvando] = useState(false)
  const [nova, setNova] = useState<Observacao>({ categoria: 'restricao', prioridade: 'flexivel', texto: '' })
  const [erro, setErro] = useState('')
  const [aviso, setAviso] = useState('')
  const proximo = useRef(0)
  const persistidas = useRef<Rascunho[]>([])
  const versao = useRef(0)
  const gravando = useRef(false)

  useEffect(() => {
    let ativo = true
    consultarObservacoes().then(({ observacoes, versao_obrigatorias }) => {
      if (ativo) {
        versao.current = versao_obrigatorias
        persistidas.current = observacoes.map(({ ingrediente_excluido, ...item }) => ({
          ...item, chave: proximo.current++, revisar: item.prioridade === 'obrigatoria' && !ingrediente_excluido,
        }))
        setLista(persistidas.current)
      }
    }).catch((falha) => {
      if (ativo) setErro(mensagemErro(falha))
    })
    return () => { ativo = false }
  }, [consulta])

  async function salvar(proposta: Rascunho[]) {
    if (gravando.current) return false
    gravando.current = true
    setSalvando(true)
    setErro('')
    setAviso('')
    try {
      const resposta = await salvarObservacoes(
        proposta.map(({ categoria, texto, prioridade }) => ({ categoria, texto, prioridade })), versao.current,
      )
      versao.current = resposta.versao_obrigatorias
      persistidas.current = resposta.observacoes.map(({ ingrediente_excluido, ...item }, indice) => ({
        ...item, chave: proposta[indice].chave, revisar: item.prioridade === 'obrigatoria' && !ingrediente_excluido,
      }))
      setLista(persistidas.current)
      setAviso('Observações salvas.')
      return true
    } catch (falha) {
      setLista(persistidas.current)
      setErro(mensagemErro(falha))
      return false
    } finally {
      gravando.current = false
      setSalvando(false)
    }
  }

  function editar(chave: number, campos: Partial<Observacao>) {
    void salvar(persistidas.current.map(item => item.chave === chave ? { ...item, ...campos } : item))
  }

  async function adicionar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!nova.texto.trim() || !lista || lista.length >= 100) return
    if (await salvar([...persistidas.current, { ...nova, chave: proximo.current++ }])) {
      setNova(anterior => ({ ...anterior, texto: '' }))
    }
  }

  return (
    <section className="pagina">
      <h1>Observações</h1>
      <p className="observacoes-intro">Use <strong>Obrigatória</strong> para exclusões como “sem glúten”, “sem lactose” e “sem frutos do mar”. Use <strong>Flexível</strong> para gostos e preferências.</p>
      {erro && <>
        <p className="erro" role="alert">{erro}</p>
        <button className="secundario" type="button" onClick={() => {
          setErro('')
          setLista(null)
          setConsulta(atual => atual + 1)
        }}>Recarregar observações</button>
      </>}
      {aviso && <p role="status">{aviso}</p>}
      {lista === null ? (!erro && <p role="status">Carregando observações…</p>) : (
        <div className="form-estoque lista-observacoes" aria-busy={salvando}>
          <form className="painel form-estoque" onSubmit={adicionar}>
            <fieldset className="form-estoque" disabled={salvando || lista.length >= 100}>
              <legend>Nova observação</legend>
              <label htmlFor="nova-categoria">Categoria</label>
              <select id="nova-categoria" value={nova.categoria} onChange={e => setNova({ ...nova, categoria: e.target.value as Observacao['categoria'] })}>
                {Object.entries(categorias).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
              </select>
              <label htmlFor="nova-prioridade">Prioridade</label>
              <select id="nova-prioridade" value={nova.prioridade} onChange={e => setNova({ ...nova, prioridade: e.target.value as Observacao['prioridade'] })}>
                <option value="flexivel">Flexível</option>
                <option value="obrigatoria">Obrigatória</option>
              </select>
              <label htmlFor="nova-observacao">Observação</label>
              <input id="nova-observacao" value={nova.texto} required maxLength={200} onChange={e => setNova({ ...nova, texto: e.target.value })} />
              <button className="primario" type="submit" disabled={!nova.texto.trim()}><Plus size={18} /> Adicionar observação</button>
            </fieldset>
          </form>
          {lista.length === 0 && <div className="painel painel-vazio">Você ainda não tem observações.</div>}
          {lista.map((item, indice) => <fieldset className="painel observacao-item" key={item.chave} disabled={salvando}>
            <legend className="visualmente-oculto">Observação {indice + 1}</legend>
            <div className="duas-colunas">
              <div className="form-estoque">
                <label htmlFor={`categoria-${item.chave}`}>Categoria</label>
                <select id={`categoria-${item.chave}`} value={item.categoria} onChange={(e) => editar(item.chave, { categoria: e.target.value as Observacao['categoria'] })}>
                  {Object.entries(categorias).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
                </select>
              </div>
              <div className="form-estoque">
                <label htmlFor={`prioridade-${item.chave}`}>Prioridade</label>
                <select id={`prioridade-${item.chave}`} value={item.prioridade} onChange={(e) => editar(item.chave, { prioridade: e.target.value as Observacao['prioridade'] })}>
                  <option value="flexivel">Flexível</option>
                  <option value="obrigatoria">Obrigatória</option>
                </select>
              </div>
            </div>
            <label htmlFor={`texto-${item.chave}`}>Observação</label>
            <input id={`texto-${item.chave}`} value={item.texto} maxLength={200} required
              onChange={e => setLista(lista.map(anterior => anterior.chave === item.chave ? { ...anterior, texto: e.target.value } : anterior))}
              onBlur={e => {
                const texto = e.target.value.trim()
                const anterior = persistidas.current.find(registro => registro.chave === item.chave)
                if (!texto) setLista(persistidas.current)
                else if (texto !== anterior?.texto) editar(item.chave, { texto })
              }} />
            {item.revisar && <p className="texto-suave">Esta regra foi importada. Confira a prioridade e reformule a exclusão se precisar editá-la.</p>}
            <button className="secundario" type="button" aria-label={`Remover observação ${indice + 1}`} onClick={() => {
              void salvar(persistidas.current.filter(anterior => anterior.chave !== item.chave))
            }}><Trash2 size={16} /> Remover</button>
          </fieldset>)}
        </div>
      )}
    </section>
  )
}
