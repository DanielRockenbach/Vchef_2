from dataclasses import dataclass

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.models.conexao import db


@dataclass
class Usuario(UserMixin):
    id: int
    nome: str
    email: str
    senha_hash: str
    tema: str
    conta_demo: bool

    def perfil(self):
        return {"id": self.id, "nome": self.nome, "email": self.email, "tema": self.tema}


def _buscar(filtro, parametros=()):
    registro = db.get_conexao().execute(
        f"SELECT id, nome, email, senha_hash, tema, conta_demo FROM usuario "
        f"WHERE senha_hash IS NOT NULL AND {filtro}",
        parametros,
    ).fetchone()
    return Usuario(*registro) if registro else None


def por_id(id_usuario):
    return _buscar("id = ?", (id_usuario,))


def por_email(email):
    return _buscar("email = ?", (email,))


def conta_demo():
    return _buscar("conta_demo = 1")


def preparar_conta_demo(email, senha):
    conexao = db.get_conexao()
    with conexao:
        conexao.execute("BEGIN IMMEDIATE")
        existente = conta_demo()
        if existente is None:
            conexao.execute(
                "INSERT INTO usuario (nome, email, senha_hash, conta_demo) VALUES (?, ?, ?, 1)",
                ("Conta de demonstração", email, generate_password_hash(senha)),
            )
        elif not check_password_hash(existente.senha_hash, senha):
            conexao.execute(
                "UPDATE usuario SET senha_hash = ? WHERE id = ?",
                (generate_password_hash(senha), existente.id),
            )


def salvar_perfil(usuario, campos):
    conexao = db.get_conexao()
    with conexao:
        conexao.execute("BEGIN IMMEDIATE")
        perfil = por_id(usuario.id).perfil() | campos
        conexao.execute(
            "UPDATE usuario SET nome = ?, email = ?, tema = ? WHERE id = ?",
            (perfil["nome"], perfil["email"], perfil["tema"], usuario.id),
        )
    return perfil
