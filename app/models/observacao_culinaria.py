from flask_login import current_user

from app.models.conexao import db


class ObservacaoInvalida(ValueError):
    pass


class ObservacoesDesatualizadas(Exception):
    pass


def listar_observacoes():
    conexao = db.get_conexao()
    rows = conexao.execute(
        "SELECT categoria, texto, prioridade, ingrediente_excluido "
        "FROM observacao_culinaria WHERE id_usuario = ? ORDER BY id",
        (current_user.id,),
    ).fetchall()
    return [
        {"categoria": categoria, "texto": texto, "prioridade": prioridade, "ingrediente_excluido": exclusao}
        for categoria, texto, prioridade, exclusao in rows
    ]


def _versao():
    return db.get_conexao().execute(
        "SELECT versao_obrigatorias FROM usuario WHERE id = ?", (current_user.id,)
    ).fetchone()[0]


def snapshot():
    conexao = db.get_conexao()
    with conexao:
        conexao.execute("BEGIN")
        return {"observacoes": listar_observacoes(), "versao_obrigatorias": _versao()}


def substituir(observacoes, versao):
    conexao = db.get_conexao()
    with conexao:
        conexao.execute("BEGIN IMMEDIATE")
        if versao != _versao():
            raise ObservacoesDesatualizadas
        anteriores = listar_observacoes()
        if anteriores == observacoes:
            return {"observacoes": anteriores, "versao_obrigatorias": versao}
        legadas = {(item["categoria"], item["texto"]) for item in anteriores
                   if item["prioridade"] == "obrigatoria" and not item["ingrediente_excluido"]}
        for indice, item in enumerate(observacoes, 1):
            if (item["prioridade"] == "obrigatoria" and not item["ingrediente_excluido"]
                    and (item["categoria"], item["texto"]) not in legadas):
                raise ObservacaoInvalida(
                    f"Observação {indice}: reformule como uma exclusão reconhecida, como “sem cebola”, ou marque como flexível."
                )
        conexao.execute("DELETE FROM observacao_culinaria WHERE id_usuario = ?", (current_user.id,))
        conexao.executemany(
            "INSERT INTO observacao_culinaria (id_usuario, categoria, texto, prioridade, ingrediente_excluido)"
            " VALUES (?, ?, ?, ?, ?)",
            [(current_user.id, item["categoria"], item["texto"], item["prioridade"], item["ingrediente_excluido"])
             for item in observacoes],
        )
        conexao.execute(
            "UPDATE usuario SET versao_obrigatorias = versao_obrigatorias + 1 WHERE id = ?",
            (current_user.id,),
        )
        return {"observacoes": observacoes, "versao_obrigatorias": _versao()}
