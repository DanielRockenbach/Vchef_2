from base64 import b64decode
import json

import httpx


MODELO = "@cf/black-forest-labs/flux-1-schnell"
LIMITE = 4 * 1024 * 1024


def gerar_imagem(conta, token, receita):
    ingredientes = ", ".join(item["name"] for item in receita["ingredients"])
    prompt = (
        "Realistic editorial food photograph of the finished dish, plated and ready to serve. "
        "Natural light, close-up, no people, no text or watermark. "
        f"Dish: {receita['title']}. Ingredients: {ingredientes[:1200]}."
    )
    url = f"https://api.cloudflare.com/client/v4/accounts/{conta}/ai/run/{MODELO}"
    with httpx.stream("POST", url, headers={"Authorization": f"Bearer {token}"},
                      json={"prompt": prompt, "steps": 4}, timeout=25) as resposta:
        resposta.raise_for_status()
        corpo = bytearray()
        for trecho in resposta.iter_bytes():
            corpo.extend(trecho)
            if len(corpo) > LIMITE * 2:
                raise ValueError("Imagem maior que o limite.")
    dados = json.loads(corpo)
    resultado = dados.get("result") if isinstance(dados, dict) else None
    codificada = resultado.get("image") if isinstance(resultado, dict) else None
    if not isinstance(codificada, str) or not dados.get("success"):
        raise ValueError("Resposta de imagem inválida.")
    imagem = b64decode(codificada, validate=True)
    if len(imagem) <= LIMITE:
        if imagem.startswith(b"\xff\xd8\xff") and imagem.endswith(b"\xff\xd9"):
            return imagem, "image/jpeg"
        if imagem.startswith(b"\x89PNG\r\n\x1a\n") and imagem.endswith(b"IEND\xaeB\x60\x82"):
            return imagem, "image/png"
    raise ValueError("Formato de imagem inválido.")
