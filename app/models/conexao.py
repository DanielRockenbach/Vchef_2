import sqlite3
from contextlib import closing
from pathlib import Path

from flask import current_app, g


MIGRATIONS = Path(__file__).resolve().parent / "migrations"


def conectar(caminho):
    conexao = sqlite3.connect(caminho)
    conexao.execute("PRAGMA foreign_keys = ON")
    return conexao


def inicializar(caminho):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with closing(conectar(caminho)) as conexao, conexao:
        conexao.execute("BEGIN IMMEDIATE")
        versao = conexao.execute("PRAGMA user_version").fetchone()[0]
        for migration in sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql")):
            numero = int(migration.name.split("_", 1)[0])
            if numero <= versao:
                continue
            comando = ""
            for linha in migration.read_text(encoding="utf-8").splitlines(keepends=True):
                comando += linha
                if sqlite3.complete_statement(comando):
                    conexao.execute(comando)
                    comando = ""
            if comando.strip():
                raise ValueError(f"Migração SQL incompleta: {migration.name}")
            conexao.execute(f"PRAGMA user_version = {numero}")
            versao = numero


def fechar_conexao(_erro=None):
    conexao = g.pop("sqlite", None)
    if conexao is not None:
        conexao.close()


class ConexaoDB:
    def get_conexao(self):
        if "sqlite" not in g:
            g.sqlite = conectar(current_app.config["DATABASE"])
        return g.sqlite


db = ConexaoDB()
