ALTER TABLE despensa ADD COLUMN unidade_item TEXT;
ALTER TABLE despensa ADD COLUMN categoria_item TEXT;

ALTER TABLE usuario ADD COLUMN versao_obrigatorias INTEGER NOT NULL DEFAULT 0;

CREATE TABLE observacao_culinaria (
    id INTEGER PRIMARY KEY,
    id_usuario INTEGER NOT NULL REFERENCES usuario(id),
    categoria TEXT NOT NULL CHECK (categoria IN ('restricao', 'nao_gosta', 'preferencia')),
    texto TEXT NOT NULL,
    prioridade TEXT NOT NULL CHECK (prioridade IN ('obrigatoria', 'flexivel')),
    ingrediente_excluido TEXT
);

CREATE INDEX observacao_culinaria_usuario ON observacao_culinaria(id_usuario);

INSERT INTO observacao_culinaria (id_usuario, categoria, texto, prioridade)
SELECT ur.id_usuario, 'restricao', 'Sem ' || r.nome, 'obrigatoria'
FROM usuario_restricao ur JOIN restricao r ON r.id = ur.id_restricao
WHERE ur.status = 1;

INSERT INTO observacao_culinaria (id_usuario, categoria, texto, prioridade)
SELECT ng.id_usuario, 'nao_gosta', 'Sem ' || i.nome, 'obrigatoria'
FROM nao_gosta ng JOIN ingrediente i ON i.id = ng.id_ingrediente;

INSERT INTO observacao_culinaria (id_usuario, categoria, texto, prioridade)
SELECT id_usuario, 'preferencia', nome, 'flexivel' FROM observacao WHERE status = 1;
