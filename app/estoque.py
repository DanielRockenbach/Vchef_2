from decimal import Decimal
from math import isfinite
import unicodedata


UNIDADES = {
    "un": ("contagem", 1),
    "g": ("massa", 1),
    "kg": ("massa", 1000),
    "ml": ("volume", 1),
    "l": ("volume", 1000),
}
APELIDOS = {"unidade": "un", "unidades": "un", "gramas": "g", "litros": "l"}


def normalizar_nome(nome):
    letras = unicodedata.normalize("NFKD", nome.casefold())
    return " ".join("".join(c for c in letras if not unicodedata.combining(c)).split())


def normalizar_unidade(unidade):
    chave = unidade.strip().lower()
    return APELIDOS.get(chave, chave)


def converter_quantidade(quantidade, origem, destino):
    origem = normalizar_unidade(origem)
    destino = normalizar_unidade(destino)
    if origem == destino and origem in UNIDADES:
        return Decimal(str(quantidade))
    if origem not in UNIDADES or destino not in UNIDADES:
        return None
    tipo, escala = UNIDADES[origem]
    outro_tipo, outra_escala = UNIDADES[destino]
    if tipo != outro_tipo:
        return None
    return Decimal(str(quantidade)) * escala / outra_escala


def comparar_estoque(ingredientes, itens):
    estoque = {}
    for item in itens:
        estoque.setdefault(normalizar_nome(item["nome"]), []).append(item)
    faltantes, conferir = [], []
    consumido = {}
    for ingrediente in ingredientes:
        nome = ingrediente["nome"]
        chave = normalizar_nome(nome)
        catalogados = estoque.get(chave, [])
        quantidade, unidade = ingrediente.get("quantidade"), ingrediente.get("unidade")
        unidade = normalizar_unidade(unidade) if isinstance(unidade, str) else None
        if quantidade is None or not isfinite(quantidade) or quantidade <= 0 or unidade not in UNIDADES:
            conferir.append(ingrediente)
            continue
        saldos = [converter_quantidade(item["quantidade"], item["unidade"], unidade) for item in catalogados]
        if any(saldo is None for saldo in saldos):
            conferir.append(ingrediente)
            continue
        tipo, escala = UNIDADES[unidade]
        chave_saldo = (chave, tipo)
        disponivel = max(Decimal(0), sum(saldos) - consumido.get(chave_saldo, 0) / Decimal(escala))
        solicitado = Decimal(str(quantidade))
        consumido[chave_saldo] = consumido.get(chave_saldo, 0) + min(solicitado, disponivel) * escala
        falta = solicitado - disponivel
        if falta > 0:
            faltantes.append({"nome": nome, "quantidade": float(falta), "unidade": unidade})
    return {"missing": faltantes, "needs_review": conferir}
