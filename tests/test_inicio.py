from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import time
from unittest import TestCase
from unittest.mock import patch

import httpx

from app import create_app
from app.chat_service import Receita, _pediu_receita, _receitas, responder
from app.condicoes import exclusao_reconhecida, verificar_exclusao
from app.controllers.chat_controller import Pedido
from app.estoque import comparar_estoque
from app.models.conexao import db
from app.models import chat
from werkzeug.security import generate_password_hash


def resposta_controlada(prompt, _timeout):
    if "Pergunta de técnica" in prompt:
        yield "TE"
        yield "XTO\nUse fogo "
        yield "alto e mexa."
        return
    receitas = [{
        "title": prato, "category": categoria, "prep_minutes": 25, "difficulty": "fácil",
        "yield": "2 porções", "description": "Arroz refogado.",
        "ingredients": [{"name": "arroz", "quantity": 300, "unit": "g", "display": "300 g de arroz"}],
        "steps": ["Refogue o arroz."],
    } for prato, categoria in [
        ("Arroz clássico", "Clássica"), ("Arroz com legumes", "Vegetariana"),
        ("Arroz com ervas", "Sem lactose e sem glúten"),
    ]]
    if "\nPedido:" in prompt and "Resposta desta vez" not in prompt:
        yield "RECEITAS\n"
    yield json.dumps({"recipes": receitas}, ensure_ascii=False)


class InicioTest(TestCase):
    def setUp(self):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        dist = Path(pasta.name) / "dist"
        dist.mkdir()
        (dist / "index.html").write_text('<div id="root"></div>', encoding="utf-8")
        self.config = {
            "TESTING": True,
            "DATABASE": Path(pasta.name) / "vchef.db",
            "FRONTEND_DIST": dist,
            "SECRET_KEY": "test-only-key",
            "DEMO_MODE": True,
            "DEMO_EMAIL": "demo@vchef.test",
            "DEMO_PASSWORD": " senha de teste ",
            "AI_PROVIDER": "gemini",
            "GEMINI_API_KEY": None,
        }

    def entrar(self, client, email=None, senha=None):
        csrf = client.get("/api/auth/csrf").json["csrf_token"]
        resposta = client.post(
            "/api/auth/login",
            json={"email": email or self.config["DEMO_EMAIL"], "senha": senha or self.config["DEMO_PASSWORD"]},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(resposta.status_code, 200)
        return {"X-CSRF-Token": resposta.json["csrf_token"]}

    def test_sessao_permanece_valida_apos_reinicio_com_o_mesmo_banco(self):
        config = {**self.config, "SECRET_KEY": None}
        client = create_app(config).test_client()
        self.entrar(client)
        nome_cookie = client.application.config["SESSION_COOKIE_NAME"]
        cookie = client.get_cookie(nome_cookie)
        reiniciado = create_app(config).test_client()
        reiniciado.set_cookie(nome_cookie, cookie.value)
        self.assertEqual(reiniciado.get("/api/me").status_code, 200)
        outro = create_app({**config, "DATABASE": Path(config["DATABASE"]).with_name("outro.db")})
        self.assertNotEqual(outro.config["SESSION_COOKIE_NAME"], nome_cookie)

    def test_exclusoes_reconhecem_grupos_e_derivados(self):
        for texto, ingrediente in (
            ("Sem glúten", "Farinha de trigo"),
            ("Intolerância à lactose", "Queijo parmesão"),
            ("Alergia a frutos do mar", "Camarões"),
            ("Evitar soja", "Tofu"),
        ):
            with self.subTest(texto=texto):
                exclusao = exclusao_reconhecida(texto)
                self.assertIsNotNone(exclusao)
                self.assertEqual(verificar_exclusao(exclusao, [ingrediente]), "conflito")
        self.assertEqual(verificar_exclusao("lactose", ["Leite sem lactose"]), "compativel")
        self.assertEqual(verificar_exclusao("leite", ["Cozinhe sem leite."], em_preparo=True), "compativel")
        self.assertEqual(verificar_exclusao("leite", ["Cozinhe sem leite. Depois adicione leite."], em_preparo=True), "conflito")

    def test_telas_abrem_sem_chave_e_chat_informa_indisponibilidade(self):
        client = create_app(self.config).test_client()

        for url in ("/", "/login", "/despensa", "/conversas/teste", "/configuracoes", "/analise-nutricional", "/static/img/food-placeholder.jpg"):
            with self.subTest(url=url):
                with client.get(url) as resposta:
                    self.assertEqual(resposta.status_code, 200)

        self.assertEqual(client.get("/api/despensa").status_code, 401)
        self.assertEqual(client.get("/legado/preferencias").status_code, 401)
        self.assertEqual(client.get("/api/inexistente").json["error"]["code"], "not_found")
        headers = self.entrar(client)
        with client.get("/legado/preferencias") as resposta:
            self.assertEqual(resposta.status_code, 302)
            self.assertEqual(resposta.headers["Location"], "/observacoes")
        self.assertEqual(client.get("/legado").headers["Location"], "/chat")
        self.assertEqual(client.get("/static/js/home.js").status_code, 404)
        self.assertEqual(client.post("/mensagem", json={}, headers=headers).status_code, 404)
        resposta = client.post("/api/mensagens", buffered=True, headers=headers, json={
            "text": "Sugira uma receita", "client_request_id": "sem-chave",
        })
        self.assertEqual(json.loads(resposta.text.splitlines()[-1])["error"]["code"], "provider_unavailable")

    def test_reiniciar_preserva_itens_e_isola_o_banco_configurado(self):
        client = create_app(self.config).test_client()
        headers = self.entrar(client)
        self.assertEqual(client.get("/api/despensa").json, [])

        resposta = client.post("/api/despensa", json={
            "nome": "Arroz",
            "categoria": "Grãos",
            "unidade": "g",
            "quantidade": 200,
        }, headers=headers)
        self.assertEqual(resposta.status_code, 201)

        reiniciado = create_app(self.config).test_client()
        self.entrar(reiniciado)
        itens = reiniciado.get("/api/despensa").json
        self.assertEqual([(item["nome"], item["quantidade"]) for item in itens], [("Arroz", 200)])

        outro_banco = self.config["DATABASE"].with_name("outro.db")
        outro_client = create_app({**self.config, "DATABASE": outro_banco}).test_client()
        self.entrar(outro_client)
        self.assertEqual(outro_client.get("/api/despensa").json, [])

    def test_preenchimento_login_csrf_edicao_logout_e_identificador_estavel(self):
        app = create_app(self.config)
        client = app.test_client()
        self.assertEqual(client.get("/api/me").status_code, 401)
        demo = client.get("/api/demo/login")
        self.assertEqual(demo.json, {"email": self.config["DEMO_EMAIL"], "senha": self.config["DEMO_PASSWORD"]})
        self.assertEqual(demo.headers["Cache-Control"], "no-store")
        self.assertEqual(client.get("/api/demo/login", headers={"X-Forwarded-For": "192.0.2.5"}).status_code, 404)
        self.assertEqual(client.get("/api/demo/login", base_url="http://demo.example").status_code, 404)
        self.assertEqual(client.get("/api/demo/login", environ_overrides={"REMOTE_ADDR": "192.0.2.5"}).status_code, 404)
        self.assertEqual(client.post("/api/auth/login", json=demo.json).status_code, 403)
        token_anonimo = client.get("/api/auth/csrf").json["csrf_token"]
        tentativa = client.post(
            "/api/auth/login",
            json={**demo.json, "senha": "incorreta"},
            headers={"X-CSRF-Token": token_anonimo},
        )
        self.assertEqual(tentativa.status_code, 401)
        headers = self.entrar(client)
        self.assertNotEqual(headers["X-CSRF-Token"], token_anonimo)
        id_original = client.get("/api/me").json["id"]
        atualizacao = {"nome": "Chef de teste", "email": "novo@vchef.test", "tema": "escuro"}
        self.assertEqual(client.patch("/api/me", json=atualizacao).status_code, 403)
        self.assertEqual(client.patch("/api/me", json=atualizacao, headers=headers).json, {"id": id_original, **atualizacao})
        self.assertEqual(client.post("/api/auth/logout", headers=headers).status_code, 204)
        self.assertEqual(client.get("/api/me").status_code, 401)

        reiniciado = create_app(self.config).test_client()
        self.assertEqual(reiniciado.get("/api/demo/login").json["email"], atualizacao["email"])
        self.entrar(reiniciado, email=atualizacao["email"])
        self.assertEqual(reiniciado.get("/api/me").json, {"id": id_original, **atualizacao})

        sem_demo = create_app({**self.config, "DEMO_MODE": False}).test_client()
        self.assertEqual(sem_demo.get("/api/demo/login").status_code, 404)
        csrf = sem_demo.get("/api/auth/csrf").json["csrf_token"]
        self.assertEqual(sem_demo.post(
            "/api/auth/login",
            json={"email": atualizacao["email"], "senha": self.config["DEMO_PASSWORD"]},
            headers={"X-CSRF-Token": csrf},
        ).status_code, 401)

    def test_despensa_de_outra_conta_fica_isolada(self):
        app = create_app(self.config)
        with app.app_context():
            conexao = db.get_conexao()
            with conexao:
                conexao.execute("INSERT INTO usuario (nome, email, senha_hash) VALUES (?, ?, ?)", (
                    "Outra conta", "outra@vchef.test", generate_password_hash("outra-senha"),
                ))
        demo = app.test_client()
        outra = app.test_client()
        headers_demo = self.entrar(demo)
        headers_outra = self.entrar(outra, "outra@vchef.test", "outra-senha")
        demo.post("/api/despensa", json={
            "nome": "Arroz", "categoria": "Grãos", "unidade": "g", "quantidade": 200,
        }, headers=headers_demo)
        item = demo.get("/api/despensa").json[0]
        self.assertEqual(outra.get("/api/despensa").json, [])
        resultado = outra.post(f"/api/despensa/{item['id']}/aumentar", headers=headers_outra)
        self.assertEqual(resultado.status_code, 404)
        self.assertEqual(demo.get("/api/despensa").json[0]["quantidade"], 200)

    def test_painel_e_despensa_compartilham_o_estoque(self):
        client = create_app(self.config).test_client()
        headers = self.entrar(client)
        endpoint = "/api/despensa"
        primeiro = client.post(endpoint, headers=headers, json={"nome": "Feijão", "quantidade": .2, "unidade": "kg"})
        self.assertEqual(primeiro.status_code, 201)
        self.assertEqual(primeiro.json["categoria"], "Outros")
        segundo = client.post(endpoint, headers=headers, json={"nome": " FEIJAO ", "quantidade": 300, "unidade": "g"})
        self.assertEqual(segundo.json["id"], primeiro.json["id"])
        self.assertEqual(segundo.json["quantidade"], .5)

        conflito = client.post(endpoint, headers=headers, json={"nome": "Feijão", "quantidade": 1, "unidade": "l"})
        self.assertEqual(conflito.status_code, 409)
        for quantidade in (0, -1, True, "2"):
            resultado = client.post(endpoint, headers=headers, json={"nome": "Feijão", "quantidade": quantidade, "unidade": "kg"})
            self.assertEqual(resultado.status_code, 422)

        item = f"{endpoint}/{primeiro.json['id']}"
        self.assertEqual(client.patch(item, headers=headers, json={"ajuste": -1}).status_code, 409)
        editado = client.patch(item, headers=headers, json={
            "nome": "Feijão preto", "unidade": "g", "quantidade": 500, "categoria": "Grãos",
        })
        self.assertEqual(editado.json["categoria"], "Grãos")
        ajuste = client.patch(item, headers=headers, json={"ajuste": -1})
        self.assertEqual(ajuste.json["quantidade"], 499)
        self.assertEqual(client.delete(item, headers=headers).status_code, 204)
        self.assertEqual(client.get(endpoint).json, [])

    def test_observacoes_sao_atomicas_e_rejeitam_revisao_antiga(self):
        client = create_app(self.config).test_client()
        headers = self.entrar(client)
        endpoint = "/api/observacoes"
        self.assertEqual(client.get(endpoint).json, {"observacoes": [], "versao_obrigatorias": 0})
        obrigatoria = {"texto": "Sem cebola", "categoria": "restricao", "prioridade": "obrigatoria"}
        flexivel = {"texto": "Prato leve", "categoria": "preferencia", "prioridade": "flexivel"}
        estado = client.put(endpoint, headers=headers, json={"versao_obrigatorias": 0, "observacoes": [obrigatoria, flexivel]})
        self.assertEqual(estado.status_code, 200)
        self.assertEqual(estado.json["versao_obrigatorias"], 1)
        self.assertEqual(estado.json["observacoes"][0]["ingrediente_excluido"], "cebola")

        invalido = client.put(endpoint, headers=headers, json={"versao_obrigatorias": 1, "observacoes": [
            obrigatoria, {**flexivel, "prioridade": "obrigatoria"},
        ]})
        self.assertEqual(invalido.status_code, 422)
        self.assertEqual(client.get(endpoint).json, estado.json)
        atualizado = client.put(endpoint, headers=headers, json={"versao_obrigatorias": 1, "observacoes": [
            obrigatoria, {**flexivel, "texto": "Prato fácil"},
        ]})
        self.assertEqual(atualizado.json["versao_obrigatorias"], 2)
        obsoleto = client.put(endpoint, headers=headers, json={"versao_obrigatorias": 1, "observacoes": []})
        self.assertEqual(obsoleto.status_code, 409)
        self.assertEqual(client.get(endpoint).json, atualizado.json)
        self.assertEqual(
            client.put(endpoint, headers=headers, json={"versao_obrigatorias": 2, "observacoes": []}).json["versao_obrigatorias"], 3
        )

    def test_comparar_estoque_e_verificar_condicoes(self):
        disponiveis = [
            {"nome": "Arroz", "unidade": "kg", "quantidade": .2},
            {"nome": "Óleo", "unidade": "un", "quantidade": 1},
        ]
        receita = [
            {"nome": "arroz", "unidade": "g", "quantidade": 300},
            {"nome": "óleo", "unidade": "ml", "quantidade": 10},
        ]
        self.assertEqual(comparar_estoque(receita, disponiveis), {
            "missing": [{"nome": "arroz", "unidade": "g", "quantidade": 100}],
            "needs_review": [receita[1]],
        })
        self.assertEqual(verificar_exclusao("cebola", ["Arroz", "Cenoura"]), "compativel")
        self.assertEqual(verificar_exclusao("cebola", ["Cebolas picadas"]), "conflito")
        self.assertEqual(verificar_exclusao("cebola", ["Molho pronto"]), "inconclusivo")

    def test_respostas_sem_marcador_e_unidades_nao_comparaveis(self):
        def texto_curto(_prompt, _timeout):
            yield "Use fogo "
            yield "alto e mexa."

        eventos = list(responder(
            {"texto": "Como saltear?", "historico": []}, [], None,
            texto_curto, time() + 5, lambda: True,
        ))
        self.assertEqual(eventos[0]["type"], "text_delta")
        self.assertEqual(eventos[-1]["result"], {
            "type": "text", "text": "Use fogo alto e mexa.\n\nQuer que eu crie uma receita sobre esse assunto?",
        })

        bruto = json.loads("".join(resposta_controlada("Sugestões", 5)))["recipes"][0]
        bruto["ingredients"][0].update(quantity=2, unit="xícaras", display="2 xícaras de arroz")
        receita = Receita.model_validate(bruto)
        self.assertIsNone(receita.ingredients[0].unit)
        self.assertEqual(receita.ingredients[0].display, "2 xícaras de arroz")

        malformada = '''
        PEIXE {"recipes":[{"title":"Peixe grelhado","category":"Prato principal",
        "prep_minutes":20,"difficulty":"Fácil","yield":"2 porções",
        "description":"Peixe simples.","ingredients":[
        {"name":"tilápia","display","tilápia","quantity":300,"unit":"g"}
        ],"steps":["Grelhe o peixe."]}]}
        '''
        receitas = _receitas(malformada)
        self.assertEqual(receitas[0].title, "Peixe grelhado")
        self.assertEqual(receitas[0].ingredients[0].display, "tilápia")

        com_fracao = malformada.replace('"quantity":300', '"quantity":1 / 2')
        com_fracao += "Quer outra receita sobre este tópico?"
        self.assertEqual(_receitas(com_fracao)[0].ingredients[0].quantity, 0.5)

        lote = json.loads("".join(resposta_controlada("Sugestões", 5)))
        lote["recipes"][0]["ingredients"][0]["display"] = None
        lote["recipes"][1]["steps"] = []
        validas = _receitas(json.dumps(lote))
        self.assertEqual(len(validas), 2)
        self.assertEqual(validas[0].ingredients[0].display, "arroz")
        truncado = '{"recipes":[' + json.dumps(lote["recipes"][0]) + ', {"title":'
        self.assertEqual(_receitas(truncado)[0].title, validas[0].title)

    def test_duvida_sobre_segunda_opcao_pode_ser_respondida_em_texto(self):
        receitas = json.loads("".join(resposta_controlada("Sugestões", 5)))["recipes"]
        for indice, receita in enumerate(receitas):
            receita["recipe_id"] = str(indice)
        pergunta = "Posso fazer a segunda opção sem panela de pressão?"
        resposta = "Sim. Use uma panela comum com tampa."

        def provedor(prompt, _timeout):
            referencia = prompt.split("Receita referenciada.", 1)[1].split("\nPedido:", 1)[0]
            self.assertIn("responder em texto a dúvidas", referencia)
            self.assertIn(receitas[1]["title"], referencia)
            self.assertNotIn(receitas[0]["title"], referencia)
            yield "TEXTO\n" + resposta

        tentativa = {"texto": pergunta, "historico": [{
            "texto": "Sugira receitas de arroz", "resultado": {"type": "recipes", "receitas": receitas},
        }]}
        eventos = list(responder(tentativa, [], None, provedor, time() + 5, lambda: True))
        self.assertEqual(eventos[-1]["result"], {
            "type": "text", "text": resposta + "\n\nQuer que eu crie uma receita sobre esse assunto?",
        })

    def test_resposta_mista_preserva_explicacao_e_renderiza_receitas(self):
        explicacao = (
            "Você pode adicionar abacaxi se gostar do sabor agridoce. "
            "Ele combina bem com queijos e molhos defumados. "
            "Se quiser testar uma pizza com essa combinação, aqui vai uma opção."
        )
        receitas = json.loads("".join(resposta_controlada("Sugestões", 5)))["recipes"]

        def resposta_mista(_prompt, _timeout):
            yield explicacao
            yield "\n\nRE"
            yield "CEITAS\n"
            for receita in receitas:
                receita.update(recipe_id="placeholder", version_id="placeholder")
            yield json.dumps({"recipes": receitas}, ensure_ascii=False)

        tentativa = {
            "texto": "Crie três receitas de pizza com abacaxi.",
            "historico": [],
            "comparado_em": "2026-11-26T00:00:00+00:00",
        }
        eventos = list(responder(
            tentativa, [], None,
            resposta_mista, time() + 5, lambda: True,
        ))
        resultado = eventos[-1]["result"]
        self.assertEqual(resultado["type"], "recipes")
        self.assertEqual(resultado["aviso"], explicacao)
        self.assertEqual(resultado["convite"], "O que você achou dessas opções?")
        self.assertEqual(len(resultado["receitas"]), 3)
        self.assertEqual("".join(e["text"] for e in eventos if e["type"] == "text_delta").strip(), explicacao)
        self.assertTrue(all(r["version_id"] != "placeholder" for r in resultado["receitas"]))
        for pergunta in ("Podemos adicionar abacaxi?", "Quero saber qual receita combina com abacaxi?"):
            with self.subTest(pergunta=pergunta):
                eventos = list(responder(
                    {**tentativa, "texto": pergunta}, [], None, resposta_mista, time() + 5, lambda: True,
                ))
                resultado = eventos[-1]["result"]
                self.assertEqual(resultado["type"], "text")
                self.assertIn("Quer que eu crie uma receita", resultado["text"])
                self.assertNotIn('"recipes"', resultado["text"])

    def test_imagem_sob_demanda_falha_e_reutiliza_versao_persistida(self):
        config = {**self.config, "CHAT_PROVIDER": resposta_controlada,
                  "CLOUDFLARE_ACCOUNT_ID": "a" * 32, "CLOUDFLARE_API_TOKEN": "teste"}
        client = create_app(config).test_client()
        headers = self.entrar(client)
        primeira, segunda, _ = client.get("/api/sugestoes-do-dia").json["receitas"]
        rota = f"/api/receitas/versoes/{primeira['version_id']}/imagem"
        outra_rota = f"/api/receitas/versoes/{segunda['version_id']}/imagem"
        imagem = b"\xff\xd8\xffimagem de teste\xff\xd9"
        requisicao = httpx.Request("POST", "https://api.cloudflare.com")
        falha = httpx.Response(429, request=requisicao)
        sucesso = httpx.Response(200, request=requisicao, json={
            "success": True, "result": {"image": b64encode(imagem).decode("ascii")},
        })
        with patch("app.ai.imagem_receita.httpx.stream",
                   side_effect=[nullcontext(falha), nullcontext(sucesso)]) as gerar:
            self.assertEqual(client.get(rota).json, {"habilitada": True, "url": None})
            gerar.assert_not_called()
            self.assertEqual(client.post(rota, headers=headers).status_code, 502)
            self.assertIsNone(client.get(rota).json["url"])
            self.assertEqual(client.get(rota + "/arquivo").status_code, 404)
            self.assertEqual(client.post(rota).status_code, 403)
            self.assertEqual(client.post(rota, headers=headers).status_code, 409)
            gerar.assert_called_once()
            with patch("app.controllers.imagem_receita_controller.time", return_value=time() + 301):
                pronta = client.post(rota, headers=headers).json
            self.assertEqual(client.post(rota, headers=headers).json, pronta)
            self.assertEqual(gerar.call_count, 2)
            self.assertIn(primeira["title"], gerar.call_args.kwargs["json"]["prompt"])
            self.assertIsNone(client.get(outra_rota).json["url"])
        reiniciado = create_app({**config, "CLOUDFLARE_API_TOKEN": ""}).test_client()
        self.assertEqual(reiniciado.get(pronta["url"]).status_code, 401)
        self.entrar(reiniciado)
        self.assertEqual(reiniciado.get(rota).json, {"habilitada": False, "url": pronta["url"]})
        self.assertEqual(reiniciado.get(pronta["url"]).data, imagem)

    def test_resposta_curta_com_json_cercado_emite_texto_sem_json_e_cards(self):
        receitas = json.loads("".join(resposta_controlada("Sugestões", 5)))["recipes"]
        explicacao = "Claro! Aqui vão três opções."

        def provedor(_prompt, _timeout):
            yield "TEXTO\n"
            yield explicacao
            yield "\n```j"
            yield "son\n" + json.dumps({"recipes": receitas}, ensure_ascii=False)
            yield "\n```"

        eventos = list(responder(
            {"texto": "Pode ser!", "historico": [{
                "texto": "Que fruta combina com queijo?",
                "resultado": {"type": "text", "text": "Abacaxi. Quer que eu crie uma receita sobre esse assunto?"},
            }], "comparado_em": "2026-11-26T00:00:00+00:00"},
            [], None, provedor, time() + 5, lambda: True,
        ))
        self.assertEqual("".join(e["text"] for e in eventos if e["type"] == "text_delta").strip(), explicacao)
        resultado = eventos[-1]["result"]
        self.assertEqual(resultado["type"], "recipes")
        self.assertEqual(resultado["aviso"], explicacao)
        self.assertEqual(len(resultado["receitas"]), 3)

    def test_pedido_confirmado_rejeita_receitas_em_prosa_e_prioriza_observacoes(self):
        observacoes = [
            {"texto": "Sem cebola", "prioridade": "obrigatoria", "categoria": "restricao"},
            {"texto": "Intolerância à lactose", "prioridade": "flexivel", "categoria": "restricao"},
        ]
        estoque = [{"nome": "leite", "quantidade": 200, "unidade": "ml"}]
        historico = [{"texto": "Cogumelo combina com arroz?", "resultado": {
            "type": "text", "text": "Combina. Quer que eu crie uma receita com cogumelos?",
        }}]
        receitas = json.loads("".join(resposta_controlada("Sugestões", 5)))["recipes"]
        for pedido in ("gere", "gere uma receita desses pratos com cogumelos"):
            with self.subTest(pedido=pedido):
                chamadas = []

                def provedor(prompt, _timeout):
                    chamadas.append(prompt)
                    contexto = json.loads(prompt.split("\nContexto: ", 1)[1].split("\nHistórico:", 1)[0])
                    self.assertEqual(contexto["estoque"], [])
                    self.assertEqual(contexto["condicoes_obrigatorias"], ["Sem cebola"])
                    self.assertEqual(contexto["preferencias_flexiveis"][0]["observacao"], "Intolerância à lactose")
                    if len(chamadas) == 1:
                        yield "TEXT\nReceita em prosa que não pode aparecer no chat."
                    elif len(chamadas) == 2:
                        opcoes = json.loads(json.dumps(receitas))
                        opcoes[0]["ingredients"][0].update(name="cebola", display="cebola picada")
                        opcoes[1]["ingredients"][0].update(name="leite", display="leite integral")
                        yield json.dumps({"recipes": opcoes})
                    else:
                        self.assertIn("cebola picada", prompt)
                        yield json.dumps({"recipes": receitas})

                eventos = list(responder(
                    {"texto": pedido, "historico": historico, "comparado_em": "2026-11-26T00:00:00+00:00"},
                    observacoes, estoque, provedor, time() + 5, lambda: True,
                ))
                self.assertEqual([e["type"] for e in eventos], ["resultado"])
                resultado = eventos[0]["result"]
                self.assertEqual(resultado["type"], "recipes")
                self.assertEqual(len(resultado["receitas"]), 3)
                self.assertTrue(all(r["ingredients"][0]["name"] == "arroz" for r in resultado["receitas"]))

    def test_restricao_obrigatoria_tambem_rejeita_ingrediente_nos_passos(self):
        lote = json.loads("".join(resposta_controlada("Sugestões", 5)))
        calls = []

        def provedor(_prompt, _tempo):
            calls.append(True)
            if len(calls) == 1:
                receita = {**lote["recipes"][0], "steps": ["Adicione leite no preparo."]}
                yield json.dumps({"recipes": [receita, *lote["recipes"][1:]]})
            else:
                yield json.dumps({"recipes": [lote["recipes"][0]]})

        eventos = list(responder(
            {"texto": "Gere receitas de arroz", "historico": [], "comparado_em": "teste"},
            [{"texto": "Sem leite", "prioridade": "obrigatoria", "categoria": "restricao"}],
            None, provedor, time() + 5, lambda: True,
        ))
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(eventos[-1]["result"]["receitas"]), 3)
        self.assertTrue(all("leite" not in " ".join(card["steps"]) for card in eventos[-1]["result"]["receitas"]))

    def test_distingue_gerar_e_rever_receita(self):
        self.assertTrue(_pediu_receita("Ideias para jantar", [], None))
        self.assertFalse(_pediu_receita("Pode me mostrar a receita anterior?", [], None))

    def test_paginacao_de_conversas_e_mensagens(self):
        app = create_app(self.config)
        client = app.test_client()
        self.entrar(client)
        usuario = client.get("/api/me").json["id"]
        with app.app_context():
            conexao = db.get_conexao()
            with conexao:
                conexao.executemany("INSERT INTO conversa VALUES (?, ?, ?, 0, ?)", [
                    (f"pagina-{i}", usuario, f"Conversa {i}", i) for i in range(53)
                ])
                conexao.executemany("INSERT INTO mensagem_chat (id_conversa, texto) VALUES ('pagina-52', ?)", [
                    (str(i),) for i in range(53)
                ])
        self.assertEqual(len(client.get("/api/conversas").json), 50)
        self.assertEqual(len(client.get("/api/conversas?deslocamento=50").json), 3)
        recente = client.get("/api/conversas/pagina-52").json
        self.assertTrue(recente["mais_antigas"])
        self.assertEqual(len(recente["mensagens"]), 50)
        antigas = client.get(f"/api/conversas/pagina-52?antes={recente['mensagens'][0]['id']}").json
        self.assertFalse(antigas["mais_antigas"])
        self.assertEqual([m["texto"] for m in antigas["mensagens"]], ["0", "1", "2"])

    def test_limita_corpo_e_tentativas_de_login(self):
        client = create_app(self.config).test_client()
        headers = {"X-CSRF-Token": client.get("/api/auth/csrf").json["csrf_token"]}
        rota = "/api/auth/login"
        with patch("app.controllers.auth_controller.time", return_value=301):
            self.assertEqual(client.post(rota, headers=headers, json={"email": "x" * 270000}).status_code, 413)
            dados = {"email": self.config["DEMO_EMAIL"], "senha": "incorreta"}
            for _ in range(20):
                self.assertEqual(client.post(rota, headers=headers, json=dados).status_code, 401)
            resposta = client.post(rota, headers=headers, json=dados)
            self.assertEqual(resposta.status_code, 429)
            self.assertEqual(resposta.headers["Retry-After"], "299")

    def test_chat_persiste_fluxo_contexto_e_retrato_da_despensa(self):
        prompts = []

        def provedor(prompt, timeout):
            prompts.append(prompt)
            yield from resposta_controlada(prompt, timeout)

        client = create_app({**self.config, "CHAT_PROVIDER": provedor}).test_client()
        headers = self.entrar(client)
        self.assertEqual(client.get("/api/conversas").json, [])
        self.assertEqual(client.post("/api/mensagens", headers=headers, json={
            "client_request_id": "vazio", "text": " ",
        }).status_code, 422)
        estoque = {"nome": "Arroz", "quantidade": .2, "unidade": "kg"}
        client.post("/api/despensa", headers=headers, json=estoque)
        pedido = {"client_request_id": "pedido-1", "text": "Sugira receitas de arroz", "use_pantry": True}
        response = client.post("/api/mensagens", headers=headers, json=pedido, buffered=True)
        eventos = [json.loads(linha) for linha in response.text.splitlines()]
        self.assertEqual(response.mimetype, "application/x-ndjson")
        self.assertEqual([e["type"] for e in eventos], ["started", "completed"])
        id_conversa = eventos[0]["conversation_id"]
        endpoint = f"/api/conversas/{id_conversa}"
        self.assertEqual(client.get("/api/conversas").json, [{"id": id_conversa, "titulo": pedido["text"]}])
        originais = eventos[-1]["result"]["receitas"]
        self.assertEqual(originais[0]["pantry"]["missing"], [{"nome": "arroz", "quantidade": 100, "unidade": "g"}])
        client.post("/api/despensa", headers=headers, json=estoque)

        replay = client.post("/api/mensagens", headers=headers, json=pedido).json
        self.assertEqual(replay["status"], "completed")
        self.assertEqual(replay["message_id"], eventos[0]["message_id"])
        divergente = client.post("/api/mensagens", headers=headers, json={**pedido, "text": "Gere uma receita de peixe"})
        self.assertEqual(divergente.status_code, 409)
        self.assertEqual(len(client.get(endpoint).json["mensagens"]), 1)
        nova = client.post("/api/mensagens", headers=headers, buffered=True, json={
            "client_request_id": "pedido-2", "conversation_id": id_conversa, "text": "Adapte a segunda receita",
        })
        adaptadas = json.loads(nova.text.splitlines()[-1])["result"]["receitas"]
        self.assertIn("Arroz com legumes", prompts[-1])
        self.assertEqual(adaptadas[0]["recipe_id"], originais[1]["recipe_id"])
        self.assertNotEqual(adaptadas[0]["version_id"], originais[1]["version_id"])
        self.assertEqual(adaptadas[0]["pantry"]["missing"], [])
        self.assertEqual(client.get(endpoint).json["mensagens"][0]["resultado"]["receitas"], originais)

        fluxo = client.post("/api/mensagens", headers=headers, buffered=True, json={
            "client_request_id": "pedido-3", "conversation_id": id_conversa, "text": "Pergunta de técnica",
        })
        texto = [json.loads(linha) for linha in fluxo.text.splitlines()]
        self.assertEqual([e["type"] for e in texto], ["started", "text_delta", "text_delta", "completed"])
        self.assertEqual(texto[-1]["result"]["text"], "Use fogo alto e mexa.\n\nQuer que eu crie uma receita sobre esse assunto?")
        self.assertEqual(client.patch(endpoint, headers=headers, json={"titulo": "Meu arroz", "use_pantry": False}).status_code, 200)
        self.assertEqual(client.get(endpoint).json["titulo"], "Meu arroz")
        self.assertFalse(client.get(endpoint).json["use_pantry"])
        self.assertEqual(client.delete(endpoint, headers=headers).status_code, 204)
        self.assertEqual(client.get(endpoint).status_code, 404)

    def test_sugestoes_sao_reutilizadas_e_invalidam_com_nova_regra(self):
        chamadas = []

        def provedor(prompt, timeout):
            chamadas.append(prompt)
            yield from resposta_controlada(prompt, timeout)

        client = create_app({**self.config, "CHAT_PROVIDER": provedor}).test_client()
        headers = self.entrar(client)
        sugestoes = client.get("/api/sugestoes-do-dia").json
        self.assertEqual(len(sugestoes["receitas"]), 3)
        self.assertEqual(client.get("/api/sugestoes-do-dia").json, sugestoes)
        self.assertEqual(len(chamadas), 1)
        client.put("/api/observacoes", headers=headers, json={"versao_obrigatorias": 0, "observacoes": [
            {"texto": "Sem cebola", "categoria": "restricao", "prioridade": "obrigatoria"},
        ]})
        novas = client.get("/api/sugestoes-do-dia").json
        self.assertNotEqual(novas["receitas"][0]["version_id"], sugestoes["receitas"][0]["version_id"])
        self.assertIn("Sem cebola", chamadas[-1])
        client.put("/api/observacoes", headers=headers, json={"versao_obrigatorias": 1, "observacoes": [
            {"texto": "Sem cebola", "categoria": "restricao", "prioridade": "obrigatoria"},
            {"texto": "Prefiro pratos rápidos", "categoria": "preferencia", "prioridade": "flexivel"},
        ]})
        self.assertNotEqual(client.get("/api/sugestoes-do-dia").json["receitas"][0]["version_id"], novas["receitas"][0]["version_id"])
        self.assertIn("Prefiro pratos rápidos", chamadas[-1])
        self.assertEqual(client.get("/api/conversas").json, [])

    def test_cancelar_concorre_com_stream_e_retry_reaproveita_mensagem(self):
        entrou = Event()
        continuar = Event()

        def provedor(_prompt, _timeout):
            entrou.set()
            if not continuar.wait(8):
                raise TimeoutError()
            yield "TEXTO\nResultado após espera."

        app = create_app({**self.config, "CHAT_PROVIDER": provedor})
        controle = app.test_client()
        headers = self.entrar(controle)
        stream_iniciou = Event()
        inicio = {}

        def executar():
            cliente = app.test_client()
            h = self.entrar(cliente)
            with cliente.post("/api/mensagens", headers=h, json={"client_request_id": "a", "text": "Como refogar?"}) as resposta:
                partes = iter(resposta.response)
                inicio.update(json.loads(next(partes)))
                stream_iniciou.set()
                return [json.loads(linha) for linha in partes]

        with ThreadPoolExecutor(max_workers=1) as pool:
            fluxo = pool.submit(executar)
            try:
                self.assertTrue(stream_iniciou.wait(8))
                self.assertTrue(entrou.wait(8))
                geracao = inicio["generation_id"]
                controle_resposta = controle.post(f"/api/geracoes/{geracao}/cancelar", headers=headers)
                self.assertEqual(controle_resposta.json["status"], "cancelled")
            finally:
                continuar.set()
            self.assertEqual(fluxo.result(timeout=8)[-1]["type"], "cancelled")

        retry = controle.post("/api/mensagens", headers=headers, buffered=True, json={
            "client_request_id": "b", "conversation_id": inicio["conversation_id"], "retry_message_id": inicio["message_id"],
        })
        self.assertEqual(json.loads(retry.text.splitlines()[-1])["type"], "completed")
        conversa = controle.get(f"/api/conversas/{inicio['conversation_id']}").json
        self.assertEqual(len(conversa["mensagens"]), 1)
        self.assertEqual(conversa["mensagens"][0]["id"], inicio["message_id"])

    def test_reinicio_recupera_tentativa_orfa_sem_duplicar_pedido(self):
        app = create_app(self.config)
        cliente = app.test_client()
        self.entrar(cliente)
        usuario = cliente.get("/api/me").json["id"]
        dados = Pedido(client_request_id="orfa", text="Pedido antes do reinício")
        with app.app_context():
            ids, _ = chat.iniciar(usuario, dados, time() + 60)
        reiniciado = create_app(self.config).test_client()
        headers = self.entrar(reiniciado)
        replay = reiniciado.post("/api/mensagens", headers=headers, json={
            "client_request_id": "orfa", "text": dados.text,
        })
        self.assertEqual(replay.json, {**ids, "status": "interrupted"})
        conversa = reiniciado.get(f"/api/conversas/{ids['conversation_id']}").json
        self.assertEqual(len(conversa["mensagens"]), 1)
        self.assertIsNone(conversa["mensagens"][0]["resultado"])

    def test_sugestao_pendente_de_versao_antiga_nao_e_publicada(self):
        app = create_app(self.config)
        cliente = app.test_client()
        headers = self.entrar(cliente)
        usuario = cliente.get("/api/me").json["id"]
        dia = "2026-11-27"
        with app.app_context():
            antiga, _ = chat.reservar_sugestoes(usuario, dia, 0, time() + 60)
        cliente.put("/api/observacoes", headers=headers, json={"versao_obrigatorias": 0, "observacoes": [
            {"texto": "Sem cebola", "categoria": "restricao", "prioridade": "obrigatoria"},
        ]})
        with app.app_context():
            self.assertFalse(chat.publicar_sugestoes(usuario, dia, antiga, {"receitas": []}))
            nova, _ = chat.reservar_sugestoes(usuario, dia, 1, time() + 60)
            self.assertNotEqual(antiga, nova)

    def test_colecao_atualiza_uma_identidade_e_preserva_a_versao_apos_excluir_conversa(self):
        app = create_app({**self.config, "CHAT_PROVIDER": resposta_controlada})
        client = app.test_client()
        self.assertEqual(client.get("/api/receitas-salvas").status_code, 401)
        headers = self.entrar(client)
        endpoint = "/api/receitas-salvas"

        sugestao = client.get("/api/sugestoes-do-dia").json["receitas"][0]
        alvo_sugestao = f"{endpoint}/{sugestao['recipe_id']}"
        salva = client.put(alvo_sugestao, headers=headers, json={"version_id": sugestao["version_id"]})
        self.assertEqual(salva.status_code, 200)
        repetida = client.put(alvo_sugestao, headers=headers, json={"version_id": sugestao["version_id"]})
        self.assertEqual(salva.json["saved_at"], repetida.json["saved_at"])
        self.assertEqual(client.get("/api/sugestoes-do-dia").json["receitas"][0]["saved_version_id"], sugestao["version_id"])

        resposta = client.post("/api/mensagens", headers=headers, buffered=True, json={
            "client_request_id": "colecao-1", "text": "Sugira receitas de arroz",
        })
        eventos = [json.loads(linha) for linha in resposta.text.splitlines()]
        id_conversa = eventos[0]["conversation_id"]
        conversa = f"/api/conversas/{id_conversa}"
        original = eventos[-1]["result"]["receitas"][1]
        alvo = f"{endpoint}/{original['recipe_id']}"
        self.assertEqual(client.put(alvo, headers=headers, json={"version_id": original["version_id"]}).status_code, 200)
        self.assertEqual(client.put(alvo, headers=headers, json={"version_id": sugestao["version_id"]}).status_code, 404)

        adaptacao = client.post("/api/mensagens", headers=headers, buffered=True, json={
            "client_request_id": "colecao-2", "conversation_id": id_conversa, "text": "Adapte a segunda receita",
        })
        adaptadas = json.loads(adaptacao.text.splitlines()[-1])["result"]["receitas"]
        nova = adaptadas[0]
        self.assertEqual(nova["saved_version_id"], original["version_id"])
        self.assertEqual(client.put(alvo, headers=headers, json={"version_id": nova["version_id"]}).status_code, 200)
        historico = client.get(conversa).json["mensagens"]
        card_antigo = historico[0]["resultado"]["receitas"][1]
        self.assertEqual(card_antigo["version_id"], original["version_id"])
        self.assertEqual(card_antigo["saved_version_id"], nova["version_id"])
        self.assertTrue(all(r["saved_version_id"] == nova["version_id"] for r in historico[1]["resultado"]["receitas"]))
        self.assertEqual(client.delete(conversa, headers=headers).status_code, 204)

        reiniciado = create_app(self.config).test_client()
        novos_headers = self.entrar(reiniciado)
        colecao = {r["recipe_id"]: r for r in reiniciado.get(endpoint).json}
        self.assertEqual(len(colecao), 2)
        self.assertEqual(colecao[original["recipe_id"]]["version_id"], nova["version_id"])
        self.assertEqual(reiniciado.delete(alvo, headers=novos_headers).status_code, 204)
        self.assertEqual(reiniciado.delete(alvo, headers=novos_headers).status_code, 204)
        self.assertEqual(len(reiniciado.get(endpoint).json), 1)

    def test_colecao_filtra_ordena_e_isola_versoes_por_conta(self):
        app = create_app(self.config)
        client = app.test_client()
        headers = self.entrar(client)
        id_demo = client.get("/api/me").json["id"]
        with app.app_context():
            conexao = db.get_conexao()
            with conexao:
                conexao.execute("INSERT INTO usuario (nome, email, senha_hash) VALUES (?, ?, ?)", (
                    "Outra conta", "outra@vchef.test", generate_password_hash("outra-senha"),
                ))
                chat.guardar_versoes(conexao, id_demo, [
                    {"recipe_id": "a", "version_id": "v1", "title": "Pão clássico", "category": "Café", "prep_minutes": None},
                    {"recipe_id": "b", "version_id": "v2", "title": "Bolo de maçã", "category": "Café", "prep_minutes": 30},
                    {"recipe_id": "c", "version_id": "v3", "title": "Arroz", "category": "Almoço", "prep_minutes": 50},
                ])
        for id_receita, id_versao in [("a", "v1"), ("b", "v2"), ("c", "v3")]:
            self.assertEqual(client.put(f"/api/receitas-salvas/{id_receita}", headers=headers, json={"version_id": id_versao}).status_code, 200)

        def ids(params):
            return [r["recipe_id"] for r in client.get("/api/receitas-salvas", query_string=params).json]

        self.assertEqual(ids({"ordem": "tempo"}), ["b", "c", "a"])
        self.assertEqual(ids({"ordem": "nome"}), ["c", "b", "a"])
        self.assertEqual(ids({"ordem": "recentes"}), ["c", "b", "a"])
        self.assertEqual(ids({"busca": "PAO", "categoria": "cafe"}), ["a"])
        self.assertEqual(ids({"busca": "pão", "categoria": "Almoço"}), [])
        self.assertEqual(client.get("/api/receitas-salvas?ordem=inválida").status_code, 422)

        outra = app.test_client()
        outra_sessao = self.entrar(outra, "outra@vchef.test", "outra-senha")
        self.assertEqual(outra.get("/api/receitas-salvas").json, [])
        self.assertEqual(outra.put("/api/receitas-salvas/a", headers=outra_sessao, json={"version_id": "v1"}).status_code, 404)
        self.assertEqual(outra.delete("/api/receitas-salvas/a", headers=outra_sessao).status_code, 404)
        self.assertEqual(len(client.get("/api/receitas-salvas").json), 3)
