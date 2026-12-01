import ipaddress
import secrets
import sqlite3
from time import time
from typing import Annotated, Literal
from urllib.parse import urlsplit

from flask import Blueprint, current_app, jsonify, request, session
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from werkzeug.security import check_password_hash

from app.models.usuario import conta_demo, por_email, por_id, salvar_perfil
from app.models.chat import escrita


auth_bp = Blueprint("auth", __name__, url_prefix="/api")
login_manager = LoginManager()

Nome = Annotated[str, Field(min_length=1, max_length=100)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class Login(BaseModel):
    email: Email
    senha: Annotated[str, Field(min_length=1, max_length=256)]


class Perfil(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    nome: Nome | None = None
    email: Email | None = None
    tema: Literal["claro", "escuro"] | None = None


def erro(codigo, mensagem, status):
    return jsonify({"error": {"code": codigo, "message": mensagem}}), status


@login_manager.user_loader
def carregar_usuario(id_usuario):
    usuario = por_id(id_usuario)
    if usuario and usuario.conta_demo and not demonstracao_local():
        return None
    return usuario


@login_manager.unauthorized_handler
def sessao_necessaria():
    return erro("unauthenticated", "Entre para acessar esta área.", 401)


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def proteger_escrita():
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return None
    if not current_user.is_authenticated and request.endpoint not in {"auth.entrar", "auth.sair"}:
        return None
    fornecido = request.headers.get("X-CSRF-Token", "")
    esperado = session.get("csrf_token")
    if not esperado or not secrets.compare_digest(fornecido.encode(), esperado.encode()):
        return erro("invalid_csrf", "Recarregue a página e tente novamente.", 403)
    return None


@auth_bp.after_request
def sem_cache(resposta):
    resposta.headers["Cache-Control"] = "no-store"
    return resposta


@auth_bp.get("/auth/csrf")
def token():
    return jsonify({"csrf_token": csrf_token()})


def demonstracao_local():
    try:
        local = ipaddress.ip_address(request.remote_addr or "").is_loopback
        host = urlsplit(f"//{request.host}").hostname
    except ValueError:
        local, host = False, None
    encaminhado = any(
        chave.lower() == "forwarded" or chave.lower().startswith("x-forwarded-")
        for chave in request.headers.keys()
    )
    return current_app.config["DEMO_MODE"] and local and not encaminhado and host in {
        "localhost", "127.0.0.1", "::1",
    }


@auth_bp.get("/demo/login")
def dados_demo():
    if not demonstracao_local():
        return erro("not_found", "Recurso indisponível.", 404)
    usuario = conta_demo()
    if usuario is None:
        return erro("not_found", "Recurso indisponível.", 404)
    return jsonify({"email": usuario.email, "senha": current_app.config["DEMO_PASSWORD"]})


@auth_bp.post("/auth/login")
def entrar():
    try:
        dados = Login.model_validate(request.get_json(silent=True))
    except ValidationError:
        return erro("invalid_credentials", "Informe um e-mail e uma senha válidos.", 422)
    janela = int(time()) // 300
    origem = request.remote_addr or "desconhecida"
    with escrita() as conexao:
        conexao.execute("DELETE FROM tentativa_login WHERE janela < ?", (janela,))
        quantidade = conexao.execute("""
            INSERT INTO tentativa_login (origem, janela, quantidade) VALUES (?, ?, 1)
            ON CONFLICT(origem) DO UPDATE SET quantidade = tentativa_login.quantidade + 1
            RETURNING quantidade
        """, (origem, janela)).fetchone()[0]
    if quantidade > 20:
        resposta, status = erro("login_rate_limited", "Muitas tentativas. Aguarde antes de entrar novamente.", 429)
        resposta.headers["Retry-After"] = str(max(1, (janela + 1) * 300 - int(time())))
        return resposta, status
    usuario = por_email(dados.email)
    if (
        not usuario
        or (usuario.conta_demo and not demonstracao_local())
        or not check_password_hash(usuario.senha_hash, dados.senha)
    ):
        return erro("invalid_credentials", "E-mail ou senha incorretos.", 401)
    session.clear()
    login_user(usuario, remember=False)
    return jsonify({"perfil": usuario.perfil(), "csrf_token": csrf_token()})


@auth_bp.post("/auth/logout")
@login_required
def sair():
    logout_user()
    session.clear()
    return "", 204


@auth_bp.get("/me")
@login_required
def perfil():
    return jsonify(current_user.perfil())


@auth_bp.patch("/me")
@login_required
def atualizar_perfil():
    try:
        dados = Perfil.model_validate(request.get_json(silent=True)).model_dump(exclude_unset=True)
        if not dados or any(valor is None for valor in dados.values()):
            return erro("invalid_profile", "Preencha os campos que deseja alterar.", 422)
    except ValidationError:
        return erro("invalid_profile", "Confira o nome, o e-mail e o tema informados.", 422)
    try:
        return jsonify(salvar_perfil(current_user, dados))
    except sqlite3.IntegrityError:
        return erro("email_in_use", "Esse e-mail já está em uso.", 409)
