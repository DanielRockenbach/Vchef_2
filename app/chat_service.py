from contextlib import closing
from datetime import datetime, timezone
import json
import logging
import re
from time import time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.condicoes import exclusao_reconhecida, verificar_exclusao
from app.estoque import UNIDADES, comparar_estoque, normalizar_nome, normalizar_unidade
from app.models.chat import ChatErro, novo_id


Texto = Annotated[str, Field(min_length=1, max_length=500)]


class IngredienteReceita(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: Annotated[str, Field(min_length=1, max_length=100)]
    display: Texto
    quantity: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = None
    unit: Literal["un", "g", "kg", "ml", "l"] | None = None

    @field_validator("display", mode="before")
    @classmethod
    def rotulo_ingrediente(cls, valor, info):
        if valor is None or isinstance(valor, str) and not valor.strip():
            return info.data.get("name")
        return valor

    @field_validator("unit", mode="before")
    @classmethod
    def unidade_comparavel(cls, valor):
        if isinstance(valor, str):
            unidade = normalizar_unidade(valor)
            if unidade in UNIDADES:
                return unidade
        return None


class Receita(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: Annotated[str, Field(min_length=1, max_length=150)]
    category: Annotated[str, Field(min_length=1, max_length=80)]
    prep_minutes: Annotated[int, Field(ge=1, le=1440)] | None = None
    difficulty: Texto
    yield_: Texto = Field(alias="yield")
    description: Texto
    ingredients: Annotated[list[IngredienteReceita], Field(min_length=1, max_length=20)]
    steps: Annotated[list[Texto], Field(min_length=1, max_length=20)]


FORMATO = """
Para receitas, produza JSON no formato {"recipes":[...]} com a quantidade de opções solicitada.
Cada opção contém title, category, prep_minutes (inteiro ou null), difficulty, yield,
description, ingredients (lista de {name,display,quantity,unit}) e steps (lista de strings).
Use name para o nome básico e display para o ingrediente como aparece na receita.
Unidades aceitas: un, g, kg, ml e l. Use null para quantity e unit se não souber a medida.
Escreva frações como decimais em quantity, por exemplo 0.5. Depois do JSON, encerre a resposta.
Use uma frase curta em description e no máximo cinco passos curtos por opção.
Use português do Brasil. Não inclua Markdown.
"""
MARCADOR = re.compile(r"^\s*[*_`#]*\s*(TEXTO?|RECEITAS)(?=$|[\s:*_`])[*_`]*\s*:?[ \t]*", re.IGNORECASE)
LINHA_RECEITAS = re.compile(
    r"(?im)^[ \t]*[*_#]*[ \t]*RECEITAS\b[*_]*[ \t]*:?[ \t]*(?:\r?\n|(?=\{))"
)
OBJETO_RECEITAS = re.compile(r'\{\s*"recipes"\s*:', re.IGNORECASE)
FRACAO_QUANTIDADE = re.compile(r'("quantity"\s*:\s*)(\d{1,9})\s*/\s*([1-9]\d{0,8})(?=\s*[,}])')


def _prosa_transmissivel(texto):
    limite = re.search(r"[{`]", texto)
    if limite:
        texto = texto[:limite.start()]
    marcador = LINHA_RECEITAS.search(texto)
    if marcador:
        return texto[:marcador.start()]
    prefixo, quebra, ultima = texto.rpartition("\n")
    possivel_marcador = ultima.strip(" \t\r*_#:").upper()
    if "RECEITAS".startswith(possivel_marcador):
        return prefixo + quebra
    return texto


def _fluxo(transmitir, prompt, prazo, ativo):
    restante = prazo - time()
    if restante <= 0 or not ativo():
        return
    total = 0
    with closing(iter(transmitir(prompt, restante))) as partes:
        for parte in partes:
            if time() >= prazo or not ativo():
                return
            total += len(parte)
            if total > 65000:
                raise ValueError("Resposta maior que o permitido")
            yield parte


def _receitas(texto):
    texto = texto.strip()
    marcador = MARCADOR.match(texto)
    if marcador and marcador[1].upper() == "RECEITAS":
        texto = texto[marcador.end():].strip()
    if texto.startswith("```") and texto.endswith("```"):
        texto = texto.partition("\n")[2][:-3].strip()
    inicios = [0, *(m.start() for m in OBJETO_RECEITAS.finditer(texto) if m.start())]
    decodificador = json.JSONDecoder()
    ultimo_erro = None
    recuperadas = []
    for inicio in inicios:
        candidato = texto[inicio:].strip()
        reparado = re.sub(
            r'"([^"]+)"\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"\s*:',
            r'"\1":"\2","\3":', candidato,
        )
        reparado = FRACAO_QUANTIDADE.sub(
            lambda m: m[1] + str(int(m[2]) / int(m[3])), reparado,
        )
        for tentativa in dict.fromkeys((candidato, reparado)):
            try:
                dados, _ = decodificador.raw_decode(tentativa)
            except json.JSONDecodeError as falha:
                ultimo_erro = falha
                abertura = OBJETO_RECEITAS.match(tentativa)
                if abertura:
                    resto = tentativa[abertura.end():].lstrip()
                    if resto.startswith("["):
                        lote = []
                        resto = resto[1:].lstrip()
                        while resto.startswith("{") and len(lote) < 3:
                            try:
                                item, fim = decodificador.raw_decode(resto)
                            except json.JSONDecodeError:
                                break
                            try:
                                lote.append(Receita.model_validate(item))
                            except ValidationError:
                                pass
                            resto = resto[fim:].lstrip()
                            if not resto.startswith(","):
                                break
                            resto = resto[1:].lstrip()
                        if len(lote) > len(recuperadas):
                            recuperadas = lote
                continue
            if isinstance(dados, dict) and isinstance(dados.get("recipes"), list):
                validas = []
                for item in dados["recipes"][:3]:
                    try:
                        validas.append(Receita.model_validate(item))
                    except ValidationError:
                        continue
                return validas
    if recuperadas:
        return recuperadas
    raise ultimo_erro or ValueError("Formato de receita inválido")


def _separar_exclusoes(regras):
    obrigatorias, flexiveis = set(), set()
    for item in regras:
        exclusao = item.get("ingrediente_excluido") or exclusao_reconhecida(item["texto"])
        if item["prioridade"] == "obrigatoria":
            obrigatorias.add(exclusao)
        elif exclusao and item["categoria"] in {"restricao", "nao_gosta"}:
            flexiveis.add(exclusao)
    return obrigatorias, flexiveis - obrigatorias


def _cards(receitas, regras, estoque, comparado_em, transmitir, prazo, ativo, prompt, origem=None, diaria=False):
    obrigatorias, flexiveis = _separar_exclusoes(regras)
    aceitas = {}
    bloqueios = set()

    def registrar(opcoes):
        for receita in opcoes:
            ingredientes = [
                i.display if re.search(r"\b" + re.escape(normalizar_nome(i.name)) + r"\b", normalizar_nome(i.display))
                else f"{i.name} {i.display}"
                for i in receita.ingredients
            ]
            rejeitados = {
                ingrediente for ingrediente in ingredientes
                if any(verificar_exclusao(exclusao, [ingrediente]) != "compativel" for exclusao in obrigatorias)
            }
            if any(verificar_exclusao(exclusao, receita.steps, em_preparo=True) == "conflito"
                   for exclusao in obrigatorias):
                rejeitados.add("Ingrediente incompatível usado no modo de preparo")
            if rejeitados:
                bloqueios.update(rejeitados)
                continue
            conflitos = sum(
                verificar_exclusao(exclusao, ingredientes) == "conflito"
                or verificar_exclusao(exclusao, receita.steps, em_preparo=True) == "conflito"
                for exclusao in flexiveis
            )
            nome = normalizar_nome(receita.title)
            if nome not in aceitas or conflitos < aceitas[nome][0]:
                aceitas[nome] = (conflitos, receita)

    registrar(receitas)
    for _ in range(1 if diaria else 4):
        preferidas = [r.title for conflitos, r in aceitas.values() if not conflitos]
        if len(preferidas) >= 3 or not ativo() or time() >= prazo:
            break
        pedido = (
            prompt + ("\nGere uma única receita diferente para completar os cards." if not diaria
                      else f"\nGere {3 - len(preferidas)} opções distintas para completar as sugestões.")
            + " Respeite todas as exclusões obrigatórias e evite ingredientes das restrições flexíveis."
            + ("\nIngredientes reprovados por conflito ou composição indefinida. Substitua ou decomponha: "
               + json.dumps(sorted(bloqueios), ensure_ascii=False) if bloqueios else "")
            + "\nEvite repetir: " + json.dumps(preferidas, ensure_ascii=False)
            + '\nResposta desta vez: somente o objeto JSON com a chave "recipes", sem explicação ou convite.'
        )
        try:
            substitutas = "".join(_fluxo(transmitir, pedido, prazo, ativo))
            registrar(_receitas(substitutas))
        except Exception as falha:
            if not aceitas and not isinstance(falha, ValueError):
                raise
            logging.getLogger(__name__).warning("Falha ao pedir receitas substitutas: %s", type(falha).__name__)
    if not ativo() or time() >= prazo:
        return None
    if not diaria and len(aceitas) < 3:
        raise ChatErro("insufficient_recipes", "Não consegui validar três pratos para este pedido. Tente novamente ou ajuste o pedido.", 422)
    cards = []
    escolhidas = sorted(aceitas.values(), key=lambda item: item[0])[:3]
    for _, receita in escolhidas:
        card = receita.model_dump(by_alias=True)
        card.update({
            "recipe_id": origem or novo_id(),
            "version_id": novo_id(),
            "image_ref": "/static/img/200.jpg" if diaria else "/static/img/food-placeholder.jpg",
            "pantry": None,
        })
        if estoque is not None:
            ingredientes = [
                {"nome": item.name, "quantidade": item.quantity, "unidade": item.unit, "display": item.display}
                for item in receita.ingredients
            ]
            card["pantry"] = {"compared_at": comparado_em, **comparar_estoque(ingredientes, estoque)}
        cards.append(card)
        if len(cards) == 3:
            break
    if not cards:
        raise ChatErro("no_compatible_recipes", "Nenhuma receita pôde ser verificada com as restrições.", 422)
    aviso = "Algumas opções ficaram de fora nas verificações de requisitos." if len(cards) < 3 else None
    if any(conflitos for conflitos, _ in escolhidas):
        aviso = "Algumas opções contêm ingredientes de restrições flexíveis. Confira os ingredientes de cada card."
    return {"type": "recipes", "receitas": cards, "aviso": aviso}


def _contexto(regras, estoque):
    obrigatorias, flexiveis = _separar_exclusoes(regras)
    return json.dumps({
        "condicoes_obrigatorias": [r["texto"] for r in regras if r["prioridade"] == "obrigatoria"],
        "preferencias_flexiveis": [
            {"categoria": r["categoria"], "observacao": r["texto"]}
            for r in regras if r["prioridade"] == "flexivel"
        ],
        "estoque": None if estoque is None else [
            item for item in estoque
            if all(verificar_exclusao(exclusao, [item["nome"]]) != "conflito" for exclusao in obrigatorias | flexiveis)
        ],
    }, ensure_ascii=False)


def _origem(texto, historico):
    pedido = normalizar_nome(texto)
    ultimos = next((m["resultado"]["receitas"] for m in reversed(historico)
                    if m["resultado"] and m["resultado"]["type"] == "recipes"), [])
    for ordinal, indice in (("primeira", 0), ("segunda", 1), ("terceira", 2)):
        if re.search(rf"\b({ordinal}|receita {indice + 1})\b", pedido) and len(ultimos) > indice:
            return ultimos[indice]
    if not re.search(r"\b(adapt\w*|ajust\w*|modifi\w*|substitu\w*|adicion\w*|inclu\w*|tirar|retir\w*|troc\w*|remov\w*|acrescent\w*)\b", pedido):
        return None
    return next((r for r in ultimos if normalizar_nome(r["title"]) in pedido), ultimos[0] if ultimos else None)


CONVITE_RECEITA = "Quer que eu crie uma receita sobre esse assunto?"
PERGUNTA_CARDS = "O que você achou dessas opções?"
PERGUNTA_CONVITE = re.compile(
    r"\b(?:quer|gostaria|deseja|posso)\b[^?]*\b(?:crie|criar|gere|gerar|prepare|preparar|"
    r"monte|montar|sugira|sugerir)\b[^?]*\breceitas?\b[^?]*\?$"
)


def _pediu_receita(texto, historico, base):
    pedido = normalizar_nome(texto).strip(" .!?")
    pedido = re.sub(r"^(?:(?:por favor|oi|ola)[,.!]?\s+)+", "", pedido)
    if re.match(r"^(?:eu )?nao\s+(?:quero|preciso|gere|crie|mostre|mande|passe|sugira)\b", pedido):
        return False
    if re.match(
        r"^(?:(?:\d+|tres)\s+)?(?:receitas?(?:\s+(?:de|com|para|simples|rapidas?|faceis)\b|$)|"
        r"(?:ideias?|sugestoes?) (?:de pratos?|(?:de|para)(?: o| um)? (?:almoco|jantar))\b)", pedido,
    ):
        return True
    if re.match(r"^(?:me )?(?:de|da)\s+(?:(?:uma|tres|\d+)\s+)?receitas?\b", pedido):
        return True
    if re.search(
        r"\b(?:mostre|mostrar|repita|repetir|ver|rever)\b[^.!?]*\breceitas?\s+(?:anterior(?:es)?|"
        r"que voce (?:ja )?mostrou)\b", pedido,
    ):
        return False
    if re.search(
        r"\b(?:quero|queria|gostaria|preciso|sugira|sugerir|gere|gerar|crie|criar|mostre|mostrar|"
        r"mande|mandar|passe|passar|recomende|recomendar|monte|montar|faca|fazer|faz|ensine)\b[^.!?]*"
        r"\b(?:receitas?|pratos?|ideias? para (?:almoco|jantar))\b",
        pedido,
    ) and not re.match(
        r"^(?:como|qual|quais|por que|porque|quanto|quando|o que|(?:eu )?posso)\b|"
        r"^(?:(?:eu )?(?:quero|queria|gostaria de|preciso))\s+(?:saber|entender|confirmar)\b", pedido,
    ):
        return True
    if re.match(
        r"^(?:(?:voce )?pode\s+)?(?:adapte|adaptar|ajuste|ajustar|modifique|modificar|substitua|"
        r"adicione|inclua|retire|troque|remova|acrescente)\b", pedido,
    ) and (base or re.search(r"\b(receita|prato|opcao)\b", pedido)):
        return True
    if re.fullmatch(r"(?:sim|gere|crie|pode(?: ser| gerar| criar| fazer)?|claro|quero|por favor)(?:,? por favor)?", pedido):
        anterior = next((m["resultado"] for m in reversed(historico) if m["resultado"]), None)
        if anterior:
            if re.match(r"^(?:gere|crie|pode gerar|pode criar)\b", pedido):
                return True
            convite = anterior.get("convite") or anterior.get("text", "")
            return bool(PERGUNTA_CONVITE.search(normalizar_nome(convite).strip()))
    return False


def _texto_com_convite(texto):
    texto = texto.strip()
    if not PERGUNTA_CONVITE.search(normalizar_nome(texto)):
        texto = "\n\n".join(filter(None, (texto, CONVITE_RECEITA)))
    return {"type": "text", "text": texto}


def responder(tentativa, regras, estoque, transmitir, prazo, ativo, *, transmitir_json=None):
    historico = [{"pedido": m["texto"], "resposta": m["resultado"]} for m in tentativa["historico"][-8:]]
    base = _origem(tentativa["texto"], tentativa["historico"])
    pediu_receita = _pediu_receita(tentativa["texto"], tentativa["historico"], base)
    contexto_referencia = ""
    if base:
        contexto_referencia = (
            "\nReceita referenciada. Use-a como contexto para responder em texto a dúvidas sobre o prato. "
            "Somente se a pessoa pedir para alterar a receita, adapte este prato em três variações próximas. "
            "Mantenha sua identidade, ingrediente principal e técnica, salvo quando o pedido exigir mudá-los.\n"
            + json.dumps({campo: base[campo] for campo in ("title", "description", "ingredients", "steps")}, ensure_ascii=False)
        )
    orientacao_restricoes = ""
    if any(r["prioridade"] == "obrigatoria" for r in regras):
        orientacao_restricoes = (
            "\nPara que a exclusão obrigatória possa ser verificada, use ingredientes de composição conhecida. "
            "Não use caldo pronto, cubo de caldo, molho pronto, misturas ou tempero pronto, nem liste "
            "nomes genéricos como 'caldo de galinha' ou 'temperos'. Em vez disso, liste água, ervas e "
            "os demais ingredientes individuais usados no preparo."
        )
    prompt = (
        "Você é V.Chef, assistente de receitas, substituições e técnicas de cozinha. "
        "Para dúvidas culinárias, responda com TEXTO, uma quebra de linha e uma explicação curta e direta. "
        "Perguntas sobre tempo, técnica ou se uma substituição funciona continuam sendo dúvidas quando citam um prato. "
        "Quando a pessoa só pedir para rever uma receita anterior, indique qual card do histórico deve abrir. "
        "Exemplo: 'Posso trocar o limão da segunda opção?' pede uma orientação em texto. "
        "Em TEXTO, encerre com uma única pergunta convidando a pessoa a criar uma receita ligada ao assunto. "
        "Por exemplo: 'Quer que eu crie uma receita que use essa técnica?'. "
        "Para pedidos explícitos de receita, ideias de pratos ou adaptações, escreva RECEITAS, uma quebra de linha e o JSON. "
        "Em respostas com receitas, dispense perguntas finais. "
        "Liste apenas ingredientes individuais. Se o prato tiver molho, caldo ou tempero preparado na receita, "
        "liste todos os componentes separadamente em ingredients e descreva a mistura em steps. "
        "Por exemplo, escreva leite, farinha e manteiga como itens; coloque 'molho branco' apenas no título ou preparo. "
        "Exemplo: 'Troque o limão da segunda opção' pede uma adaptação em cards. "
        "Para pedidos fora de culinária, use TEXTO com uma orientação breve. "
        "Use o histórico para resolver referências como 'segunda receita' ou 'gere'. "
        "Em pedidos curtos de confirmação, mantenha o prato, ingrediente ou assunto da última solicitação ou do convite aceito. "
        "Siga as observações atuais acima das sugestões anteriores e do estoque. "
        "Exclusões obrigatórias são condições de todas as opções. Restrições flexíveis e alimentos indesejados "
        "devem ser evitados quando houver alternativa. Prefira substituir o ingrediente a sugerir uma quantidade menor. "
        "Use gostos e preferências culinárias para decidir temperos e preparo.\n"
        + FORMATO + "\nContexto: " + _contexto(regras, estoque)
        + "\nHistórico: " + json.dumps(historico, ensure_ascii=False)
        + contexto_referencia
        + "\nPedido: " + json.dumps(tentativa["texto"], ensure_ascii=False)
        + orientacao_restricoes
    )
    if pediu_receita:
        transmitir = transmitir_json or transmitir
        prompt += "\nInclua as mudanças e os ingredientes pedidos, respeitando as observações."
        inicial = (
            prompt + '\nEntregue três receitas distintas agora em um objeto JSON com a chave "recipes". '
            "Diferencie as opções pelo tempero ou pela finalização e reflita essa diferença em cada título. "
            "Preserve o prato e a técnica solicitados nas três opções."
        )
        bruto = "".join(_fluxo(transmitir, inicial, prazo, ativo)).strip()
        if not ativo() or time() >= prazo:
            return
        explicacao = ""
        try:
            receitas = _receitas(bruto)
        except ValueError:
            receitas = []
        if receitas and (objeto := OBJETO_RECEITAS.search(bruto)):
            explicacao = _prosa_transmissivel(bruto[:objeto.start()]).strip()
            marcador = MARCADOR.match(explicacao)
            if marcador and marcador[1].upper() in {"TEXT", "TEXTO"}:
                explicacao = explicacao[marcador.end():].strip()
            if len(explicacao) > 350 or PERGUNTA_CONVITE.search(normalizar_nome(explicacao)):
                explicacao = ""
        resultado = _cards(
            receitas, regras, estoque, tentativa["comparado_em"], transmitir, prazo, ativo, prompt,
            origem=base["recipe_id"] if base else None,
        )
        if resultado is not None:
            if explicacao:
                yield {"type": "text_delta", "text": explicacao}
            avisos = [texto for texto in (explicacao, resultado["aviso"]) if texto]
            resultado["aviso"] = "\n\n".join(avisos) or None
            resultado["convite"] = PERGUNTA_CARDS
            yield {"type": "resultado", "result": resultado}
        return
    prompt += "\nEste pedido deve receber apenas orientação em TEXTO, sem cards e sem JSON."
    pendente, canal, trechos, resposta_bruta = "", None, [], []
    texto_emitido = 0
    with closing(_fluxo(transmitir, prompt, prazo, ativo)) as partes:
        for parte in partes:
            resposta_bruta.append(parte)
            if canal is None:
                pendente += parte
                marcador = MARCADOR.match(pendente)
                if marcador and marcador.end() < len(pendente):
                    canal = marcador[1].upper()
                    if canal == "TEXT":
                        canal = "TEXTO"
                    parte = pendente[marcador.end():].lstrip("\r\n")
                elif pendente.lstrip().startswith(("{", "```json")):
                    canal, parte = "RECEITAS", pendente
                elif re.search(r'"recipes"\s*:|\{"?recipes', pendente, re.IGNORECASE):
                    canal, parte = "RECEITAS", pendente
                elif len(pendente) > 96:
                    canal, parte = "TEXTO", pendente
                else:
                    continue
            if parte:
                trechos.append(parte)
                if canal == "TEXTO":
                    prosa = _prosa_transmissivel("".join(trechos))
                    if len(prosa) > texto_emitido:
                        yield {"type": "text_delta", "text": prosa[texto_emitido:]}
                        texto_emitido = len(prosa)
    if not ativo() or time() >= prazo:
        return
    resposta_completa = "".join(resposta_bruta).strip()
    marcador_receitas = LINHA_RECEITAS.search(resposta_completa)
    objeto_receitas = OBJETO_RECEITAS.search(resposta_completa)
    marcador_texto = MARCADOR.match(resposta_completa)
    corpo_texto = (resposta_completa[marcador_texto.end():] if marcador_texto
                   and marcador_texto[1].upper() in {"TEXT", "TEXTO"} else resposta_completa)
    prosa = (_prosa_transmissivel(corpo_texto) if objeto_receitas or marcador_receitas
             or canal == "RECEITAS" else corpo_texto).strip()
    if not prosa and (objeto_receitas or marcador_receitas or canal == "RECEITAS"):
        alternativa = "".join(_fluxo(
            transmitir, prompt + "\nReformule em uma frase de texto simples, sem receita.", prazo, ativo,
        )).strip()
        marcador = MARCADOR.match(alternativa)
        if marcador and marcador[1].upper() in {"TEXT", "TEXTO"}:
            alternativa = alternativa[marcador.end():]
        prosa = _prosa_transmissivel(alternativa).strip()
    if ativo() and time() < prazo:
        if not texto_emitido and prosa:
            yield {"type": "text_delta", "text": prosa}
        yield {"type": "resultado", "result": _texto_com_convite(prosa)}


def gerar_sugestoes(regras, estoque, transmitir, prazo):
    prompt = (
        "Gere sugestões do dia: uma clássica, uma vegetariana ou vegana e uma sem lactose e sem glúten. "
        "Adapte as categorias às restrições cadastradas e use os itens da despensa quando possível. "
        "Devolva apenas JSON.\n" + FORMATO + "\nContexto: " + _contexto(regras, estoque)
    )
    ativo = lambda: time() < prazo
    corpo = "".join(_fluxo(transmitir, prompt, prazo, ativo))
    comparado_em = datetime.now(timezone.utc).isoformat()
    return _cards(_receitas(corpo), regras, None, comparado_em, transmitir, prazo, ativo, prompt, diaria=True)
