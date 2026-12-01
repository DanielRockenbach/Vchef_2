"""Sondagem manual de integração. Use python -m app.ai.verificar_provedores."""

import json
from time import perf_counter

from google import genai
from google.genai import types
from openai import OpenAI
from pydantic import BaseModel

from app.config import configuracao_local


class ReceitaDeTeste(BaseModel):
    titulo: str
    ingredientes: list[str]
    passos: list[str]


PERGUNTA = "Em duas frases curtas, explique como saltear legumes."
RECEITA = (
    "Retorne somente um objeto JSON para uma receita simples com arroz. "
    "Campos: titulo (texto), ingredientes e passos (listas de textos)."
)


def verificar(nome, transmitir, gerar_receita):
    passou = True
    try:
        inicio = perf_counter()
        primeiro = None
        trechos = 0
        for trecho in transmitir():
            if trecho and trecho.strip():
                if primeiro is None:
                    primeiro = perf_counter() - inicio
                trechos += 1
        if trechos < 2:
            raise ValueError("Resposta sem múltiplos trechos de texto")
        print(f"{nome} | texto: {trechos} trechos; primeiro em {primeiro:.2f}s")
    except Exception as erro:
        print(f"{nome} | texto: falhou ({type(erro).__name__})")
        passou = False

    try:
        inicio = perf_counter()
        receita = ReceitaDeTeste.model_validate(json.loads(gerar_receita() or ""))
        if not receita.titulo.strip() or not receita.ingredientes or not receita.passos:
            raise ValueError("Receita incompleta")
        print(f"{nome} | receita: JSON válido em {perf_counter() - inicio:.2f}s")
    except ValueError:
        print(f"{nome} | receita: formato inválido ou incompleto")
        passou = False
    except Exception as erro:
        print(f"{nome} | receita: falhou ({type(erro).__name__})")
        passou = False

    return passou


def verificar_gemini(config):
    chave = config["GEMINI_API_KEY"]
    modelo = config["GEMINI_MODEL"]
    if not chave:
        print("Gemini | pendente: GEMINI_API_KEY ausente")
        return False

    with genai.Client(api_key=chave, http_options=types.HttpOptions(timeout=30000)) as client:
        def transmitir():
            for parte in client.models.generate_content_stream(model=modelo, contents=PERGUNTA):
                yield parte.text

        def gerar_receita():
            return client.models.generate_content(
                model=modelo,
                contents=RECEITA,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            ).text

        return verificar(f"Gemini ({modelo})", transmitir, gerar_receita)


def verificar_nvidia(config):
    chave = config["NVIDIA_API_KEY"]
    modelo = config["NVIDIA_MODEL"]
    if not chave:
        print("NVIDIA | pendente: NVIDIA_API_KEY ausente")
        return False

    with OpenAI(
        api_key=chave,
        base_url="https://integrate.api.nvidia.com/v1",
        timeout=30,
        max_retries=0,
    ) as client:
        def transmitir():
            with client.chat.completions.create(
                model=modelo,
                messages=[{"role": "user", "content": PERGUNTA}],
                max_tokens=1024,
                stream=True,
            ) as resposta:
                for parte in resposta:
                    if parte.choices:
                        yield parte.choices[0].delta.content

        def gerar_receita():
            resposta = client.chat.completions.create(
                model=modelo,
                messages=[{"role": "user", "content": RECEITA}],
                max_tokens=1024,
            )
            return resposta.choices[0].message.content

        return verificar(f"NVIDIA ({modelo})", transmitir, gerar_receita)


def main():
    config = configuracao_local()
    gemini = verificar_gemini(config)
    nvidia = verificar_nvidia(config)
    return 0 if gemini and nvidia else 1


if __name__ == "__main__":
    raise SystemExit(main())
