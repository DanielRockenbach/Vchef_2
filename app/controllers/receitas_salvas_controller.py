from typing import Annotated

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.controllers.auth_controller import erro
from app.models import receita_salva
from app.models.chat import ChatErro


receitas_salvas_bp = Blueprint("receitas_salvas", __name__, url_prefix="/api/receitas-salvas")


class SelecaoVersao(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    version_id: Annotated[str, Field(min_length=1, max_length=100)]


@receitas_salvas_bp.errorhandler(ChatErro)
def erro_receita(falha):
    return erro(falha.codigo, str(falha), falha.status)


@receitas_salvas_bp.get("")
@login_required
def colecao():
    busca = request.args.get("busca", "")
    categoria = request.args.get("categoria", "")
    ordem = request.args.get("ordem", "recentes")
    if len(busca) > 150 or len(categoria) > 80 or ordem not in {"recentes", "nome", "tempo"}:
        return erro("invalid_filters", "Confira os filtros da coleção.", 422)
    return jsonify(receita_salva.listar(current_user.id, busca, categoria, ordem))


@receitas_salvas_bp.put("/<id_receita>")
@login_required
def marcar(id_receita):
    try:
        dados = SelecaoVersao.model_validate(request.get_json(silent=True))
    except ValidationError:
        return erro("invalid_version", "Informe uma versão de receita válida.", 422)
    return jsonify(receita_salva.salvar(current_user.id, id_receita, dados.version_id))


@receitas_salvas_bp.delete("/<id_receita>")
@login_required
def desmarcar(id_receita):
    receita_salva.remover(current_user.id, id_receita)
    return "", 204
