import json
import re
from time import time
from uuid import uuid4

import httpx
from flask import Blueprint, Response, current_app, jsonify, url_for
from flask_login import current_user, login_required

from app.ai.imagem_receita import gerar_imagem
from app.controllers.auth_controller import erro
from app.models.conexao import db


imagem_receita_bp = Blueprint("imagem_receita", __name__, url_prefix="/api/receitas/versoes")


def credenciais():
    conta = current_app.config["CLOUDFLARE_ACCOUNT_ID"]
    token = current_app.config["CLOUDFLARE_API_TOKEN"]
    return (conta, token) if re.fullmatch(r"[0-9a-fA-F]{32}", conta or "") and token else None


def consultar(id_versao, *, arquivo=False):
    colunas = "i.imagem, i.mime" if arquivo else "v.dados, i.imagem IS NOT NULL"
    return db.get_conexao().execute(f"""
        SELECT {colunas}
        FROM versao_receita v LEFT JOIN imagem_receita i ON i.id_versao = v.id
        WHERE v.id = ? AND v.id_usuario = ?
    """, (id_versao, current_user.id)).fetchone()


def estado(id_versao, pronta):
    resposta = jsonify(
        habilitada=credenciais() is not None,
        url=url_for(".arquivo", id_versao=id_versao) if pronta else None,
    )
    resposta.headers["Cache-Control"] = "no-store"
    return resposta


@imagem_receita_bp.get("/<id_versao>/imagem")
@login_required
def status(id_versao):
    versao = consultar(id_versao)
    if versao is None:
        return erro("version_not_found", "Versão de receita indisponível.", 404)
    return estado(id_versao, versao[1])


@imagem_receita_bp.get("/<id_versao>/imagem/arquivo")
@login_required
def arquivo(id_versao):
    versao = consultar(id_versao, arquivo=True)
    if not versao or versao[0] is None:
        return erro("image_not_found", "Imagem indisponível.", 404)
    return Response(versao[0], mimetype=versao[1], headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
    })


@imagem_receita_bp.post("/<id_versao>/imagem")
@login_required
def gerar(id_versao):
    versao = consultar(id_versao)
    if versao is None:
        return erro("version_not_found", "Versão de receita indisponível.", 404)
    if versao[1]:
        return estado(id_versao, True)
    acesso = credenciais()
    if acesso is None:
        return erro("image_unavailable", "Geração de imagens indisponível.", 503)

    conexao = db.get_conexao()
    reserva = uuid4().hex
    agora = time()
    with conexao:
        reservada = conexao.execute("""
            INSERT INTO imagem_receita (id_versao, reserva, expira_em) VALUES (?, ?, ?)
            ON CONFLICT(id_versao) DO UPDATE SET reserva = excluded.reserva, expira_em = excluded.expira_em
            WHERE imagem_receita.imagem IS NULL AND imagem_receita.expira_em <= ?
        """, (id_versao, reserva, agora + 120, agora)).rowcount
    if not reservada:
        if consultar(id_versao)[1]:
            return estado(id_versao, True)
        return erro("image_pending", "A geração já está em andamento ou aguarda uma nova tentativa.", 409)

    try:
        imagem, mime = gerar_imagem(*acesso, json.loads(versao[0]))
        with conexao:
            gravada = conexao.execute("""
                UPDATE imagem_receita SET imagem = ?, mime = ?, reserva = NULL
                WHERE id_versao = ? AND reserva = ?
            """, (imagem, mime, id_versao, reserva)).rowcount
    except (httpx.HTTPError, ValueError) as falha:
        current_app.logger.warning("Falha na imagem da receita: %s", type(falha).__name__)
        with conexao:
            conexao.execute("""
                UPDATE imagem_receita SET reserva = NULL, expira_em = ?
                WHERE id_versao = ? AND reserva = ?
            """, (time() + 300, id_versao, reserva))
        return erro("image_failed", "A geração falhou. A imagem padrão será mantida.", 502)
    finally:
        with conexao:
            conexao.execute("DELETE FROM imagem_receita WHERE id_versao = ? AND reserva = ?",
                            (id_versao, reserva))
    if not gravada:
        return erro("image_pending", "A imagem está sendo atualizada. Tente novamente em instantes.", 409)
    return estado(id_versao, True)
