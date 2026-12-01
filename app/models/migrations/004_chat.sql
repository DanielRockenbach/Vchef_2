CREATE TABLE conversa (
    id TEXT PRIMARY KEY,
    id_usuario INTEGER NOT NULL REFERENCES usuario(id),
    titulo TEXT NOT NULL,
    usar_despensa INTEGER NOT NULL CHECK (usar_despensa IN (0, 1)),
    atualizado REAL NOT NULL
);

CREATE INDEX conversa_usuario_atividade ON conversa(id_usuario, atualizado DESC);

CREATE TABLE mensagem_chat (
    id INTEGER PRIMARY KEY,
    id_conversa TEXT NOT NULL REFERENCES conversa(id) ON DELETE CASCADE,
    texto TEXT NOT NULL,
    resultado TEXT,
    resposta_id TEXT
);

CREATE INDEX mensagem_chat_conversa ON mensagem_chat(id_conversa, id);

CREATE TABLE geracao_chat (
    id TEXT PRIMARY KEY,
    id_usuario INTEGER NOT NULL REFERENCES usuario(id),
    id_mensagem INTEGER NOT NULL REFERENCES mensagem_chat(id) ON DELETE CASCADE,
    client_request_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'streaming', 'completed', 'failed', 'cancelled', 'interrupted')),
    prazo REAL NOT NULL,
    erro TEXT,
    UNIQUE(id_usuario, client_request_id)
);

CREATE INDEX geracao_chat_mensagem ON geracao_chat(id_mensagem);

CREATE TABLE versao_receita (
    id TEXT PRIMARY KEY,
    id_usuario INTEGER NOT NULL REFERENCES usuario(id),
    id_receita TEXT NOT NULL,
    dados TEXT NOT NULL
);

CREATE TABLE sugestao_diaria (
    id_usuario INTEGER NOT NULL REFERENCES usuario(id),
    dia TEXT NOT NULL,
    versao INTEGER NOT NULL,
    reserva TEXT NOT NULL,
    prazo REAL NOT NULL,
    resultado TEXT,
    PRIMARY KEY(id_usuario, dia)
);
