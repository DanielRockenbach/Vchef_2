CREATE UNIQUE INDEX versao_receita_conta_identidade ON versao_receita(id_usuario, id_receita, id);

CREATE TABLE receita_salva (
    id_usuario INTEGER NOT NULL REFERENCES usuario(id),
    id_receita TEXT NOT NULL,
    id_versao TEXT NOT NULL,
    salvo_em TEXT NOT NULL,
    PRIMARY KEY (id_usuario, id_receita),
    FOREIGN KEY (id_usuario, id_receita, id_versao)
        REFERENCES versao_receita(id_usuario, id_receita, id)
);
