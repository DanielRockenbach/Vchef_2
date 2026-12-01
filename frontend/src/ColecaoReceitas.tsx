import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { desmarcarReceita, listarReceitasSalvas, marcarReceita, mensagemErro, type Receita, type ReceitaSalva } from './api'

type Colecao = {
  receitas: Record<string, ReceitaSalva> | null
  erro: string
  recarregar: () => void
  pendentes: ReadonlySet<string>
  salvar: (receita: Receita) => Promise<void>
  remover: (id: string) => Promise<void>
}

const ContextoColecao = createContext<Colecao | null>(null)

export function ProvedorColecao({ children }: { children: ReactNode }) {
  const [receitas, setReceitas] = useState<Record<string, ReceitaSalva> | null>(null)
  const [erro, setErro] = useState('')
  const [consulta, setConsulta] = useState(0)
  const operacoes = useRef(new Set<string>())
  const [pendentes, setPendentes] = useState<ReadonlySet<string>>(new Set())

  useEffect(() => {
    let ativo = true
    listarReceitasSalvas().then((dados) => {
      if (ativo) setReceitas(Object.fromEntries(dados.map((item) => [item.recipe_id, item])))
    }).catch((falha) => {
      if (ativo) setErro(mensagemErro(falha))
    })
    return () => { ativo = false }
  }, [consulta])

  async function alterar(id: string, operacao: () => Promise<ReceitaSalva | void>) {
    if (operacoes.current.has(id)) return
    operacoes.current.add(id)
    setPendentes(new Set(operacoes.current))
    try {
      const receita = await operacao()
      setReceitas((atual) => {
        const proximo = { ...atual }
        if (receita) proximo[id] = receita
        else delete proximo[id]
        return proximo
      })
    } finally {
      operacoes.current.delete(id)
      setPendentes(new Set(operacoes.current))
    }
  }

  return <ContextoColecao.Provider value={{
    receitas, erro, pendentes,
    recarregar: () => { setErro(''); setConsulta((atual) => atual + 1) },
    salvar: (receita) => alterar(receita.recipe_id, () => marcarReceita(receita)),
    remover: (id) => alterar(id, () => desmarcarReceita(id)),
  }}>{children}</ContextoColecao.Provider>
}

export function useColecaoReceitas() {
  const dados = useContext(ContextoColecao)
  if (!dados) throw new Error('Coleção de receitas depende da sessão.')
  return dados
}
