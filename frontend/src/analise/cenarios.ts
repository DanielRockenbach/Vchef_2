export type Nutrientes = { kcal: number | null; proteinas: number | null; carboidratos: number | null; gorduras: number | null }
export type ItemRevisao = {
  id: string
  classe: string
  alimento: string
  preparo: string
  massa: string
  confirmado: boolean
}
export type LinhaNutricional = { id: string; alimento: string; preparo: string; massa: number; nutrientes: Nutrientes }
export type ResultadoDetalhado = {
  linhas: LinhaNutricional[]
  pendentes: { id: string; alimento: string; motivo: string }[]
  totais: Nutrientes | null
}

export const medidas = [
  { chave: 'kcal', rotulo: 'Energia', unidade: 'kcal' },
  { chave: 'proteinas', rotulo: 'Proteínas', unidade: 'g' },
  { chave: 'carboidratos', rotulo: 'Carboidratos', unidade: 'g' },
  { chave: 'gorduras', rotulo: 'Gorduras', unidade: 'g' },
] as const

// Cenários de interface. Os números abaixo são fictícios e não vêm da TACO.
const catalogo: Record<string, Nutrientes> = {
  'arroz branco|cozido': { kcal: 120, proteinas: 3, carboidratos: 25, gorduras: 1 },
  'cenoura|cozida': { kcal: 35, proteinas: 1, carboidratos: 8, gorduras: 0.2 },
  'carne suina|assada': { kcal: 200, proteinas: 20, carboidratos: null, gorduras: 10 },
}

export function itensExemplo(parcial: boolean): ItemRevisao[] {
  const itens = [
    { id: 'arroz', classe: 'rice', alimento: 'Arroz branco', preparo: 'Cozido', massa: '', confirmado: false },
    { id: 'cenoura', classe: 'carrot', alimento: 'Cenoura', preparo: 'Cozida', massa: '', confirmado: false },
  ]
  if (parcial) itens.push(
    { id: 'carne', classe: 'pork', alimento: 'Carne suína', preparo: 'Assada', massa: '', confirmado: false },
    { id: 'molho', classe: 'sauce', alimento: 'Molho do prato', preparo: '', massa: '', confirmado: false },
  )
  return itens
}

const normalizar = (texto: string) => texto.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase('pt-BR').trim()

export function massaValida(massa: string): boolean {
  const valor = Number(massa)
  return Number.isFinite(valor) && valor > 0
}

export function calcularExemplo(itens: ItemRevisao[]): ResultadoDetalhado {
  const linhas: LinhaNutricional[] = []
  const pendentes: ResultadoDetalhado['pendentes'] = []
  for (const item of itens) {
    const alimento = item.alimento.trim() || 'Alimento sem nome'
    const referencia = catalogo[`${normalizar(item.alimento)}|${normalizar(item.preparo)}`]
    if (!item.confirmado || !massaValida(item.massa) || !referencia) {
      const motivo = !item.confirmado ? 'Aguardando confirmação'
        : !massaValida(item.massa) ? 'Informe uma massa positiva'
        : 'Alimento ou preparo sem correspondência no cenário de teste'
      pendentes.push({ id: item.id, alimento, motivo })
      continue
    }
    const massa = Number(item.massa)
    const nutrientes = Object.fromEntries(medidas.map(({ chave }) => [
      chave, referencia[chave] === null ? null : referencia[chave] * (massa / 100),
    ])) as Nutrientes
    linhas.push({ id: item.id, alimento, preparo: item.preparo, massa, nutrientes })
  }
  const totais = linhas.length ? Object.fromEntries(medidas.map(({ chave }) => [
    chave,
    linhas.some((item) => item.nutrientes[chave] === null)
      ? null
      : linhas.reduce((soma, item) => soma + (item.nutrientes[chave] ?? 0), 0),
  ])) as Nutrientes : null
  return { linhas, pendentes, totais }
}
