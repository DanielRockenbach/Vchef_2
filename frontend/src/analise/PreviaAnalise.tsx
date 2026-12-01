import { useEffect, useId, useRef, useState, type ChangeEvent } from 'react'
import { Camera, ChefHat, ImagePlus } from 'lucide-react'
import { calcularExemplo, itensExemplo, massaValida, medidas, type ItemRevisao, type ResultadoDetalhado } from './cenarios'
import './previa.css'

type Modo = 'rapida' | 'detalhada'
type Rapida = 'ociosa' | 'carregando' | 'indisponivel' | 'concluida'
type Detalhada = 'ociosa' | 'carregando' | 'sem-alimentos' | 'indisponivel' | 'revisao' | 'concluida'
type Foto = { arquivo: File; url: string; id: string }
const numero = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 })

export function EscolherFoto({ aoEscolher }: { aoEscolher: (arquivo: File) => void }) {
  const id = useId()
  function selecionar(e: ChangeEvent<HTMLInputElement>) {
    const arquivo = e.currentTarget.files?.[0]
    if (arquivo) aoEscolher(arquivo)
    e.currentTarget.value = ''
  }
  return <div className="acoes-linha">
    <input id={`${id}-arquivo`} className="visualmente-oculto" type="file" accept="image/*" onChange={selecionar} />
    <label htmlFor={`${id}-arquivo`} className="secundario analise-seletor"><ImagePlus size={18} aria-hidden="true" /> Selecionar foto</label>
    <input id={`${id}-camera`} className="visualmente-oculto" type="file" accept="image/*" capture="environment" onChange={selecionar} />
    <label htmlFor={`${id}-camera`} className="secundario analise-seletor"><Camera size={18} aria-hidden="true" /> Usar câmera</label>
  </div>
}

function RevisarItens({ itens, alterar, aoCalcular }: {
  itens: ItemRevisao[]
  alterar: (id: string, dados: Partial<ItemRevisao>) => void
  aoCalcular: () => void
}) {
  return <form className="analise-revisao" onSubmit={(e) => { e.preventDefault(); aoCalcular() }}>
    <p>Confira o alimento e o preparo, informe a massa em gramas e confirme os itens que deseja incluir.</p>
    {itens.map((item, indice) => <fieldset className="analise-item" key={item.id}>
      <legend>Item {indice + 1}</legend>
      {item.classe === 'pork' && <p role="note" className="analise-aviso">A classe sugerida foi carne suína. Confirme ou corrija a identificação antes de incluir o item.</p>}
      <div className="analise-campos">
        <label>Alimento<input value={item.alimento} onChange={(e) => alterar(item.id, { alimento: e.target.value, confirmado: false })} /></label>
        <label>Preparo<input value={item.preparo} onChange={(e) => alterar(item.id, { preparo: e.target.value, confirmado: false })} /></label>
        <label>Massa (g)<input type="number" step="any" value={item.massa} onChange={(e) => alterar(item.id, { massa: e.target.value, confirmado: false })} /></label>
      </div>
      {!!item.massa && !massaValida(item.massa) && <p className="erro">Informe uma massa maior que zero.</p>}
      <label className="analise-checkbox">
        <input type="checkbox" checked={item.confirmado} disabled={!massaValida(item.massa) || !item.alimento.trim() || !item.preparo.trim()}
          onChange={(e) => alterar(item.id, { confirmado: e.target.checked })} />
        Confirmar item {indice + 1}
      </label>
    </fieldset>)}
    <button type="submit" className="primario">Ver resultado detalhado</button>
  </form>
}

function ExibirDetalhada({ resultado }: { resultado: ResultadoDetalhado }) {
  return <div className="analise-detalhe">
    {resultado.totais ? <>
      <p className="analise-aviso">{resultado.pendentes.length ? 'Cobertura parcial' : 'Cobertura completa'} · {resultado.linhas.length} {resultado.linhas.length === 1 ? 'item calculado' : 'itens calculados'}</p>
      <div className="analise-tabela">
        <table aria-label="Nutrientes por item e total da simulação">
          <thead><tr><th scope="col">Alimento</th><th scope="col">Massa</th>{medidas.map(({ chave, rotulo }) => <th key={chave} scope="col">{rotulo}</th>)}</tr></thead>
          <tbody>{resultado.linhas.map((item) => <tr key={item.id}>
            <th scope="row">{item.alimento}<small>{item.preparo}</small></th>
            <td>{numero.format(item.massa)} g</td>
            {medidas.map(({ chave, unidade }) => <td key={chave}>{item.nutrientes[chave] === null ? 'Indisponível' : `${numero.format(item.nutrientes[chave])} ${unidade}`}</td>)}
          </tr>)}</tbody>
          <tfoot><tr><th scope="row" colSpan={2}>Total dos itens calculados</th>
            {medidas.map(({ chave, unidade }) => <td key={chave}>{resultado.totais?.[chave] == null ? 'Indisponível' : `${numero.format(resultado.totais[chave])} ${unidade}`}</td>)}
          </tr></tfoot>
        </table>
      </div>
    </> : <p className="analise-aviso">Nenhum item confirmado com massa válida e correspondência disponível.</p>}
    {!!resultado.pendentes.length && <>
      <h3>Itens pendentes</h3>
      <ul>{resultado.pendentes.map((item) => <li key={item.id}><strong>{item.alimento}</strong> · {item.motivo}</li>)}</ul>
    </>}
  </div>
}

export function PreviaAnalise() {
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [foto, setFoto] = useState<Foto | null>(null)
  const [erroFoto, setErroFoto] = useState('')
  const [modo, setModo] = useState<Modo>('rapida')
  const [rapida, setRapida] = useState<Rapida>('ociosa')
  const [detalhada, setDetalhada] = useState<Detalhada>('ociosa')
  const [cenarioRapido, setCenarioRapido] = useState('resultado')
  const [cenarioDetalhado, setCenarioDetalhado] = useState('parcial')
  const [itens, setItens] = useState<ItemRevisao[]>([])
  const [resultado, setResultado] = useState<ResultadoDetalhado | null>(null)
  const temporizador = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const ocupado = rapida === 'carregando' || detalhada === 'carregando'

  useEffect(() => () => clearTimeout(temporizador.current), [])

  useEffect(() => {
    if (!arquivo) return
    const url = URL.createObjectURL(arquivo)
    const imagem = new Image()
    let ativo = true
    imagem.src = url
    imagem.decode().then(() => {
      if (ativo) setFoto({ arquivo, url, id: crypto.randomUUID() })
    }).catch(() => {
      if (ativo) {
        setErroFoto('Não foi possível ler esta imagem. Selecione outra foto.')
        setArquivo(null)
      }
    })
    return () => {
      ativo = false
      URL.revokeObjectURL(url)
    }
  }, [arquivo])

  function limpar() {
    clearTimeout(temporizador.current)
    setArquivo(null)
    setFoto(null)
    setErroFoto('')
    setRapida('ociosa')
    setDetalhada('ociosa')
    setItens([])
    setResultado(null)
    setModo('rapida')
  }

  function escolher(proximo: File) {
    limpar()
    if (proximo.size === 0 || (proximo.type && !proximo.type.startsWith('image/'))) {
      setErroFoto('Selecione um arquivo de imagem legível.')
      return
    }
    setArquivo(proximo)
  }

  function iniciar() {
    if (!foto || ocupado) return
    if (modo === 'rapida') {
      setRapida('carregando')
      temporizador.current = setTimeout(() => setRapida(cenarioRapido === 'falha' ? 'indisponivel' : 'concluida'), 350)
      return
    }
    setDetalhada('carregando')
    setItens([])
    setResultado(null)
    temporizador.current = setTimeout(() => {
      if (cenarioDetalhado === 'falha') setDetalhada('indisponivel')
      else if (cenarioDetalhado === 'vazio') setDetalhada('sem-alimentos')
      else {
        setItens(itensExemplo(cenarioDetalhado === 'parcial'))
        setDetalhada('revisao')
      }
    }, 350)
  }

  return (
    <main className="pagina previa-analise">
      <header className="analise-cabecalho">
        <span className="marca"><ChefHat size={25} aria-hidden="true" /> V.Chef</span>
        <h1>Análise nutricional por imagem</h1>
        <p className="analise-aviso">Prévia de desenvolvimento. Os cenários usam valores fictícios e a foto permanece nesta aba.</p>
      </header>
      <div className="analise-grade">
        <section className="painel analise-foto">
          <h2>Foto do prato</h2>
          {!foto && <EscolherFoto aoEscolher={escolher} />}
          {arquivo && !foto && <p role="status">Verificando foto…</p>}
          {erroFoto && <p className="erro" role="alert">{erroFoto}</p>}
          {foto && <>
            <img src={foto.url} alt="Prévia da foto selecionada" />
            <p className="texto-suave analise-nome-foto">{foto.arquivo.name}</p>
            <p className="texto-suave analise-id">Imagem <code>{foto.id}</code></p>
            <div className="acoes-linha"><EscolherFoto aoEscolher={escolher} /><button type="button" className="secundario" onClick={limpar}>Descartar foto</button></div>
          </>}
        </section>
        <div className="analise-resultados">
          <section className="painel analise-secao">
            <h2>Modo de análise</h2>
            <fieldset className="analise-modos" disabled={!foto || ocupado}>
              <legend className="visualmente-oculto">Escolher modo</legend>
              <label className="analise-checkbox"><input type="radio" name="modo" checked={modo === 'rapida'} onChange={() => setModo('rapida')} /> Rápida</label>
              <label className="analise-checkbox"><input type="radio" name="modo" checked={modo === 'detalhada'} onChange={() => setModo('detalhada')} /> Detalhada</label>
              {modo === 'rapida' ? <label>Cenário de teste
                <select value={cenarioRapido} onChange={(e) => setCenarioRapido(e.target.value)}>
                  <option value="resultado">Estimativa disponível</option><option value="falha">Estimativa indisponível</option>
                </select>
              </label> : <label>Cenário de teste
                <select value={cenarioDetalhado} onChange={(e) => setCenarioDetalhado(e.target.value)}>
                  <option value="parcial">Sugestões com revisão parcial</option><option value="completo">Sugestões com revisão completa</option>
                  <option value="vazio">Nenhum alimento sugerido</option><option value="falha">Segmentação indisponível</option>
                </select>
              </label>}
            </fieldset>
            <button type="button" className="primario" disabled={!foto || ocupado} onClick={iniciar}>{ocupado ? 'Simulando…' : 'Simular análise'}</button>
          </section>
          {rapida !== 'ociosa' && <section className="painel analise-secao" aria-busy={rapida === 'carregando'}>
            <h2>Estimativa calórica da foto</h2>
            {rapida === 'carregando' && <p role="status">Simulando estimativa…</p>}
            {rapida === 'indisponivel' && <p role="status">Estimativa rápida indisponível neste cenário.</p>}
            {rapida === 'concluida' && <p className="analise-kcal"><strong>520 kcal</strong> <span className="texto-suave">Valor fictício</span></p>}
          </section>}
          {detalhada !== 'ociosa' && <section className="painel analise-secao" aria-busy={detalhada === 'carregando'}>
            <h2>Análise detalhada</h2>
            {detalhada === 'carregando' && <p role="status">Simulando identificação dos alimentos…</p>}
            {detalhada === 'indisponivel' && <p role="status">A identificação dos alimentos está indisponível neste cenário.</p>}
            {detalhada === 'sem-alimentos' && <p role="status">Nenhum alimento foi sugerido neste cenário.</p>}
            {detalhada === 'revisao' && <RevisarItens itens={itens}
              alterar={(id, dados) => setItens((atuais) => atuais.map((item) => item.id === id ? { ...item, ...dados } : item))}
              aoCalcular={() => { setResultado(calcularExemplo(itens)); setDetalhada('concluida') }} />}
            {detalhada === 'concluida' && resultado && <>
              <ExibirDetalhada resultado={resultado} />
              <button className="secundario" type="button" onClick={() => setDetalhada('revisao')}>Revisar itens</button>
            </>}
          </section>}
        </div>
      </div>
    </main>
  )
}
