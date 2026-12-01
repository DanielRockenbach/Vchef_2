import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  ArrowRight, Bookmark, ChefHat, LogOut, MessageSquarePlus, Moon, NotebookPen,
  PackageOpen, PanelLeft, Pencil, Pin, Settings, Sun, Trash2, UserRound,
} from 'lucide-react'
import { Link, Navigate, NavLink, Route, Routes, useLocation, useMatch, useNavigate } from 'react-router'
import { alterarConversa, consultarDemonstracao, consultarPerfil, entrar, excluirConversa, listarConversas, mensagemErro, sair, salvarPerfil, type Perfil, type ResumoConversa } from './api'
import { ChatAtual } from './ChatAtual'
import { Despensa } from './Despensa'
import { Observacoes } from './Observacoes'
import { ProvedorColecao } from './ColecaoReceitas'
import { ReceitasSalvas } from './ReceitasSalvas'
import { AnaliseNutricional } from './analise/AnaliseNutricional'

function Marca() {
  return <span className="marca"><ChefHat size={25} aria-hidden="true" /> V.Chef</span>
}

function Login({ aoEntrar }: { aoEntrar: (perfil: Perfil) => void }) {
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')
  const [carregando, setCarregando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState('')

  useEffect(() => {
    let ativo = true
    consultarDemonstracao().then((dados) => {
      if (ativo && dados) {
        setEmail(dados.email)
        setSenha(dados.senha)
      }
    }).catch((falha) => {
      if (ativo) setErro(mensagemErro(falha))
    }).finally(() => {
      if (ativo) setCarregando(false)
    })
    return () => { ativo = false }
  }, [])

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setErro('')
    setOcupado(true)
    try {
      aoEntrar(await entrar({ email, senha }))
    } catch (falha) {
      setErro(mensagemErro(falha))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <main className="login">
      <div className="login-marca"><Marca /></div>
      <section className="login-formulario" aria-labelledby="login-titulo">
        <h1 id="login-titulo">Entre no V.Chef</h1>
        <form onSubmit={enviar} aria-busy={carregando || ocupado}>
          <label htmlFor="login-email">E-mail</label>
          <input id="login-email" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required disabled={carregando || ocupado} />
          <label htmlFor="login-senha">Senha</label>
          <input id="login-senha" type="password" autoComplete="current-password" value={senha} onChange={(e) => setSenha(e.target.value)} required disabled={carregando || ocupado} />
          {erro && <p role="alert" className="erro">{erro}</p>}
          <button className="primario" type="submit" disabled={carregando || ocupado}>
            {ocupado ? 'Entrando…' : 'Entrar'} <ArrowRight size={18} aria-hidden="true" />
          </button>
        </form>
      </section>
    </main>
  )
}

type Salvar = (campos: Partial<Pick<Perfil, 'nome' | 'email' | 'tema'>>) => Promise<void>

function Configuracoes({ perfil, salvar }: { perfil: Perfil; salvar: Salvar }) {
  const [nome, setNome] = useState(perfil.nome)
  const [email, setEmail] = useState(perfil.email)
  const [tema, setTema] = useState(perfil.tema)
  const [estado, setEstado] = useState('')
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)

  useEffect(() => { setTema(perfil.tema) }, [perfil.tema])

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setOcupado(true)
    setErro('')
    setEstado('')
    try {
      await salvar({ nome, email, tema })
      setEstado('Configurações salvas.')
    } catch (falha) {
      setErro(mensagemErro(falha))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section className="pagina">
      <h1>Configurações</h1>
      <form className="painel formulario-perfil" onSubmit={enviar} aria-busy={ocupado}>
        <fieldset disabled={ocupado}>
          <legend>Conta</legend>
          <label htmlFor="perfil-nome">Nome</label>
          <input id="perfil-nome" value={nome} onChange={(e) => setNome(e.target.value)} maxLength={100} required />
          <label htmlFor="perfil-email">E-mail</label>
          <input id="perfil-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} maxLength={254} required />
        </fieldset>
        <fieldset disabled={ocupado}>
          <legend>Aparência</legend>
          <label htmlFor="perfil-tema">Modo visual</label>
          <select id="perfil-tema" value={tema} onChange={(e) => setTema(e.target.value === 'escuro' ? 'escuro' : 'claro')}>
            <option value="claro">Claro</option>
            <option value="escuro">Escuro</option>
          </select>
        </fieldset>
        {erro && <p role="alert" className="erro">{erro}</p>}
        {estado && <p role="status">{estado}</p>}
        <button type="submit" className="primario" disabled={ocupado}>{ocupado ? 'Salvando…' : 'Salvar alterações'}</button>
      </form>
    </section>
  )
}

function Layout({ perfil, salvar, aoSair }: { perfil: Perfil; salvar: Salvar; aoSair: () => void }) {
  const local = useLocation()
  const navegar = useNavigate()
  const localRef = useRef(local.pathname)
  localRef.current = local.pathname
  const idRota = useMatch('/conversas/:id')?.params.id
  const emChat = local.pathname === '/chat' || !!idRota
  const [ultimaConversa, setUltimaConversa] = useState<string | undefined>(idRota)
  const [historico, setHistorico] = useState<ResumoConversa[]>([])
  const [falhaHistorico, setFalhaHistorico] = useState('')
  const [versaoHistorico, setVersaoHistorico] = useState(0)
  const [proximaPagina, setProximaPagina] = useState<number | null>(null)
  const [carregandoHistorico, setCarregandoHistorico] = useState(false)
  const revisaoHistorico = useRef(0)
  const [acaoHistorico, setAcaoHistorico] = useState<{ tipo: 'editar' | 'excluir'; conversa: ResumoConversa } | null>(null)
  const [tituloHistorico, setTituloHistorico] = useState('')
  const [salvandoHistorico, setSalvandoHistorico] = useState(false)
  const [erroAcaoHistorico, setErroAcaoHistorico] = useState('')
  const dialogoHistorico = useRef<HTMLDialogElement>(null)
  const [passando, setPassando] = useState(false)
  const [foco, setFoco] = useState(false)
  const [aberta, setAberta] = useState(false)
  const [fixada, setFixada] = useState(false)
  const [menu, setMenu] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState('')
  const expandida = fixada || aberta || passando || foco
  const escuro = perfil.tema === 'escuro'

  useEffect(() => {
    if (emChat) setUltimaConversa(idRota)
  }, [idRota, emChat])

  useEffect(() => {
    let ativo = true
    const revisao = ++revisaoHistorico.current
    setCarregandoHistorico(true)
    listarConversas().then((itens) => {
      if (ativo && revisao === revisaoHistorico.current) {
        setHistorico(itens)
        setProximaPagina(itens.length === 50 ? 50 : null)
        setFalhaHistorico('')
      }
    }).catch((falha) => {
      if (ativo) setFalhaHistorico(mensagemErro(falha))
    }).finally(() => {
      if (ativo) setCarregandoHistorico(false)
    })
    return () => { ativo = false }
  }, [versaoHistorico])

  async function carregarMaisConversas() {
    if (proximaPagina === null || carregandoHistorico) return
    const revisao = revisaoHistorico.current
    setCarregandoHistorico(true)
    try {
      const itens = await listarConversas(proximaPagina)
      if (revisao !== revisaoHistorico.current) return
      setHistorico(atuais => [...new Map([...atuais, ...itens].map(item => [item.id, item])).values()])
      setProximaPagina(itens.length === 50 ? proximaPagina + 50 : null)
      setFalhaHistorico('')
    } catch (falha) {
      if (revisao === revisaoHistorico.current) setFalhaHistorico(mensagemErro(falha))
    } finally {
      if (revisao === revisaoHistorico.current) setCarregandoHistorico(false)
    }
  }

  useEffect(() => {
    if (acaoHistorico && !dialogoHistorico.current?.open) dialogoHistorico.current?.showModal()
  }, [acaoHistorico])

  function atualizarHistorico(conversa?: ResumoConversa) {
    if (conversa) setHistorico(itens => itens.map(item => item.id === conversa.id ? conversa : item))
    setVersaoHistorico((atual) => atual + 1)
  }

  function abrirAcaoHistorico(tipo: 'editar' | 'excluir', conversa: ResumoConversa) {
    setErroAcaoHistorico('')
    setTituloHistorico(conversa.titulo)
    setAcaoHistorico({ tipo, conversa })
  }

  async function confirmarAcaoHistorico(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!acaoHistorico || salvandoHistorico) return
    const { tipo, conversa } = acaoHistorico
    const titulo = tituloHistorico.trim()
    if (tipo === 'editar' && !titulo) return
    setSalvandoHistorico(true)
    setErroAcaoHistorico('')
    try {
      if (tipo === 'editar') {
        const resultado = await alterarConversa(conversa.id, { titulo })
        atualizarHistorico({ id: conversa.id, titulo: resultado.titulo })
      } else {
        await excluirConversa(conversa.id)
        setHistorico(itens => itens.filter(item => item.id !== conversa.id))
        setUltimaConversa(atual => atual === conversa.id ? undefined : atual)
        if (localRef.current === `/conversas/${conversa.id}`) navegar('/chat', { replace: true })
        atualizarHistorico()
      }
      dialogoHistorico.current?.close()
    } catch (falha) {
      setErroAcaoHistorico(mensagemErro(falha))
    } finally {
      setSalvandoHistorico(false)
    }
  }

  function iniciarConversa(id: string) {
    setUltimaConversa(id)
    if (localRef.current === local.pathname && local.pathname === '/chat') {
      navegar(`/conversas/${id}`, { replace: true })
    }
  }

  async function acionar(acao: () => Promise<void>) {
    setOcupado(true)
    setErro('')
    try {
      await acao()
    } catch (falha) {
      setErro(mensagemErro(falha))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <div className="aplicacao" data-tema={perfil.tema} data-lateral-expandida={expandida}>
      <aside
        className={expandida ? 'lateral expandida' : 'lateral'}
        onMouseEnter={() => setPassando(true)}
        onMouseLeave={() => setPassando(false)}
        onFocus={() => setFoco(true)}
        onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setFoco(false) }}
        onKeyDown={(e) => { if (e.key === 'Escape') { setAberta(false); setFoco(false) } }}
      >
        <div className="lateral-topo">
          <button className="icone" type="button" title="Alternar menu lateral" aria-label="Alternar menu lateral" aria-controls="navegacao" aria-expanded={expandida} onClick={() => setAberta(!aberta)}>
            <PanelLeft size={21} />
          </button>
          {expandida && <button className="icone" type="button" title="Fixar barra lateral" aria-label="Fixar barra lateral" aria-pressed={fixada} onClick={() => setFixada(!fixada)}><Pin size={19} /></button>}
        </div>
        <nav id="navegacao" aria-label="Principal">
          <NavLink to="/chat" title="Nova conversa"><MessageSquarePlus size={21} /><span>Nova conversa</span></NavLink>
          <div className="historico-lateral" hidden={!expandida}>
            <h2 id="titulo-historico">Histórico de conversas</h2>
            <div className="rolagem-historico" role="region" aria-labelledby="titulo-historico" tabIndex={0}>
              {falhaHistorico && <button className="secundario" title={falhaHistorico} type="button" onClick={() => atualizarHistorico()}>Recarregar histórico</button>}
              {historico.map((item) => <div className="linha-historico" key={item.id}>
                <NavLink to={`/conversas/${item.id}`} title={item.titulo}><span>{item.titulo}</span></NavLink>
                <button className="icone" type="button" title="Renomear conversa" aria-label={`Renomear ${item.titulo}`} onClick={() => abrirAcaoHistorico('editar', item)}>
                  <Pencil size={15} aria-hidden="true" />
                </button>
                <button className="icone" type="button" title="Excluir conversa" aria-label={`Excluir ${item.titulo}`} onClick={() => abrirAcaoHistorico('excluir', item)}>
                  <Trash2 size={15} aria-hidden="true" />
                </button>
              </div>)}
              {proximaPagina !== null && <button className="secundario" type="button" disabled={carregandoHistorico}
                onClick={() => void carregarMaisConversas()}>Carregar mais conversas</button>}
            </div>
          </div>
          <NavLink to="/receitas-salvas" title="Receitas salvas"><Bookmark size={21} /><span>Receitas salvas</span></NavLink>
          <div className="lateral-rodape">
            <NavLink to="/despensa" title="Despensa"><PackageOpen size={21} /><span>Despensa</span></NavLink>
            <NavLink to="/observacoes" title="Observações"><NotebookPen size={21} /><span>Observações</span></NavLink>
          </div>
        </nav>
      </aside>
      <dialog className="dialogo-estoque" ref={dialogoHistorico} aria-labelledby="titulo-acao-historico"
        onClose={() => setAcaoHistorico(null)} onCancel={e => { if (salvandoHistorico) e.preventDefault() }}>
        {acaoHistorico && <form className="form-estoque" onSubmit={confirmarAcaoHistorico} aria-busy={salvandoHistorico}>
          <h2 id="titulo-acao-historico">{acaoHistorico.tipo === 'editar' ? 'Renomear conversa' : 'Excluir conversa'}</h2>
          {acaoHistorico.tipo === 'editar' ? <>
            <label htmlFor="novo-titulo-historico">Título da conversa</label>
            <input id="novo-titulo-historico" value={tituloHistorico} maxLength={100} required autoFocus
              disabled={salvandoHistorico} onChange={e => setTituloHistorico(e.target.value)} />
          </> : <p>Excluir a conversa “{acaoHistorico.conversa.titulo}”?</p>}
          {erroAcaoHistorico && <p className="erro" role="alert">{erroAcaoHistorico}</p>}
          <div className="acoes-linha">
            <button type="button" className="secundario" autoFocus={acaoHistorico.tipo === 'excluir'} disabled={salvandoHistorico}
              onClick={() => dialogoHistorico.current?.close()}>Cancelar</button>
            <button type="submit" className="primario" disabled={salvandoHistorico || (acaoHistorico.tipo === 'editar' && !tituloHistorico.trim())}>
              {acaoHistorico.tipo === 'editar' ? 'Salvar título' : 'Excluir conversa'}
            </button>
          </div>
        </form>}
      </dialog>
      <div className="area-principal">
        <header className="cabecalho">
          <Link to={ultimaConversa ? `/conversas/${ultimaConversa}` : '/chat'} aria-label="V.Chef, voltar ao chat"><Marca /></Link>
          <div className="cabecalho-acoes">
            <button className="icone" type="button" disabled={ocupado} aria-label={escuro ? 'Ativar modo claro' : 'Ativar modo escuro'} onClick={() => void acionar(() => salvar({ tema: escuro ? 'claro' : 'escuro' }))}>
              {escuro ? <Sun size={21} /> : <Moon size={21} />}
            </button>
            <div className="perfil-menu" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setMenu(false) }} onKeyDown={(e) => { if (e.key === 'Escape') { setMenu(false); e.currentTarget.querySelector('button')?.focus() } }}>
              <button className="icone avatar" type="button" aria-label="Menu da conta" aria-expanded={menu} onClick={() => setMenu(!menu)}><UserRound size={21} /></button>
              {menu && <div className="perfil-opcoes">
                <strong>{perfil.nome}</strong>
                <span>{perfil.email}</span>
                <Link to="/configuracoes" onClick={() => setMenu(false)}><Settings size={17} /> Configurações</Link>
                <button type="button" disabled={ocupado} onClick={() => void acionar(async () => { await sair(); aoSair() })}><LogOut size={17} /> Sair</button>
              </div>}
            </div>
          </div>
        </header>
        <main>
          {erro && <p role="alert" className="pagina erro">{erro}</p>}
          <div hidden={!emChat}>
            <ChatAtual
              id={emChat ? idRota : ultimaConversa}
              tituloHistorico={historico.find(item => item.id === (emChat ? idRota : ultimaConversa))?.titulo}
              visivel={emChat}
              aoIniciar={iniciarConversa}
              aoAlterarHistorico={atualizarHistorico}
            />
          </div>
          <Routes>
            <Route path="/chat" element={null} />
            <Route path="/conversas/:id" element={null} />
            <Route path="/despensa" element={<Despensa />} />
            <Route path="/observacoes" element={<Observacoes />} />
            <Route path="/receitas-salvas" element={<ReceitasSalvas />} />
            <Route path="/configuracoes" element={<Configuracoes perfil={perfil} salvar={salvar} />} />
            <Route path="/analise-nutricional" element={<AnaliseNutricional />} />
            <Route path="*" element={<Navigate to="/chat" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}

export function App() {
  const navigate = useNavigate()
  const [perfil, setPerfil] = useState<Perfil | null | undefined>(undefined)
  const [erro, setErro] = useState('')
  const [consulta, setConsulta] = useState(0)

  useEffect(() => {
    let ativo = true
    consultarPerfil().then((conta) => {
      if (ativo) setPerfil(conta)
    }).catch((falha) => {
      if (ativo) setErro(mensagemErro(falha))
    })
    return () => { ativo = false }
  }, [consulta])

  if (erro) return <main className="pagina"><p role="alert">{erro}</p><button className="primario" onClick={() => { setErro(''); setConsulta(consulta + 1) }}>Tentar novamente</button></main>
  if (perfil === undefined) return <main className="pagina" role="status">Carregando…</main>
  if (perfil === null) {
    return <Routes>
      <Route path="/login" element={<Login aoEntrar={(conta) => { setPerfil(conta); navigate('/chat', { replace: true }) }} />} />
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  }
  return <ProvedorColecao key={perfil.id}>
    <Layout perfil={perfil} salvar={async (campos) => { setPerfil(await salvarPerfil(campos)) }} aoSair={() => setPerfil(null)} />
  </ProvedorColecao>
}
