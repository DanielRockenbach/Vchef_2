from typing import Annotated, Literal

from flask import Blueprint, jsonify, redirect, request
from flask_login import login_required
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.condicoes import exclusao_reconhecida
from app.controllers.auth_controller import erro
from app.models.observacao_culinaria import ObservacaoInvalida, ObservacoesDesatualizadas, snapshot, substituir


preferencias_bp = Blueprint("preferencias", __name__)


class Observacao(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    categoria: Literal["restricao", "nao_gosta", "preferencia"]
    texto: Annotated[str, Field(min_length=1, max_length=200)]
    prioridade: Literal["obrigatoria", "flexivel"]


class Observacoes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observacoes: Annotated[list[Observacao], Field(max_length=100)]
    versao_obrigatorias: Annotated[int, Field(ge=0, strict=True)]


@preferencias_bp.get("/legado/preferencias")
@login_required
def preferencias():
    return redirect("/observacoes")


@preferencias_bp.get("/api/observacoes")
@login_required
def consultar_observacoes():
    return jsonify(snapshot())


@preferencias_bp.put("/api/observacoes")
@login_required
def salvar_observacoes():
    try:
        dados = Observacoes.model_validate(request.get_json(silent=True))
    except ValidationError:
        return erro("invalid_observations", "Confira a categoria, o texto e a prioridade das observações.", 422)

    observacoes = []
    for item in dados.observacoes:
        exclusao = exclusao_reconhecida(item.texto) if item.prioridade == "obrigatoria" else None
        observacoes.append({**item.model_dump(), "ingrediente_excluido": exclusao})

    try:
        return jsonify(substituir(observacoes, dados.versao_obrigatorias))
    except ObservacoesDesatualizadas:
        return erro("stale_observations", "As observações mudaram em outra aba. Recarregue a lista antes de salvar.", 409)
    except ObservacaoInvalida as falha:
        return erro("unsupported_condition", str(falha), 422)
