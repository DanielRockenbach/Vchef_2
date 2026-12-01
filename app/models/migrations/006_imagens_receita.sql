CREATE TABLE imagem_receita (
    id_versao TEXT PRIMARY KEY NOT NULL REFERENCES versao_receita(id) ON DELETE CASCADE,
    imagem BLOB,
    mime TEXT,
    reserva TEXT,
    expira_em REAL NOT NULL
);
