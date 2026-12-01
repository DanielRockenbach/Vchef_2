# J3 — Integração inicial (B6.3) — 27/11/2026

**Estado:** construção **iniciada**, integração estrutural validada; **J3 ainda não encerrado**.

## O que este pacote faz

Integra, numa única raiz de experimento:

- **C-IMAGE v0.1:** preserva a fotografia original e gera PNG RGB normalizado, sem EXIF Orientation.
- **C-GLOBAL F4/B1 real (se o checkpoint F4 for fornecido):** carrega exclusivamente o modelo F4 selecionado, SHA-256 congelado, e prevê kcal globais.
- **C-SEG de A:** chama o `cseg_export.exportar` original do integrante A e verifica o resultado com seu `validar_cseg.py`.
- **C-REVIEW / C-NUTRI / C-MEAL:** mantém o `B4Bridge` aprovado e rejeita cálculos sem massa humana confirmada.
- **B6Coordinator:** mantém os modos rápido e detalhado independentes, o mesmo `image_id` e a mesma imagem normalizada.

**Não há modelo C-SEG treinado neste pacote.** `--structural-seg` executa um DeepLabV3 com **pesos aleatórios** exclusivamente para validar geometria e contratos. Sem `--a3`, não há reconhecimento real de alimentos. O estado final do J3 continua dependente da A4/A5 do integrante A.

## Artefatos mais importantes

- `src/j3_seg_adapter.py` — adaptador versionado para exportador original A; hash de código verificado.
- `src/j3_workflow.py` — liga B6.1/B6.2 à exportação A, sem alterar contratos.
- `examples/run_j3_b6_3.py` — entrada CLI sem servidor/UI/API inventados.
- `notebooks/J3_B6_3_NAO_EXECUTADO.ipynb` — notebook limpo para Colab/local.
- `tests/test_j3_b6_3.py` — 20 novas verificações (71 contando os 51 anteriores).
- `evidencias/demo_integracao` — logs e saídas dos testes executados com os arquivos J2 *sintéticos*.
- `docs/Relatorio_Parcial_J3_B6_3_2026-11-27.md` — resultados, limites e próximos passos.
- `docs/Plano_Operacional_J3.md` — roteiro de conclusão conjunta com A.
- `dependencies/A_J2/codigo/{cseg_export.py,validar_cseg.py}` — **originais, sem alterações**, byte a byte iguais aos arquivos enviados por A em 27/11.

## Dependências

Python 3.11+, `torch`, `torchvision`, `Pillow`, `numpy`, `pandas` e `pytest`. Podem ser usados os pacotes PyTorch CPU do ambiente; a execução com GPU é opcional.

```bash
python -m pip install -r requirements_b6_2.txt
python -m pytest -q tests
```

## Demonstração estrutural (imagem sintética J2, não mede precisão)

A primeira execução precisa de uma **raiz de experimento limpa**, onde serão escritos `imagens_normalizadas/`, `cseg/` e `results/`. O diretório de máscaras `cseg/` é o padrão *atual* do exportador de A e permanece **provisório**, sujeito ao alinhamento C2 antes da integração definitiva.

```bash
# Na raiz do pacote já extraído: 
python examples/run_j3_b6_3.py \
  --root . \
  --image fixtures/j2/imagens/ext_20261126_001.jpg \
  --image-id ext_20261126_001 \
  --f4 /caminho/nutrition5k_phase4_artifacts.zip \
  --structural-seg
```

A saída CNN é calculada com os pesos **reais** F4, mas a figura J2 é **sintética**, não uma refeição. As máscaras geradas com pesos aleatórios não indicam alimentos reais; C-MEAL só informará a necessidade de revisão, sem inventar massas ou kcal TACO.

Se o checkpoint F4 não estiver disponível, remova `--f4`: o modo rápido fica `unavailable`, sem previsão falsa.

### Quando A disponibilizar A5 real

Depois de A confirmar e entregar a A5, forneça o arquivo `best.pt` da A3 previamente validado por SHA-256 e use **nova raiz de experimento**:

```bash
python examples/run_j3_b6_3.py \
  --root /caminho/do/experimento \
  --image imagens/refeicao.jpg \
  --image-id ext_20261127_101 \
  --f4 /caminho/nutrition5k_phase4_artifacts.zip \
  --a3 /caminho/best.pt
```

Este caminho **foi implementado, mas não foi executado com o checkpoint A3 real**. Mesmo após sua execução, A4/A5 e testes sobre fotografias reais serão necessários para o aceite de J3.

Revisões nutricionais reais só podem ser entregues explicitamente pelo usuário via `--choices /caminho/revisoes.json` junto com `--a3`; não há interface humana completa implementada. O contrato C-REVIEW continua sendo o aprovado em B4.

## Proteções

- O C-SEG só consome PNG RGB com `image_id` válido, dimensões coerentes e **sem EXIF Orientation**.
- `image_path` e `mask_path` permanecem relativos à mesma raiz de experimento.
- A implementação do integrante A **não é editada** e não regrava o PNG normalizado.
- A máscara não é sobrescrita silenciosamente; uma nova tentativa requer raiz limpa ou novo identificador.
- Modelo A3 e código de A são conferidos com SHA-256 antes do uso.
- O modo aleatório é explicitamente identificado e proíbe escolhas nutricionais.
- CNN e TACO nunca são somados; ausências e falhas não viram 0 kcal.

## Estado de aprovação

**71 testes automatizados aprovados na construção inicial.** Demonstração com pesos F4 reais + C-SEG aleatório reproduzida para os casos sintéticos 001 e 002. Caso inválido 004 tratado sem rodar modelos. **J3 ainda não aprovado/encerrado.**
