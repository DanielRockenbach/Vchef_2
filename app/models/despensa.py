from contextlib import contextmanager
from decimal import Decimal
from math import isfinite

from flask_login import current_user

from app.estoque import converter_quantidade, normalizar_nome, normalizar_unidade
from app.models.conexao import db


class EstoqueInvalido(ValueError):
    pass


@contextmanager
def transacao_estoque():
    conexao = db.get_conexao()
    with conexao:
        conexao.execute("BEGIN IMMEDIATE")
        yield conexao


class DespensaModel:
    @staticmethod
    def obtem_ingredientes_despensa():
        return db.get_conexao().execute("""
            SELECT d.id, i.nome, d.quantidade, COALESCE(d.categoria_item, ci.nome),
                   COALESCE(d.unidade_item, i.unidade_medida), i.codigo_icone
            FROM despensa d
            JOIN ingrediente i ON i.id = d.id_ingrediente
            JOIN categoria_ingrediente ci ON ci.id = i.id_categoria
            WHERE d.id_usuario = ?
            ORDER BY i.nome COLLATE NOCASE, d.id
        """, (current_user.id,)).fetchall()

    @staticmethod
    def listar():
        return [
            {"id": id_item, "nome": nome, "quantidade": quantidade, "categoria": categoria,
             "unidade": normalizar_unidade(unidade), "emoji": emoji or "🍽️"}
            for id_item, nome, quantidade, categoria, unidade, emoji
            in DespensaModel.obtem_ingredientes_despensa()
        ]

    @staticmethod
    def _ingrediente(conexao, dados):
        conexao.execute("INSERT OR IGNORE INTO categoria_ingrediente (nome) VALUES (?)", (dados["categoria"],))
        id_categoria = conexao.execute(
            "SELECT id FROM categoria_ingrediente WHERE nome = ?", (dados["categoria"],)
        ).fetchone()[0]
        conexao.execute(
            "INSERT OR IGNORE INTO ingrediente (nome, id_categoria, unidade_medida, codigo_icone) VALUES (?, ?, ?, ?)",
            (dados["nome"], id_categoria, dados["unidade"], dados.get("emoji")),
        )
        return conexao.execute("SELECT id FROM ingrediente WHERE nome = ?", (dados["nome"],)).fetchone()[0]

    @staticmethod
    def adicionar(dados):
        with transacao_estoque() as conexao:
            nome = normalizar_nome(dados["nome"])
            itens = [item for item in DespensaModel.listar() if normalizar_nome(item["nome"]) == nome]
            if len(itens) > 1:
                raise EstoqueInvalido("Há mais de um item com esse nome. Ajuste os registros na despensa.")
            if itens:
                item = itens[0]
                acrescimo = converter_quantidade(dados["quantidade"], dados["unidade"], item["unidade"])
                if acrescimo is None:
                    raise EstoqueInvalido("A unidade é incompatível com a do item que já está na despensa.")
                total = float(Decimal(str(item["quantidade"])) + acrescimo)
                if not isfinite(total) or total <= 0:
                    raise EstoqueInvalido("A nova quantidade precisa ser finita e maior que zero.")
                conexao.execute("UPDATE despensa SET quantidade = ? WHERE id = ?", (total, item["id"]))
                return {**item, "quantidade": total}

            id_ingrediente = DespensaModel._ingrediente(conexao, dados)
            resultado = conexao.execute(
                "INSERT INTO despensa (id_usuario, id_ingrediente, quantidade, unidade_item, categoria_item)"
                " VALUES (?, ?, ?, ?, ?)",
                (current_user.id, id_ingrediente, dados["quantidade"], dados["unidade"], dados["categoria"]),
            )
            return next(item for item in DespensaModel.listar() if item["id"] == resultado.lastrowid)

    @staticmethod
    def editar(id_item, dados):
        with transacao_estoque() as conexao:
            itens = DespensaModel.listar()
            item = next((item for item in itens if item["id"] == id_item), None)
            if item is None:
                return None
            if "ajuste" in dados:
                total = float(Decimal(str(item["quantidade"])) + dados["ajuste"])
                if not isfinite(total) or total <= 0:
                    raise EstoqueInvalido("A quantidade deve ser maior que zero. Use Remover para excluir o item.")
                conexao.execute("UPDATE despensa SET quantidade = ? WHERE id = ?", (total, id_item))
                return {**item, "quantidade": total}
            nome = normalizar_nome(dados["nome"])
            if nome != normalizar_nome(item["nome"]) and any(normalizar_nome(outro["nome"]) == nome for outro in itens):
                raise EstoqueInvalido("Já existe outro ingrediente com esse nome na sua despensa.")
            id_ingrediente = DespensaModel._ingrediente(conexao, dados)
            conexao.execute(
                "UPDATE despensa SET id_ingrediente = ?, quantidade = ?, unidade_item = ?, categoria_item = ? WHERE id = ?",
                (id_ingrediente, dados["quantidade"], dados["unidade"], dados["categoria"], id_item),
            )
            return next(item for item in DespensaModel.listar() if item["id"] == id_item)

    @staticmethod
    def remover(id_item):
        with transacao_estoque() as conexao:
            resultado = conexao.execute("DELETE FROM despensa WHERE id = ? AND id_usuario = ?", (id_item, current_user.id))
            return resultado.rowcount > 0
