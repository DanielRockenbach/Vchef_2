from datetime import datetime, timezone
import json

from app.estoque import normalizar_nome
from app.models.chat import ChatErro, escrita
from app.models.conexao import db


def listar(id_usuario, busca="", categoria="", ordem="recentes"):
    receitas = [
        {**json.loads(dados), "saved_version_id": id_versao, "saved_at": salvo_em}
        for dados, id_versao, salvo_em in db.get_conexao().execute("""
            SELECT v.dados, s.id_versao, s.salvo_em
            FROM receita_salva s JOIN versao_receita v ON v.id = s.id_versao
            WHERE s.id_usuario = ?
            ORDER BY s.salvo_em DESC, s.id_receita
        """, (id_usuario,))
    ]
    busca = normalizar_nome(busca)
    categoria = normalizar_nome(categoria)
    resultado = [r for r in receitas if busca in normalizar_nome(r["title"])
                 and (not categoria or categoria == normalizar_nome(r["category"]))]
    if ordem == "nome":
        resultado.sort(key=lambda r: normalizar_nome(r["title"]))
    elif ordem == "tempo":
        resultado.sort(key=lambda r: (r["prep_minutes"] is None, r["prep_minutes"] or 0, normalizar_nome(r["title"])))
    return resultado


def salvar(id_usuario, id_receita, id_versao):
    with escrita() as conexao:
        versao = conexao.execute(
            "SELECT dados FROM versao_receita WHERE id = ? AND id_usuario = ? AND id_receita = ?",
            (id_versao, id_usuario, id_receita),
        ).fetchone()
        if versao is None:
            raise ChatErro("not_found", "Versão da receita não encontrada.", 404)

        conexao.execute("""
            INSERT INTO receita_salva (id_usuario, id_receita, id_versao, salvo_em)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id_usuario, id_receita) DO UPDATE
                SET id_versao = excluded.id_versao, salvo_em = excluded.salvo_em
                WHERE receita_salva.id_versao != excluded.id_versao
        """, (id_usuario, id_receita, id_versao, datetime.now(timezone.utc).isoformat()))
        salvo_em = conexao.execute(
            "SELECT salvo_em FROM receita_salva WHERE id_usuario = ? AND id_receita = ?",
            (id_usuario, id_receita),
        ).fetchone()[0]
        return {**json.loads(versao[0]), "saved_version_id": id_versao, "saved_at": salvo_em}


def remover(id_usuario, id_receita):
    with escrita() as conexao:
        existe = conexao.execute(
            "SELECT 1 FROM versao_receita WHERE id_usuario = ? AND id_receita = ? LIMIT 1",
            (id_usuario, id_receita),
        ).fetchone()
        if existe is None:
            raise ChatErro("not_found", "Receita não encontrada.", 404)
        conexao.execute(
            "DELETE FROM receita_salva WHERE id_usuario = ? AND id_receita = ?", (id_usuario, id_receita)
        )


def versoes_salvas(id_usuario):
    return dict(db.get_conexao().execute(
        "SELECT id_receita, id_versao FROM receita_salva WHERE id_usuario = ?", (id_usuario,)
    ))


def incluir_marcacao(resultado, salvas):
    if not resultado or resultado["type"] != "recipes":
        return resultado
    return {**resultado, "receitas": [
        {**card, "saved_version_id": salvas.get(card["recipe_id"])} for card in resultado["receitas"]
    ]}
