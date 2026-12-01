import { useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router'
import {
  consultarCatalogoTaco, descartarAnalise, enviarFotoAnalise, executarModoAnalise,
  listarAnalisesSalvas, mensagemErro, revisarAnalise, salvarAnalise,
  type AlimentoTaco, type AnaliseNutricional, type EscolhaAnalise, type GrupoAnalise, type ModoAnalise,
} from '../api'
import { EscolherFoto } from './PreviaAnalise'
import './previa.css'

type Escolha = { acao: 'pendente' | 'confirmar' | 'excluir'; busca: string; alimento: string; massa: string; motivo: string }
const inicial: Escolha = { acao: 'pendente', busca: '', alimento: '', massa: '', motivo: '' }
const numero = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 2 })
const medidas = [
  ['kcal', 'Energia', 'kcal'], ['protein_g', 'Proteínas', 'g'], ['carbs_g', 'Carboidratos', 'g'], ['fat_g', 'Gorduras', 'g'],
] as const
const textoBusca = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase('pt-BR')

function RevisarGrupo({ grupo, escolha, catalogo, alterar }: {
  grupo: GrupoAnalise; escolha: Escolha; catalogo: AlimentoTaco[]; alterar: (dados: Partial<Escolha>) => void
}) {
  const manual = escolha.alimento && !grupo.opcoes.includes(escolha.alimento)
  const busca = textoBusca(escolha.busca).trim()
  const alimentos = catalogo.filter(a => a.id === escolha.alimento || grupo.opcoes.includes(a.id) ||
    (busca.length >= 2 && textoBusca(a.nome).includes(busca)))
  return <fieldset className="analise-item">
    <legend>{grupo.classe}</legend>
    {grupo.classe === 'pork' && <p className="analise-aviso">Confirme ou corrija a identificação da carne suína.</p>}
    {!!grupo.motivos.length && <p className="texto-suave">Motivos de revisão {grupo.motivos.join(', ')}</p>}
    <label>Decisão
      <select value={escolha.acao} onChange={e => alterar({ acao: e.target.value as Escolha['acao'] })}>
        <option value="pendente">Manter pendente</option><option value="confirmar">Confirmar item</option><option value="excluir">Excluir item</option>
      </select>
    </label>
    {escolha.acao === 'confirmar' && <div className="analise-campos">
      <label>Buscar no catálogo TACO<input value={escolha.busca} onChange={e => alterar({ busca: e.target.value })} placeholder="Nome do alimento" /></label>
      <label>Alimento e preparo
        <select required value={escolha.alimento} onChange={e => alterar({ alimento: e.target.value, motivo: '' })}>
          <option value="">Selecione</option>
          {alimentos.map(a => <option key={a.id} value={a.id}>{a.nome} {a.preparo ? `· ${a.preparo}` : ''}</option>)}
        </select>
      </label>
      <label>Massa comestível (g)<input required type="number" min="0.001" step="any" value={escolha.massa} onChange={e => alterar({ massa: e.target.value })} /></label>
      {manual && <label>Motivo da associação manual<input required maxLength={500} value={escolha.motivo} onChange={e => alterar({ motivo: e.target.value })} /></label>}
    </div>}
  </fieldset>
}

function ResultadoTaco({ resultado }: { resultado: NonNullable<AnaliseNutricional['refeicao']> }) {
  const total = resultado.total_from_items
  const calculados = resultado.items.filter(i => i.mass_g != null && i.review_status === 'confirmed')
  return <>
    <p className="analise-aviso">
      {resultado.status === 'complete' ? 'Cobertura completa' : resultado.status === 'partial' ? 'Cobertura parcial' : 'Sem total TACO disponível'}
    </p>
    {total && <div className="analise-tabela"><table aria-label="Resultado nutricional pela TACO">
      <thead><tr><th>Alimento</th><th>Massa</th>{medidas.map(([, nome]) => <th key={nome}>{nome}</th>)}</tr></thead>
      <tbody>{calculados.map(i => <tr key={i.group_id}>
        <th scope="row">{i.alimento_confirmado || i.classe_visual}</th><td>{numero.format(i.mass_g ?? 0)} g</td>
        {medidas.map(([k, , unidade]) => <td key={k}>{i[k] == null ? '—' : `${numero.format(i[k])} ${unidade}`}</td>)}
      </tr>)}</tbody>
      <tfoot><tr><th scope="row" colSpan={2}>Total dos itens calculados</th>
        {medidas.map(([k, , unidade]) => <td key={k}>{total[k] == null ? '—' : `${numero.format(total[k])} ${unidade}`}</td>)}
      </tr></tfoot>
    </table></div>}
    {!!resultado.warnings.length && <ul>{resultado.warnings.map(w => <li key={w}>{w}</li>)}</ul>}
  </>
}

export function AnaliseNutricional() {
  const { state } = useLocation()
  const voltar = typeof state?.voltarPara === 'string' && state.voltarPara.startsWith('/conversas/') ? state.voltarPara : '/chat'
  const [foto, setFoto] = useState<File | null>(null)
  const [preview, setPreview] = useState('')
  const [modo, setModo] = useState<ModoAnalise>('rapida')
  const [analise, setAnalise] = useState<AnaliseNutricional | null>(null)
  const [ocupado, setOcupado] = useState('')
  const [erro, setErro] = useState('')
  const [catalogo, setCatalogo] = useState<AlimentoTaco[]>([])
  const [escolhas, setEscolhas] = useState<Record<string, Escolha>>({})
  const [salvas, setSalvas] = useState<AnaliseNutricional[]>([])
  useEffect(() => {
    let ativo = true
    consultarCatalogoTaco().then(r => { if (ativo) setCatalogo(r.alimentos) }).catch(e => { if (ativo) setErro(mensagemErro(e)) })
    listarAnalisesSalvas().then(r => { if (ativo) setSalvas(r.analises) }).catch(e => { if (ativo) setErro(mensagemErro(e)) })
    return () => { ativo = false }
  }, [])
  useEffect(() => {
    if (!foto) return
    const url = URL.createObjectURL(foto)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [foto])

  async function executar(label: string, tarefa: () => Promise<void>) {
    setOcupado(label)
    setErro('')
    try { await tarefa() } catch (e) { setErro(mensagemErro(e)) } finally { setOcupado('') }
  }
  function escolher(arquivo: File) {
    if (!arquivo.size) { setErro('Selecione uma foto JPEG ou PNG.'); return }
    void executar('Preparando foto…', async () => {
      if (analise && !analise.salva) await descartarAnalise(analise.id)
      setAnalise(null); setEscolhas({}); setPreview(''); setFoto(arquivo)
    })
  }
  function descartar() {
    void executar('Descartando foto…', async () => {
      if (analise && !analise.salva) await descartarAnalise(analise.id)
      setAnalise(null); setEscolhas({}); setFoto(null); setPreview('')
    })
  }
  function iniciar() {
    if (!foto) return
    void executar(modo === 'rapida' ? 'Estimando calorias…' : 'Identificando alimentos…', async () => {
      const nova = analise ? await executarModoAnalise(analise.id, modo) : await enviarFotoAnalise(foto, modo)
      setAnalise(nova)
    })
  }
  function revisar(e: FormEvent) {
    e.preventDefault()
    if (!analise) return
    const confirmados: EscolhaAnalise[] = []
    const excluidos: string[] = []
    for (const [id, item] of Object.entries(escolhas)) {
      if (item.acao === 'confirmar') confirmados.push({
        group_id: id, source_record_id: item.alimento, mass_g: Number(item.massa), motivo_correcao: item.motivo,
      })
      if (item.acao === 'excluir') excluidos.push(id)
    }
    void executar('Calculando com a TACO…', async () => { setAnalise(await revisarAnalise(analise.id, confirmados, excluidos)) })
  }
  function salvar() {
    if (!analise) return
    void executar('Salvando análise…', async () => {
      const resultado = await salvarAnalise(analise.id)
      setAnalise(resultado)
      setSalvas(atuais => [resultado, ...atuais.filter(a => a.id !== resultado.id)])
      setFoto(null); setPreview('')
    })
  }

  return <main className="pagina previa-analise">
    <header className="analise-cabecalho">
      <Link className="secundario" to={voltar}>Voltar ao chat</Link>
      <h1>Análise nutricional por imagem</h1>
    </header>
    {erro && <p className="erro" role="alert">{erro}</p>}
    {ocupado && <p role="status">{ocupado}</p>}
    <div className="analise-grade">
      <section className="painel analise-foto">
        <h2>Foto do prato</h2>
        {foto && preview && <img src={preview} alt="Foto selecionada" />}
        {!ocupado && <EscolherFoto aoEscolher={escolher} />}
        {foto && <button className="secundario" disabled={!!ocupado} onClick={descartar}>Descartar foto</button>}
        {analise && <p className="texto-suave analise-id">Imagem <code>{analise.image_id}</code>{analise.salva ? ' · Análise salva' : ''}</p>}
        {!!salvas.length && <label>Análises salvas
          <select disabled={!!ocupado} value={analise?.salva ? analise.id : ''} onChange={e => {
            const saved = salvas.find(a => a.id === e.target.value)
            if (!saved) return
            void executar('Abrindo análise…', async () => {
              if (analise && !analise.salva) await descartarAnalise(analise.id)
              setFoto(null); setPreview(''); setEscolhas({}); setAnalise(saved)
            })
          }}>
            <option value="">Selecione</option>
            {salvas.map(a => <option key={a.id} value={a.id}>{a.image_id} · {a.id.slice(0,8)}</option>)}
          </select>
        </label>}
      </section>
      <div className="analise-resultados">
        <section className="painel analise-secao">
          <h2>Modo de análise</h2>
          <fieldset disabled={!foto || !!ocupado}>
            <legend className="visualmente-oculto">Escolher modo</legend>
            <label className="analise-checkbox"><input type="radio" name="modo" checked={modo === 'rapida'} onChange={() => setModo('rapida')} /> Rápida</label>
            <label className="analise-checkbox"><input type="radio" name="modo" checked={modo === 'detalhada'} onChange={() => setModo('detalhada')} /> Detalhada</label>
          </fieldset>
          <button type="button" className="primario" disabled={!foto || !!ocupado} onClick={iniciar}>Analisar foto</button>
        </section>
        {analise?.rapida && <section className="painel analise-secao">
          <h2>Estimativa da CNN</h2>
          {analise.rapida.kcal == null ? <p>Estimativa rápida indisponível.</p> :
            <p className="analise-kcal"><strong>{numero.format(analise.rapida.kcal)} kcal</strong> <span>Estimativa global da foto</span></p>}
        </section>}
        {(analise?.detalhada || analise?.refeicao) && <section className="painel analise-secao">
          <h2>Cálculo detalhado pela TACO</h2>
          {analise.detalhada && !analise.detalhada.grupos.length && <p>{analise.detalhada.status === 'no_food' ?
            'Nenhum alimento foi sugerido.' : 'A segmentação está indisponível.'}</p>}
          {analise.detalhada && !!analise.detalhada.grupos.length && <form className="analise-revisao" onSubmit={revisar}>
            <fieldset disabled={!!ocupado} className="analise-revisao">
              <legend>Revise os grupos sugeridos e confirme as massas</legend>
              {analise.detalhada.grupos.map(g => <RevisarGrupo key={g.id} grupo={g} catalogo={catalogo}
                escolha={escolhas[g.id] || inicial}
                alterar={dados => setEscolhas(atuais => ({ ...atuais, [g.id]: { ...(atuais[g.id] || inicial), ...dados } }))} />)}
              <button type="submit" className="primario">Calcular com a TACO</button>
            </fieldset>
          </form>}
          {analise.refeicao && <ResultadoTaco resultado={analise.refeicao} />}
        </section>}
        {analise && !analise.salva && (analise.rapida?.kcal != null || !!analise.refeicao) &&
          <button className="secundario" type="button" disabled={!!ocupado} onClick={salvar}>Salvar análise</button>}
      </div>
    </div>
  </main>
}
