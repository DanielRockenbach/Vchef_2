import re

from app.estoque import normalizar_nome


INGREDIENTES = {
    "cebola": ("cebola", "cebolas"),
    "alho": ("alho", "alhos"),
    "tomate": ("tomate", "tomates"),
    "cenoura": ("cenoura", "cenouras"),
    "amendoim": ("amendoim", "amendoins"),
    "ovo": ("ovo", "ovos"),
    "gluten": ("gluten", "trigo", "cevada", "centeio", "malte", "farinha de rosca", "seitan"),
    "lactose": ("lactose", "leite", "manteiga", "nata", "queijo", "queijos", "iogurte", "requeijao",
                "mucarela", "mussarela", "parmesao", "ricota", "creme de leite"),
    "leite": ("leite", "manteiga", "nata", "queijo", "queijos", "iogurte", "requeijao",
              "mucarela", "mussarela", "parmesao", "ricota", "caseina", "lactalbumina"),
    "frutos do mar": ("frutos do mar", "camarao", "camaroes", "lula", "polvo", "lagosta", "caranguejo",
                      "siri", "ostra", "ostras", "mexilhao", "marisco", "mariscos"),
    "soja": ("soja", "tofu", "shoyu", "misso"),
    "castanhas": ("castanhas?", "nozes?", "amendoas?", "avelas?", "pistaches?"),
}
COMPOSTOS = re.compile(r"\b(molhos?|caldos?|misturas?|temperos?|prontos?|industrializados?)\b")


def exclusao_reconhecida(texto):
    termo = re.sub(r"^(?:sem|evitar|nao como|alergia a|intolerancia a)\s+", "", normalizar_nome(texto))
    if termo in INGREDIENTES:
        return termo
    return next((nome for nome, termos in INGREDIENTES.items()
                 if any(re.fullmatch(alias, termo) for alias in termos)), None)


def verificar_exclusao(exclusao, ingredientes, *, em_preparo=False):
    if exclusao not in INGREDIENTES or not ingredientes:
        return "inconclusivo"
    termo = r"(?:" + "|".join(INGREDIENTES[exclusao]) + r")\b"
    padrao = re.compile(r"\b" + termo)
    inconclusivo = False
    for ingrediente in ingredientes:
        nome = normalizar_nome(ingrediente)
        # Remover expressões qualificadas antes de procurar outras ocorrências.
        analisado = nome
        if em_preparo:
            analisado = re.sub(r"\b(?:sem|nao (?:adicione|use|utilize))\s+(?:(?:o|a|os|as)\s+)?" + termo, "", analisado)
        if exclusao in {"leite", "lactose"}:
            analisado = re.sub(r"\bleite (?:vegetal|de (?:coco|aveia|soja|amendoas?|arroz))\b", "", analisado)
        if exclusao == "lactose":
            analisado = re.sub(
                r"\b(?:leite|queijo|creme de leite|iogurte|manteiga) (?:zero|sem) lactose\b",
                "", analisado,
            )
        if padrao.search(analisado):
            return "conflito"
        if not nome or COMPOSTOS.search(nome):
            inconclusivo = True
    return "inconclusivo" if inconclusivo else "compativel"
