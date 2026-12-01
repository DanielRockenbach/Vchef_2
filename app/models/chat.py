from contextlib import contextmanager
from hashlib import sha256
import json
from time import time
from uuid import uuid4

from app.models.conexao import db


ATIVOS = ("pending", "streaming")


class ChatErro(Exception):
    def __init__(self, codigo, mensagem, status):
        super().__init__(mensagem)
        self.codigo, self.status = codigo, status


def novo_id():
    return uuid4().hex


@contextmanager
def escrita():
    conexao = db.get_conexao()
    with conexao:
        conexao.execute("BEGIN IMMEDIATE")
        yield conexao


def interromper_orfas():
    with escrita() as conexao:
        conexao.execute("UPDATE geracao_chat SET status = 'interrupted' WHERE status IN ('pending', 'streaming')")
        conexao.execute("DELETE FROM sugestao_diaria WHERE resultado IS NULL")


def expirar(conexao, id_usuario):
    conexao.execute(
        "UPDATE geracao_chat SET status = 'interrupted' "
        "WHERE id_usuario = ? AND status IN ('pending', 'streaming') AND prazo <= ?",
        (id_usuario, time()),
    )


def listar(id_usuario, limite=50, deslocamento=0):
    return [{"id": id_conversa, "titulo": titulo} for id_conversa, titulo in db.get_conexao().execute(
        "SELECT id, titulo FROM conversa WHERE id_usuario = ? ORDER BY atualizado DESC, id LIMIT ? OFFSET ?",
        (id_usuario, limite, deslocamento),
    )]


def _conversa(conexao, id_usuario, id_conversa):
    registro = conexao.execute(
        "SELECT titulo, usar_despensa FROM conversa WHERE id = ? AND id_usuario = ?",
        (id_conversa, id_usuario),
    ).fetchone()
    if registro is None:
        raise ChatErro("not_found", "Conversa não encontrada.", 404)
    return {"id": id_conversa, "titulo": registro[0], "use_pantry": bool(registro[1])}


def _mensagens(conexao, id_conversa, limite, antes=None):
    mensagens = [
        {"id": id_msg, "texto": texto, "resultado": json.loads(resultado) if resultado else None,
         "generation_id": id_geracao, "status": status, "erro": erro}
        for id_msg, texto, resultado, id_geracao, status, erro in conexao.execute("""
            SELECT m.id, m.texto, m.resultado, g.id, g.status, g.erro
            FROM mensagem_chat m
            LEFT JOIN geracao_chat g ON g.rowid = (
                SELECT max(rowid) FROM geracao_chat WHERE id_mensagem = m.id
            )
            WHERE m.id_conversa = ? AND (? IS NULL OR m.id < ?)
            ORDER BY m.id DESC LIMIT ?
        """, (id_conversa, antes, antes, limite))
    ]
    return mensagens[::-1]


def consultar(id_usuario, id_conversa, antes=None, limite=50):
    with escrita() as conexao:
        conversa = _conversa(conexao, id_usuario, id_conversa)
        expirar(conexao, id_usuario)
        mensagens = _mensagens(conexao, id_conversa, limite + 1, antes)
        return {**conversa, "mensagens": mensagens[-limite:], "mais_antigas": len(mensagens) > limite}


def alterar(id_usuario, id_conversa, campos):
    with escrita() as conexao:
        conversa = _conversa(conexao, id_usuario, id_conversa) | campos
        conexao.execute(
            "UPDATE conversa SET titulo = ?, usar_despensa = ? WHERE id = ?",
            (conversa["titulo"], conversa["use_pantry"], id_conversa),
        )
        return conversa


def remover(id_usuario, id_conversa):
    with escrita() as conexao:
        _conversa(conexao, id_usuario, id_conversa)
        conexao.execute("DELETE FROM conversa WHERE id = ?", (id_conversa,))


def iniciar(id_usuario, dados, prazo):
    pedido_hash = sha256(dados.model_dump_json(exclude_unset=True).encode()).hexdigest()
    with escrita() as conexao:
        expirar(conexao, id_usuario)
        anterior = conexao.execute("""
            SELECT m.id_conversa, m.id, g.id, g.status, g.pedido_hash, m.texto
            FROM geracao_chat g JOIN mensagem_chat m ON m.id = g.id_mensagem
            WHERE g.id_usuario = ? AND g.client_request_id = ?
        """, (id_usuario, dados.client_request_id)).fetchone()
        if anterior:
            hash_anterior, texto_anterior = anterior[4:]
            mesmo = hash_anterior == pedido_hash if hash_anterior else (
                (not dados.conversation_id or dados.conversation_id == anterior[0])
                and (dados.retry_message_id == anterior[1] if dados.retry_message_id else dados.text == texto_anterior)
            )
            if not mesmo:
                raise ChatErro("request_id_conflict", "O identificador pertence a outro pedido.", 409)
            return dict(zip(("conversation_id", "message_id", "generation_id", "status"), anterior[:4])), None
        id_conversa = dados.conversation_id
        if id_conversa:
            conversa = _conversa(conexao, id_usuario, id_conversa)
        else:
            id_conversa = novo_id()
            titulo = " ".join(dados.text.split())
            titulo = titulo[:55] + "…" if len(titulo) > 55 else titulo
            conversa = {"use_pantry": dados.use_pantry, "id": id_conversa}
            conexao.execute(
                "INSERT INTO conversa VALUES (?, ?, ?, ?, ?)",
                (id_conversa, id_usuario, titulo, dados.use_pantry, time()),
            )
        historico = _mensagens(conexao, id_conversa, 9)
        if any(item["status"] in ATIVOS for item in historico):
            raise ChatErro("generation_active", "Já há uma geração em andamento nesta conversa.", 409)
        if dados.retry_message_id:
            anterior = historico[-1] if historico else None
            if (not anterior or anterior["id"] != dados.retry_message_id
                    or anterior["status"] not in {"cancelled", "failed", "interrupted"}):
                raise ChatErro("invalid_retry", "Este pedido não está disponível para nova tentativa.", 409)
            id_msg, texto = anterior["id"], anterior["texto"]
            historico.pop()
        else:
            texto = dados.text
            id_msg = conexao.execute(
                "INSERT INTO mensagem_chat (id_conversa, texto) VALUES (?, ?)", (id_conversa, texto)
            ).lastrowid
        id_geracao = novo_id()
        conexao.execute(
            "INSERT INTO geracao_chat (id, id_usuario, id_mensagem, client_request_id, status, prazo, pedido_hash)"
            " VALUES (?, ?, ?, ?, 'pending', ?, ?)",
            (id_geracao, id_usuario, id_msg, dados.client_request_id, prazo, pedido_hash),
        )
        conexao.execute("UPDATE conversa SET atualizado = ? WHERE id = ?", (time(), id_conversa))
        ids = {"conversation_id": id_conversa, "message_id": id_msg, "generation_id": id_geracao}
        usar_despensa = dados.use_pantry if "use_pantry" in dados.model_fields_set else conversa["use_pantry"]
        return ids, {**ids, "historico": historico, "texto": texto, "use_pantry": usar_despensa}


def estado(id_usuario, id_geracao):
    registro = db.get_conexao().execute(
        "SELECT status, prazo FROM geracao_chat WHERE id = ? AND id_usuario = ?", (id_geracao, id_usuario)
    ).fetchone()
    if registro is None:
        return "interrupted"
    status, prazo = registro
    if status in ATIVOS and prazo <= time():
        return transicao(id_usuario, id_geracao, "interrupted")
    return status


def transicao(id_usuario, id_geracao, novo, resultado=None, erro=None):
    with escrita() as conexao:
        registro = conexao.execute(
            "SELECT id_mensagem, status, prazo FROM geracao_chat WHERE id = ? AND id_usuario = ?",
            (id_geracao, id_usuario),
        ).fetchone()
        if registro is None:
            if novo == "cancelled":
                raise ChatErro("not_found", "Geração não encontrada.", 404)
            return "interrupted"
        id_msg, status, prazo = registro
        if status not in ATIVOS:
            return status
        if prazo <= time():
            novo = "interrupted"
            erro = None
        conexao.execute("UPDATE geracao_chat SET status = ?, erro = ? WHERE id = ?", (novo, erro, id_geracao))
        if novo == "completed":
            guardar_versoes(conexao, id_usuario, resultado.get("receitas", []))
            conexao.execute(
                "UPDATE mensagem_chat SET resultado = ?, resposta_id = ? WHERE id = ?",
                (json.dumps(resultado, ensure_ascii=False), id_geracao, id_msg),
            )
        return novo


def guardar_versoes(conexao, id_usuario, receitas):
    conexao.executemany(
        "INSERT INTO versao_receita (id, id_usuario, id_receita, dados) VALUES (?, ?, ?, ?)",
        [(r["version_id"], id_usuario, r["recipe_id"], json.dumps(r, ensure_ascii=False)) for r in receitas],
    )


def reservar_sugestoes(id_usuario, dia, versao, prazo):
    with escrita() as conexao:
        atual = conexao.execute("SELECT versao_obrigatorias FROM usuario WHERE id = ?", (id_usuario,)).fetchone()[0]
        if versao != atual:
            return None, None
        registro = conexao.execute(
            "SELECT versao, prazo, resultado FROM sugestao_diaria WHERE id_usuario = ? AND dia = ?",
            (id_usuario, dia),
        ).fetchone()
        if registro and registro[0] == versao:
            if registro[2]:
                return None, json.loads(registro[2])
            if registro[1] > time():
                return None, None
        reserva = novo_id()
        conexao.execute("""
            INSERT INTO sugestao_diaria VALUES (?, ?, ?, ?, ?, NULL)
            ON CONFLICT(id_usuario, dia) DO UPDATE SET
                versao = excluded.versao, reserva = excluded.reserva, prazo = excluded.prazo, resultado = NULL
        """, (id_usuario, dia, versao, reserva, prazo))
        return reserva, None


def publicar_sugestoes(id_usuario, dia, reserva, resultado):
    with escrita() as conexao:
        atualizado = conexao.execute("""
            UPDATE sugestao_diaria SET resultado = ?
            WHERE id_usuario = ? AND dia = ? AND reserva = ? AND prazo > ?
            AND versao = (SELECT versao_obrigatorias FROM usuario WHERE id = ?)
        """, (json.dumps(resultado, ensure_ascii=False), id_usuario, dia, reserva, time(), id_usuario))
        if atualizado.rowcount:
            guardar_versoes(conexao, id_usuario, resultado["receitas"])
        return bool(atualizado.rowcount)


def liberar_sugestoes(id_usuario, dia, reserva):
    with escrita() as conexao:
        conexao.execute(
            "DELETE FROM sugestao_diaria WHERE id_usuario = ? AND dia = ? AND reserva = ? AND resultado IS NULL",
            (id_usuario, dia, reserva),
        )
