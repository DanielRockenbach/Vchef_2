from google import genai
from google.genai import types
from openai import OpenAI

from app.models.chat import ChatErro


def provedor(config, *, estruturado=False):
    if config.get("CHAT_PROVIDER") is not None:
        return config["CHAT_PROVIDER"]

    nome = config["AI_PROVIDER"]
    if nome == "gemini" and config["GEMINI_API_KEY"]:
        def transmitir(prompt, timeout):
            options = types.HttpOptions(timeout=max(1, int(timeout * 1000)))
            with genai.Client(api_key=config["GEMINI_API_KEY"], http_options=options) as client:
                for parte in client.models.generate_content_stream(model=config["GEMINI_MODEL"], contents=prompt):
                    if parte.text:
                        yield parte.text
        return transmitir

    if nome == "nvidia" and config["NVIDIA_API_KEY"]:
        def transmitir(prompt, timeout):
            with OpenAI(
                api_key=config["NVIDIA_API_KEY"], base_url="https://integrate.api.nvidia.com/v1",
                timeout=timeout, max_retries=0,
            ) as client:
                with client.chat.completions.create(
                    model=config["NVIDIA_MODEL"], messages=[{"role": "user", "content": prompt}],
                    max_tokens=4096, stream=True,
                    extra_body={"chat_template_kwargs": {"enable_thinking": False}},
                    **({"response_format": {"type": "json_object"}, "temperature": 0.2} if estruturado else {}),
                ) as resposta:
                    for parte in resposta:
                        if parte.choices and parte.choices[0].delta.content:
                            yield parte.choices[0].delta.content
        return transmitir

    raise ChatErro("provider_unavailable", "Configure uma chave do provedor de IA para gerar receitas.", 503)
