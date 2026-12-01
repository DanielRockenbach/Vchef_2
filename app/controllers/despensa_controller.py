from typing import Annotated

from flask import Blueprint, jsonify, redirect, request
from flask_login import login_required
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.controllers.auth_controller import erro
from app.estoque import UNIDADES, normalizar_unidade
from app.models.despensa import DespensaModel, EstoqueInvalido


despensa_bp = Blueprint("despensa", __name__)


class Ingrediente(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    nome: Annotated[str, Field(min_length=1, max_length=100)]
    quantidade: Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)]
    unidade: str
    categoria: Annotated[str, Field(min_length=1, max_length=50)] = "Outros"
    emoji: Annotated[str, Field(max_length=50)] | None = None

    @field_validator("quantidade", mode="before")
    @classmethod
    def rejeitar_booleano(cls, valor):
        if isinstance(valor, bool):
            raise ValueError("Quantidade inválida")
        return valor

    @field_validator("unidade")
    @classmethod
    def unidade_valida(cls, valor):
        unidade = normalizar_unidade(valor)
        if unidade not in UNIDADES:
            raise ValueError("Unidade inválida")
        return unidade


class Ajuste(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ajuste: Annotated[int, Field(strict=True)]

    @field_validator("ajuste")
    @classmethod
    def passo_valido(cls, valor):
        if valor not in {-1, 1}:
            raise ValueError("Ajuste inválido")
        return valor


@despensa_bp.get("/legado/despensa")
@login_required
def despensa_view():
    return redirect("/despensa")


@despensa_bp.get("/api/despensa")
@login_required
def listar_despensa():
    return jsonify(DespensaModel.listar())


@despensa_bp.post("/api/despensa")
@login_required
def adicionar_despensa():
    try:
        dados = Ingrediente.model_validate(request.get_json(silent=True)).model_dump()
        return jsonify(DespensaModel.adicionar(dados)), 201
    except ValidationError:
        return erro("invalid_item", "Informe nome, quantidade positiva e unidade válida.", 422)
    except EstoqueInvalido as falha:
        return erro("stock_conflict", str(falha), 409)


def aplicar_edicao(id_item, dados):
    try:
        item = DespensaModel.editar(id_item, dados)
    except EstoqueInvalido as falha:
        return erro("stock_conflict", str(falha), 409)
    if item is None:
        return erro("not_found", "Ingrediente não encontrado.", 404)
    return jsonify(item)


@despensa_bp.patch("/api/despensa/<int:id_item>")
@login_required
def editar_despensa(id_item):
    try:
        dados = request.get_json(silent=True)
        esquema = Ajuste if isinstance(dados, dict) and "ajuste" in dados else Ingrediente
        return aplicar_edicao(id_item, esquema.model_validate(dados).model_dump())
    except ValidationError:
        return erro("invalid_item", "Confira os campos e a quantidade do ingrediente.", 422)


@despensa_bp.delete("/api/despensa/<int:id_item>")
@login_required
def remover_despensa(id_item):
    if not DespensaModel.remover(id_item):
        return erro("not_found", "Ingrediente não encontrado.", 404)
    return "", 204


@despensa_bp.post("/api/despensa/<int:id_item>/aumentar")
@login_required
def aumentar_despensa(id_item):
    return aplicar_edicao(id_item, {"ajuste": 1})


@despensa_bp.post("/api/despensa/<int:id_item>/diminuir")
@login_required
def diminuir_despensa(id_item):
    return aplicar_edicao(id_item, {"ajuste": -1})
