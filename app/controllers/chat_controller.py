from contextlib import closing
from datetime import datetime, timezone
import json
from time import time
from typing import Annotated
from zoneinfo import ZoneInfo

from flask import Blueprint, Response, current_app, jsonify, request, stream_with_context
from flask_login import current_user, login_required
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.ai.chat_provider import provedor
from app.chat_service import gerar_sugestoes, responder
from app.controllers.auth_controller import erro
from app.models import chat
from app.models.despensa import DespensaModel
from app.models.observacao_culinaria import listar_observacoes, snapshot
from app.models.receita_salva import incluir_marcacao, versoes_salvas


chat_bp = Blueprint("chat", __name__, url_prefix="/api")
Identificador = Annotated[str, Field(min_length=1, max_length=100)]


class Pedido(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    client_request_id: Identificador
    conversation_id: Identificador | None = None
    text: Annotated[str, Field(min_length=1, max_length=4000)] | None = None
    use_pantry: bool = False
    retry_message_id: Annotated[int, Field(gt=0, strict=True)] | None = None

    @model_validator(mode="after")
    def formato(self):
        if (self.text is None) == (self.retry_message_id is None):
            raise ValueError("Envie uma mensagem ou solicite nova tentativa")
        if self.retry_message_id and not self.conversation_id:
            raise ValueError("Informe a conversa da tentativa")
        return self


class ConversaPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    titulo: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    use_pantry: bool | None = None


@chat_bp.errorhandler(chat.ChatErro)
def erro_chat(falha):
    return erro(falha.codigo, str(falha), falha.status)


@chat_bp.get("/conversas")
@login_required
def conversas():
    limite = request.args.get("limite", 50, type=int)
    deslocamento = request.args.get("deslocamento", 0, type=int)
    if not 1 <= limite <= 100 or not 0 <= deslocamento <= 1_000_000:
        return erro("invalid_pagination", "Confira os parâmetros de paginação.", 422)
    return jsonify(chat.listar(current_user.id, limite, deslocamento))


@chat_bp.get("/conversas/<id_conversa>")
@login_required
def conversa(id_conversa):
    antes = request.args.get("antes", type=int)
    if "antes" in request.args and (antes is None or not 1 <= antes <= 2**63 - 1):
        return erro("invalid_pagination", "Confira o cursor da conversa.", 422)
    dados = chat.consultar(current_user.id, id_conversa, antes)
    salvas = versoes_salvas(current_user.id)
    for mensagem in dados["mensagens"]:
        mensagem["resultado"] = incluir_marcacao(mensagem["resultado"], salvas)
    return jsonify(dados)


@chat_bp.patch("/conversas/<id_conversa>")
@login_required
def editar_conversa(id_conversa):
    try:
        dados = ConversaPatch.model_validate(request.get_json(silent=True)).model_dump(exclude_unset=True)
        if not dados or any(valor is None for valor in dados.values()):
            raise ValueError()
    except ValueError:
        return erro("invalid_conversation", "Confira o título ou a opção de despensa.", 422)
    return jsonify(chat.alterar(current_user.id, id_conversa, dados))


@chat_bp.delete("/conversas/<id_conversa>")
@login_required
def apagar_conversa(id_conversa):
    chat.remover(current_user.id, id_conversa)
    return "", 204


@chat_bp.post("/geracoes/<id_geracao>/cancelar")
@login_required
def cancelar(id_geracao):
    return jsonify({"generation_id": id_geracao, "status": chat.transicao(current_user.id, id_geracao, "cancelled")})


def _linha(evento):
    return json.dumps(evento, ensure_ascii=False) + "\n"


@chat_bp.post("/mensagens")
@login_required
def enviar():
    try:
        dados = Pedido.model_validate(request.get_json(silent=True))
    except ValidationError:
        return erro("invalid_message", "Informe uma mensagem válida.", 422)

    id_usuario = current_user.id
    prazo = time() + current_app.config["CHAT_TIMEOUT"]
    ids, tentativa = chat.iniciar(id_usuario, dados, prazo)
    if tentativa is None:
        return jsonify(ids)

    tentativa["comparado_em"] = datetime.now(timezone.utc).isoformat()
    estoque = DespensaModel.listar() if tentativa["use_pantry"] else None
    regras = listar_observacoes()
    id_geracao = ids["generation_id"]

    def fluxo():
        def ativo():
            return chat.estado(id_usuario, id_geracao) in chat.ATIVOS

        try:
            yield _linha({"type": "started", **ids})
            status = chat.transicao(id_usuario, id_geracao, "streaming")
            if status not in chat.ATIVOS:
                yield _linha({"type": status, "generation_id": id_geracao})
                return
            transmitir = provedor(current_app.config)
            with closing(responder(
                tentativa, regras, estoque, transmitir, prazo, ativo,
                transmitir_json=provedor(current_app.config, estruturado=True),
            )) as eventos:
                for evento in eventos:
                    if evento["type"] == "text_delta":
                        yield _linha({**evento, "generation_id": id_geracao})
                        continue
                    resultado = evento["result"]
                    status = chat.transicao(id_usuario, id_geracao, "completed", resultado)
                    final = {"type": status, "generation_id": id_geracao}
                    if status == "completed":
                        final.update(
                            result=incluir_marcacao(resultado, versoes_salvas(id_usuario)),
                            assistant_message_id=id_geracao,
                        )
                    yield _linha(final)
                    return
            status = chat.transicao(id_usuario, id_geracao, "interrupted")
            yield _linha({"type": status, "generation_id": id_geracao})
        except Exception as falha:
            if isinstance(falha, chat.ChatErro):
                codigo, mensagem = falha.codigo, str(falha)
            else:
                current_app.logger.warning("Falha na geração %s: %s", id_geracao, type(falha).__name__)
                codigo, mensagem = "generation_failed", "Não foi possível concluir a resposta. Tente novamente."
            status = chat.transicao(id_usuario, id_geracao, "failed", erro=mensagem)
            yield _linha({"type": status, "generation_id": id_geracao, "error": {"code": codigo, "message": mensagem}})
        finally:
            if ativo():
                chat.transicao(id_usuario, id_geracao, "interrupted")

    return Response(
        stream_with_context(fluxo()), content_type="application/x-ndjson; charset=utf-8",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@chat_bp.get("/sugestoes-do-dia")
@login_required
def sugestoes():
    id_usuario = current_user.id
    dia = datetime.now(ZoneInfo(current_app.config["CHAT_TIMEZONE"])).date().isoformat()
    prazo = time() + current_app.config["CHAT_TIMEOUT"]
    contexto = snapshot()
    reserva, cache = chat.reservar_sugestoes(id_usuario, dia, contexto["versao_obrigatorias"], prazo)
    if cache is not None:
        return jsonify(incluir_marcacao(cache, versoes_salvas(id_usuario)))
    if reserva is None:
        return jsonify({"status": "pending"}), 202
    try:
        resultado = gerar_sugestoes(
            contexto["observacoes"], DespensaModel.listar(),
            provedor(current_app.config, estruturado=True), prazo,
        )
        if resultado is None:
            return erro("suggestions_unavailable", "As sugestões do dia não ficaram disponíveis a tempo.", 503)
        if not chat.publicar_sugestoes(id_usuario, dia, reserva, resultado):
            return jsonify({"status": "pending"}), 202
        return jsonify(incluir_marcacao(resultado, versoes_salvas(id_usuario)))
    except chat.ChatErro:
        raise
    except Exception as falha:
        current_app.logger.warning("Falha nas sugestões: %s", type(falha).__name__)
        return erro("suggestions_unavailable", "Não foi possível gerar as sugestões do dia.", 503)
    finally:
        chat.liberar_sugestoes(id_usuario, dia, reserva)
