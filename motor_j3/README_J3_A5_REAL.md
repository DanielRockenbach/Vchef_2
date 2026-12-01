# J3 com a A5 real — uso e limitações

Este é um **adendo** à B6.3. Ele mantém os componentes e contratos originais e acrescenta `src/j3_a5_real.py` para usar os pesos **treinados** da A5, com os limiares congelados da A4.

## Arquivos externos necessários

- **CNN F4:** `nutrition5k_phase4_artifacts.zip` (checkpoint selecionado da Fase 4; hash do checkpoint dentro do ZIP conferido pelo código B6.2).
- **C-SEG A3/A5:** `best.pt`, SHA-256 `5dc14d80683da89c8a4a057e221938a37e90f803974ec8e1a16427be04fb60d6`.
  - O arquivo recebido como `best.pt.zip` é **o próprio arquivo PyTorch serializado em formato ZIP**. Não extraia os conteúdos internos; passe o caminho diretamente ou renomeie para `best.pt`.
- **Fotos de entrada:** JPG/PNG/JFIF dentro de uma única pasta de experimento, com `image_path` relativo a ela e `image_id` no formato `ext_aaaammdd_nnn`.

Os dois checkpoints e as fotos **não** estão incluídos neste ZIP. Preserve-os separadamente.

## Requisitos

Python, PyTorch, torchvision, numpy, Pillow e pandas (consulte `requirements_b6_2.txt`). O teste local foi executado em CPU com Python 3.13 e torch 2.10.0+cpu.

## 1. Inferência dos dois modos

Crie uma pasta de experimento, por exemplo `/tmp/refeicoes`, e coloque uma imagem em `/tmp/refeicoes/imagens/ext_20261128_701.jpg`. A partir da pasta deste projeto:

```bash
python examples/run_j3_a5_real.py \
  --root /tmp/refeicoes \
  --image imagens/ext_20261128_701.jpg \
  --image-id ext_20261128_701 \
  --f4 /caminho/nutrition5k_phase4_artifacts.zip \
  --a3 /caminho/best.pt
```

Saídas: `imagens_normalizadas/<image_id>.png`, `cseg/<image_id>_mask.png` e `results/J3/<image_id>/integracao.json` na mesma raiz. A pasta `cseg/` continua **provisória até a aprovação conjunta da condição C2**.

O C-GLOBAL produz a estimativa independente de kcal. O C-SEG gera máscaras e candidatos de alimento, mas **não confirma alimento, preparo ou peso**. O modo detalhado normalmente fica `needs_review` até o usuário revisar.

## 2. Revisão e cálculo TACO

Após abrir o JSON e confirmar pessoalmente os alimentos, preparos e massas, produza uma **lista JSON** com escolhas válidas do contrato B4. Execute:

```bash
python examples/review_j3_a5_result.py \
  --root /tmp/refeicoes \
  --result results/J3/ext_20261128_701/integracao.json \
  --choices /caminho/escolhas_confirmadas.json \
  --output results/J3/ext_20261128_701/revisao_humana.json
```

Isso usa B4 **sem alterar seus arquivos** e **não refaz a inferência**. Se for necessário corrigir uma classe, use `correcao_categoria_manual`, `categoria_corrigida`, `motivo_correcao_categoria` e justificativa individual; itens não detectados exigem `adicionado_manualmente` com `group_id` `manual_...`. Os nomes e regras completas permanecem no notebook B4 aprovado. **Nunca invente gramas ou marque `synthetic_fixture` como confirmação real.**

## 3. Atenções e testes

- Os testes anteriores B6.3: 71/71. Com os 7 testes adicionais A5: **78/78** neste ambiente, com `A3_CHECKPOINT` definido.
- As 5 fotos reais + 5 geradas por IA foram processadas com ambos os checkpoints; 10 C-SEG `ok` e 10 C-GLOBAL `ok`. 39 grupos, 31 com `needs_review=true`.
- O caso EXIF J2-002 permanece 480x640; J2-004 ilegível segue sem máscara.
- O C-MEAL de 80 g de arroz integral no prato real 3 foi `complete`, com 98,83 kcal e macronutrientes da TACO; a CNN independente deu 107,01 kcal.
- A5 reportou reprovação do critério estrito de paridade CPU x A4/GPU com TF32; **essa ressalva não foi retirada**.
- Classes erradas foram observadas, inclusive falsas classes `wine`, `ice cream` e `steak` em pratos que não continham esses alimentos. `needs_review=false` não prova acerto.
- A interpretação de 61 classes fracas, excesso de revisão, `pork` e pasta `cseg/` exigem ata/aceite conjunto A+B. Este pacote **não equivale ao aceite final do J3**.

### Reproduzir os testes de software

```bash
A3_CHECKPOINT=/caminho/best.pt python -m pytest -q tests/test_b6.py tests/test_b6_2.py tests/test_j3_b6_3.py tests/test_j3_a5_real.py
```

Sem `A3_CHECKPOINT`, os testes dependentes dos pesos reais são pulados; 71 testes originais continuam executáveis. A5 fonte original foi copiada sem alterações (`dependencies/A5/codigo/cseg_export.py`); o carregamento seguro do checkpoint usa `torch.load(weights_only=True)` com uma única classe de metadado autorizada (`TorchVersion`) no adaptador B.
