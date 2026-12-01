import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowUp, Camera, PackageOpen, Plus, Square } from 'lucide-react'
import { Link } from 'react-router'
import {
  alterarConversa, cancelarGeracao, consultarConversa, consultarSugestoes,
  mensagemErro, transmitirChat, type Conversa, type Mensagem, type PedidoChat, type Resultado, type ResultadoReceitas,
} from './api'
import { DialogoIngrediente } from './Despensa'
import { ReceitaCard } from './ReceitasChat'

type Props = {
  id?: string
  tituloHistorico?: string
  visivel: boolean
  aoIniciar: (id: string) => void
  aoAlterarHistorico: () => void
}

type Fluxo = { id: string; conversa: string; texto: string; parcial: string; resultado?: Resultado }

export function emAndamento(mensagem: Mensagem) {
  return mensagem.status === 'pending' || mensagem.status === 'streaming'
}

function Resposta({ resultado }: { resultado: Resultado }) {
  if (resultado.type === 'text') return <p className="chat-texto">{resultado.text}</p>
  return <>
    {resultado.aviso && <p className="texto-suave">{resultado.aviso}</p>}
    <div className="grade-estoque chat-receitas">
      {resultado.receitas.map((receita) => <ReceitaCard key={receita.version_id} receita={receita} />)}
    </div>
    {resultado.convite && <p className="chat-texto">
      {resultado.convite === 'Quer que eu crie outra receita sobre esse assunto?'
        ? 'O que você achou dessas opções?'
        : resultado.convite}
    </p>}
  </>
}

function Sugestoes() {
  const [resultado, setResultado] = useState<ResultadoReceitas | null>(null)
  const [erro, setErro] = useState('')
  const [consulta, setConsulta] = useState(0)
  useEffect(() => {
    const abortar = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    const consultar = async () => {
      try {
        const dados = await consultarSugestoes(abortar.signal)
        if (abortar.signal.aborted) return
        if ('status' in dados) timer = setTimeout(consultar, 1500)
        else setResultado(dados)
      } catch (falha) {
        if (!abortar.signal.aborted) setErro(mensagemErro(falha))
      }
    }
    void consultar()
    return () => { abortar.abort(); clearTimeout(timer) }
  }, [consulta])

  return <section className="sugestoes-chat" aria-label="Sugestões do dia">
    <h2>Sugestões do dia</h2>
    {resultado ? <Resposta resultado={resultado} /> : erro ? <>
      <p role="status" className="texto-suave">{erro}</p>
      <button type="button" className="secundario" onClick={() => { setErro(''); setConsulta(consulta + 1) }}>Tentar sugestões novamente</button>
    </> : <p role="status" className="texto-suave">Carregando sugestões…</p>}
  </section>
}

export function ChatAtual({ id, tituloHistorico, visivel, aoIniciar, aoAlterarHistorico }: Props) {
  const [mensagem, setMensagem] = useState('')
  const [usarDespensa, setUsarDespensa] = useState(false)
  const [panel, setPanel] = useState(false)
  const [aviso, setAviso] = useState('')
  const [erro, setErro] = useState('')
  const [carregamento, setCarregamento] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [cancelando, setCancelando] = useState(false)
  const [atualizando, setAtualizando] = useState(false)
  const [dados, setDados] = useState<Conversa | null>(null)
  const [anteriores, setAnteriores] = useState<{ id: string; mensagens: Mensagem[]; mais: boolean } | null>(null)
  const [carregandoAnteriores, setCarregandoAnteriores] = useState(false)
  const [fluxo, setFluxo] = useState<Fluxo | null>(null)
  const [recuperar, setRecuperar] = useState<PedidoChat | null>(null)
  const [recarregar, setRecarregar] = useState(0)
  const idRef = useRef(id)
  const operacao = useRef<AbortController | null>(null)
  idRef.current = id
  const conversa = dados?.id === id ? dados : null
  const paginasAnteriores = anteriores?.id === id ? anteriores : null
  const fluxoVisivel = fluxo && fluxo.conversa === id ? fluxo : null
  const emProcessamento = conversa?.mensagens.find(emAndamento)
  const idGeracao = fluxoVisivel && !fluxoVisivel.resultado ? fluxoVisivel.id : emProcessamento?.generation_id
  const despensaAtiva = conversa?.use_pantry ?? usarDespensa

  useEffect(() => () => operacao.current?.abort(), [])

  useEffect(() => {
    setMensagem('')
    setErro('')
    setAviso('')
    setRecuperar(null)
    setPanel(false)
    setAnteriores(null)
    if (!id) setUsarDespensa(false)
  }, [id])

  useEffect(() => {
    if (!visivel) { setMensagem(''); setPanel(false) }
  }, [visivel])

  useEffect(() => {
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    setCarregamento('')
    if (!id) return
    const consultar = async () => {
      try {
        const resposta = await consultarConversa(id)
        if (!ativo) return
        setDados(resposta)
        setCarregamento('')
        if (resposta.mensagens.some(emAndamento)) timer = setTimeout(consultar, 1100)
      } catch (falha) {
        if (ativo) setCarregamento(mensagemErro(falha))
      }
    }
    void consultar()
    return () => { ativo = false; clearTimeout(timer) }
  }, [id, recarregar])

  async function carregarMensagensAnteriores() {
    if (!id || !conversa || carregandoAnteriores) return
    const maisAntiga = (paginasAnteriores?.mensagens ?? conversa.mensagens)[0]
    if (!maisAntiga) return
    setCarregandoAnteriores(true)
    setErro('')
    try {
      const pagina = await consultarConversa(id, maisAntiga.id)
      if (idRef.current === id) setAnteriores({
        id,
        mensagens: [...pagina.mensagens, ...(paginasAnteriores?.mensagens ?? conversa.mensagens)],
        mais: pagina.mais_antigas,
      })
    } catch (falha) {
      if (idRef.current === id) setErro(mensagemErro(falha))
    } finally {
      setCarregandoAnteriores(false)
    }
  }

  async function executar(pedido: PedidoChat, texto: string) {
    if (operacao.current) return
    const conexao = new AbortController()
    operacao.current = conexao
    setOcupado(true)
    setErro('')
    setRecuperar(null)
    let iniciada: string | undefined
    let geracao: string | undefined
    try {
      const repetida = await transmitirChat(pedido, conexao.signal, (evento) => {
        if (evento.type === 'started') {
          iniciada = evento.conversation_id
          geracao = evento.generation_id
          setFluxo({ id: geracao, conversa: iniciada, texto, parcial: '' })
          setMensagem('')
          aoIniciar(iniciada)
          aoAlterarHistorico()
        } else if (evento.type === 'text_delta') {
          setFluxo((atual) => atual?.id === evento.generation_id ? { ...atual, parcial: atual.parcial + evento.text } : atual)
        } else if (evento.type === 'completed') {
          setFluxo((atual) => atual?.id === evento.generation_id ? { ...atual, resultado: evento.result } : atual)
        }
      })
      if (repetida) {
        iniciada = repetida.conversation_id
        setMensagem('')
        aoIniciar(iniciada)
      }
    } catch (falha) {
      if (conexao.signal.aborted) {
        setErro('')
      } else if (!iniciada) {
        setErro(mensagemErro(falha))
        if (!(falha instanceof Error && 'status' in falha)) setRecuperar(pedido)
      } else if (iniciada === idRef.current) {
        setErro('A conexão foi interrompida. Recuperando o estado da conversa.')
      }
    } finally {
      if (iniciada) {
        const alvo = iniciada
        try {
          const resposta = await consultarConversa(alvo)
          if (idRef.current === alvo) setDados(resposta)
        } catch { /* a consulta periódica da conversa tenta recuperar o resultado */ }
        setRecarregar((valor) => valor + 1)
        aoAlterarHistorico()
      }
      setFluxo(null)
      setOcupado(false)
      operacao.current = null
    }
  }

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!mensagem.trim() || ocupado || emProcessamento || (id && !conversa)) return
    void executar({
      client_request_id: crypto.randomUUID(), conversation_id: id, text: mensagem.trim(),
      use_pantry: despensaAtiva,
    }, mensagem.trim())
  }

  async function cancelar() {
    if (!idGeracao) return
    setCancelando(true)
    setErro('')
    try {
      const resposta = await cancelarGeracao(idGeracao)
      if (resposta.status === 'cancelled' && fluxoVisivel?.id === idGeracao) operacao.current?.abort()
      setFluxo((atual) => atual?.id === idGeracao ? null : atual)
      setRecarregar((valor) => valor + 1)
    } catch (falha) {
      setErro(mensagemErro(falha))
    } finally {
      setCancelando(false)
    }
  }

  async function alterarDespensa(use_pantry: boolean) {
    if (!id || atualizando) return
    setErro('')
    setAtualizando(true)
    try {
      const resultado = await alterarConversa(id, { use_pantry })
      setDados((atual) => atual?.id === id ? { ...atual, ...resultado } : atual)
    } catch (falha) {
      setErro(mensagemErro(falha))
    } finally {
      setAtualizando(false)
    }
  }

  const semEnvio = ocupado || !!emProcessamento || (!!id && !conversa)
  const tituloConversa = tituloHistorico ?? conversa?.titulo ?? 'Conversa'
  const mensagens = [...new Map([
    ...(paginasAnteriores?.mensagens ?? []), ...(conversa?.mensagens ?? []),
  ].map(item => [item.id, item])).values()]
  return (
    <section className={id ? 'pagina chat-historico' : 'pagina chat-atual'}>
      <h1 className={id ? 'titulo-conversa' : undefined}>{id ? tituloConversa : 'O que vamos cozinhar hoje?'}</h1>
      {!id && visivel && <Sugestoes />}
      {id && !conversa && !carregamento && <p role="status">Carregando conversa…</p>}
      {carregamento && <p role="alert" className="erro">{carregamento}</p>}
      {(paginasAnteriores?.mais ?? conversa?.mais_antigas) && <button className="secundario" type="button"
        disabled={carregandoAnteriores} onClick={() => void carregarMensagensAnteriores()}>Carregar mensagens anteriores</button>}
      <ol className="mensagens-chat">
        {mensagens.filter((item) => item.generation_id !== fluxoVisivel?.id).map((item) =>
          <li key={item.id}>
            <p className="mensagem-usuario">{item.texto}</p>
            {item.resultado ? <Resposta resultado={item.resultado} /> : emAndamento(item) ? (
              <p role="status">Preparando sua resposta…</p>
            ) : (
              <div className="falha-chat">
                <p>{item.erro || (item.status === 'cancelled' ? 'Resposta cancelada.' : 'Geração interrompida.')}</p>
                {item.id === conversa?.mensagens.at(-1)?.id && <button className="secundario" disabled={semEnvio} type="button" onClick={() => void executar({
                  client_request_id: crypto.randomUUID(), conversation_id: id, retry_message_id: item.id,
                }, item.texto)}>Tentar novamente</button>}
              </div>
            )}
          </li>
        )}
        {fluxoVisivel && <li>
          <p className="mensagem-usuario">{fluxoVisivel.texto}</p>
          {fluxoVisivel.resultado ? <Resposta resultado={fluxoVisivel.resultado} /> :
            fluxoVisivel.parcial ? <p className="chat-texto" aria-live="polite">{fluxoVisivel.parcial}</p> :
              <p role="status">Preparando sua resposta…</p>}
        </li>}
      </ol>
      <form className="compositor-chat" onSubmit={enviar} aria-busy={semEnvio}>
        <textarea aria-label="Mensagem" placeholder="Pergunte ao V.Chef" value={mensagem} rows={2} maxLength={4000}
          onChange={(e) => { setMensagem(e.target.value); setRecuperar(null) }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              e.currentTarget.form?.requestSubmit()
            }
          }} />
        <button className="primario" type="submit" aria-label="Enviar" disabled={semEnvio || !mensagem.trim()}><ArrowUp size={20} /></button>
        {idGeracao && <button className="secundario" type="button" disabled={cancelando} onClick={() => void cancelar()}><Square size={16} /> Cancelar</button>}
      </form>
      <div className="acoes-chat">
        <button type="button" className="secundario" disabled={atualizando || (!!id && !conversa)} aria-pressed={despensaAtiva} onClick={() => {
          if (id) void alterarDespensa(!despensaAtiva)
          else setUsarDespensa(!usarDespensa)
        }}><PackageOpen size={17} /> Usar minha despensa</button>
        <button type="button" className="secundario" onClick={() => { setAviso(''); setPanel(true) }}><Plus size={17} /> Adicionar ingrediente</button>
        <Link className="secundario" to="/analise-nutricional" state={{ voltarPara: id ? `/conversas/${id}` : '/chat' }}>
          <Camera size={17} aria-hidden="true" /> Análise nutricional
        </Link>
      </div>
      {ocupado && !idGeracao && !fluxoVisivel?.resultado && <p role="status">Enviando…</p>}
      {aviso && <p role="status">{aviso}</p>}
      {erro && <p className="erro" role="alert">{erro}</p>}
      {recuperar && <button className="secundario" type="button" disabled={semEnvio} onClick={() => void executar(recuperar, recuperar.text ?? '')}>Recuperar envio</button>}
      {panel && visivel && <DialogoIngrediente rapido fechar={() => setPanel(false)} aoSalvar={(item) => setAviso(`${item.nome} salvo na despensa.`)} />}
    </section>
  )
}
