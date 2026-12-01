export type Perfil = {
  id: number
  nome: string
  email: string
  tema: 'claro' | 'escuro'
}

type Credenciais = { email: string; senha: string }

class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

let csrf: string | undefined

async function enviar<T>(url: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  if (typeof init.body === 'string') headers.set('Content-Type', 'application/json')
  if (csrf && init.method && init.method !== 'GET') headers.set('X-CSRF-Token', csrf)
  const resposta = await fetch(url, { ...init, headers })
  if (!resposta.ok) {
    const payload = await resposta.json().catch(() => null)
    throw new ApiError(resposta.status, payload?.error?.message ?? payload?.mensagem ?? 'Não foi possível concluir a solicitação.')
  }
  return resposta.status === 204 ? undefined as T : resposta.json()
}

async function atualizarToken() {
  const resposta = await enviar<{ csrf_token: string }>('/api/auth/csrf')
  csrf = resposta.csrf_token
}

export async function consultarPerfil() {
  try {
    return await enviar<Perfil>('/api/me')
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

export async function consultarDemonstracao() {
  try {
    return await enviar<Credenciais>('/api/demo/login')
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null
    throw error
  }
}

export async function entrar(credenciais: Credenciais) {
  await atualizarToken()
  const resposta = await enviar<{ perfil: Perfil; csrf_token: string }>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify(credenciais),
  })
  csrf = resposta.csrf_token
  return resposta.perfil
}

export async function sair() {
  await atualizarToken()
  await enviar<void>('/api/auth/logout', { method: 'POST' })
  csrf = undefined
}

export async function salvarPerfil(campos: Partial<Pick<Perfil, 'nome' | 'email' | 'tema'>>) {
  await atualizarToken()
  return enviar<Perfil>('/api/me', { method: 'PATCH', body: JSON.stringify(campos) })
}

export function mensagemErro(erro: unknown) {
  return erro instanceof ApiError ? erro.message : 'Não foi possível acessar o V.Chef. Tente novamente.'
}

export type DadosIngrediente = { nome: string; quantidade: number; unidade: string; categoria: string }
export type Ingrediente = DadosIngrediente & { id: number; emoji: string }
export type Observacao = {
  categoria: 'restricao' | 'nao_gosta' | 'preferencia'
  texto: string
  prioridade: 'obrigatoria' | 'flexivel'
}
type EstadoObservacoes = {
  observacoes: Array<Observacao & { ingrediente_excluido: string | null }>
  versao_obrigatorias: number
}

async function escrever<T>(url: string, method: 'POST' | 'PATCH' | 'PUT' | 'DELETE', dados?: unknown) {
  await atualizarToken()
  return enviar<T>(url, { method, body: dados === undefined ? undefined : JSON.stringify(dados) })
}

export const consultarDespensa = () => enviar<Ingrediente[]>('/api/despensa')
export const adicionarIngrediente = (dados: Omit<DadosIngrediente, 'categoria'> | DadosIngrediente) =>
  escrever<Ingrediente>('/api/despensa', 'POST', dados)
export const editarIngrediente = (id: number, dados: DadosIngrediente | { ajuste: -1 | 1 }) =>
  escrever<Ingrediente>(`/api/despensa/${id}`, 'PATCH', dados)
export const removerIngrediente = (id: number) => escrever<void>(`/api/despensa/${id}`, 'DELETE')
export const consultarObservacoes = () => enviar<EstadoObservacoes>('/api/observacoes')
export const salvarObservacoes = (observacoes: Observacao[], versaoObrigatorias: number) =>
  escrever<EstadoObservacoes>('/api/observacoes', 'PUT', { observacoes, versao_obrigatorias: versaoObrigatorias })
export type Receita = {
  recipe_id: string
  version_id: string
  title: string
  category: string
  description: string
  prep_minutes: number | null
  difficulty: string
  yield: string
  image_ref: string
  saved_version_id?: string | null
  ingredients: { name: string; display: string; quantity: number | null; unit: string | null }[]
  steps: string[]
  pantry: {
    compared_at: string
    missing: { nome: string; quantidade: number; unidade: string }[]
    needs_review: { nome: string; display?: string }[]
  } | null
}
export type ReceitaSalva = Receita & { saved_version_id: string; saved_at: string }

type EstadoImagemReceita = { habilitada: boolean; url: string | null }
const rotaImagem = (versao: string) => `/api/receitas/versoes/${encodeURIComponent(versao)}/imagem`
export const consultarImagemReceita = (versao: string, signal: AbortSignal) =>
  enviar<EstadoImagemReceita>(rotaImagem(versao), { signal })
export const gerarImagemReceita = (versao: string) =>
  escrever<EstadoImagemReceita>(rotaImagem(versao), 'POST')
export type ResultadoReceitas = { type: 'recipes'; receitas: Receita[]; aviso: string | null; convite?: string }
export type Resultado = { type: 'text'; text: string } | ResultadoReceitas
export type EstadoGeracao = 'pending' | 'streaming' | 'completed' | 'failed' | 'cancelled' | 'interrupted'
export type Mensagem = {
  id: number
  texto: string
  resultado: Resultado | null
  generation_id: string
  status: EstadoGeracao
  erro: string | null
}
export type ResumoConversa = { id: string; titulo: string }
export type Conversa = ResumoConversa & { use_pantry: boolean; mensagens: Mensagem[]; mais_antigas: boolean }
export type PedidoChat = {
  client_request_id: string
  conversation_id?: string
  text?: string
  use_pantry?: boolean
  retry_message_id?: number
}
type Inicio = { conversation_id: string; message_id: number; generation_id: string }
export type EventoChat =
  | (Inicio & { type: 'started' })
  | { type: 'text_delta'; generation_id: string; text: string }
  | { type: 'completed'; generation_id: string; result: Resultado }
  | { type: 'cancelled' | 'interrupted' | 'failed'; generation_id: string; error?: { message: string } }

export const listarConversas = (deslocamento = 0) =>
  enviar<ResumoConversa[]>(`/api/conversas?limite=50&deslocamento=${deslocamento}`)
export const consultarConversa = (id: string, antes?: number) =>
  enviar<Conversa>(`/api/conversas/${encodeURIComponent(id)}${antes === undefined ? '' : `?antes=${antes}`}`)
export const alterarConversa = (id: string, dados: { titulo?: string; use_pantry?: boolean }) =>
  escrever<Omit<Conversa, 'mensagens' | 'mais_antigas'>>(`/api/conversas/${encodeURIComponent(id)}`, 'PATCH', dados)
export const excluirConversa = (id: string) => escrever<void>(`/api/conversas/${encodeURIComponent(id)}`, 'DELETE')
export const cancelarGeracao = (id: string) =>
  escrever<{ status: EstadoGeracao }>(`/api/geracoes/${encodeURIComponent(id)}/cancelar`, 'POST')
export const consultarSugestoes = (signal: AbortSignal) =>
  enviar<ResultadoReceitas | { status: 'pending' }>('/api/sugestoes-do-dia', { signal })
export const listarReceitasSalvas = () => enviar<ReceitaSalva[]>('/api/receitas-salvas')
export const marcarReceita = (receita: Receita) =>
  escrever<ReceitaSalva>(`/api/receitas-salvas/${encodeURIComponent(receita.recipe_id)}`, 'PUT', { version_id: receita.version_id })
export const desmarcarReceita = (id: string) =>
  escrever<void>(`/api/receitas-salvas/${encodeURIComponent(id)}`, 'DELETE')

export async function transmitirChat(pedido: PedidoChat, signal: AbortSignal, onEvento: (evento: EventoChat) => void) {
  await atualizarToken()
  const resposta = await fetch('/api/mensagens', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson, application/json', 'X-CSRF-Token': csrf ?? '' },
    body: JSON.stringify(pedido),
    signal,
  })
  if (!resposta.ok) {
    const erro = await resposta.json().catch(() => null)
    throw new ApiError(resposta.status, erro?.error?.message ?? 'Não foi possível enviar a mensagem.')
  }
  if (!resposta.headers.get('Content-Type')?.includes('ndjson')) {
    return await resposta.json() as Inicio & { status: EstadoGeracao }
  }
  const reader = resposta.body?.getReader()
  if (!reader) throw new Error('Fluxo de resposta indisponível')
  const decoder = new TextDecoder()
  let buffer = ''
  let terminal = false
  function consumir(linha: string) {
    if (!linha.trim()) return
    const evento = JSON.parse(linha) as EventoChat
    onEvento(evento)
    if (evento.type !== 'started' && evento.type !== 'text_delta') terminal = true
  }
  try {
    while (true) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      const linhas = buffer.split('\n')
      buffer = linhas.pop() ?? ''
      linhas.forEach(consumir)
      if (done) {
        consumir(buffer)
        break
      }
    }
  } finally {
    reader.releaseLock()
  }
  if (!terminal) throw new Error('Conexão interrompida')
  return null
}
export type ModoAnalise = 'rapida' | 'detalhada'
export type AlimentoTaco = { id: string; nome: string; preparo: string }
export type GrupoAnalise = { id: string; classe: string; motivos: string[]; opcoes: string[] }
export type EscolhaAnalise = { group_id: string; source_record_id: string; mass_g: number; motivo_correcao: string }
type NutrientesTaco = { kcal: number | null; protein_g: number | null; carbs_g: number | null; fat_g: number | null }
type ItemTaco = NutrientesTaco & {
  group_id: string; alimento_confirmado: string | null; classe_visual: string
  mass_g: number | null; review_status: string; warnings: string[]
}
export type AnaliseNutricional = {
  id: string
  image_id: string
  salva: boolean
  rapida: { status: string; kcal: number | null } | null
  detalhada: { status: string; grupos: GrupoAnalise[] } | null
  refeicao: { status: string; total_from_items: NutrientesTaco | null; items: ItemTaco[]; warnings: string[] } | null
}
const rotaAnalises = '/api/analises-nutricionais'
const rotaAnalise = (id: string) => `${rotaAnalises}/${encodeURIComponent(id)}`

export async function enviarFotoAnalise(foto: File, modo: ModoAnalise) {
  await atualizarToken()
  const form = new FormData()
  form.set('foto', foto)
  form.set('modo', modo)
  return enviar<AnaliseNutricional>(rotaAnalises, { method: 'POST', body: form })
}
export const executarModoAnalise = (id: string, modo: ModoAnalise) =>
  escrever<AnaliseNutricional>(rotaAnalise(id) + '/modos', 'POST', { modo })
export const revisarAnalise = (id: string, escolhas: EscolhaAnalise[], excluidos: string[]) =>
  escrever<AnaliseNutricional>(rotaAnalise(id) + '/revisao', 'PUT', { escolhas, excluidos })
export const salvarAnalise = (id: string) => escrever<AnaliseNutricional>(rotaAnalise(id) + '/salvar', 'POST')
export const descartarAnalise = (id: string) => escrever<void>(rotaAnalise(id), 'DELETE')
export const listarAnalisesSalvas = () => enviar<{ analises: AnaliseNutricional[] }>(rotaAnalises)
export const consultarCatalogoTaco = () => enviar<{ alimentos: AlimentoTaco[] }>(rotaAnalises + '/catalogo')
