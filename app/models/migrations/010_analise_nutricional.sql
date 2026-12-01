CREATE TABLE analise_nutricional (
    id TEXT PRIMARY KEY,
    id_usuario INTEGER NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    image_id TEXT NOT NULL,
    expira_em INTEGER NOT NULL,
    resultado_salvo TEXT
);
CREATE INDEX analise_nutricional_usuario ON analise_nutricional(id_usuario, expira_em);
