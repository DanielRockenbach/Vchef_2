ALTER TABLE usuario ADD COLUMN email TEXT COLLATE NOCASE;
ALTER TABLE usuario ADD COLUMN senha_hash TEXT;
ALTER TABLE usuario ADD COLUMN tema TEXT NOT NULL DEFAULT 'claro' CHECK (tema IN ('claro', 'escuro'));
ALTER TABLE usuario ADD COLUMN conta_demo INTEGER NOT NULL DEFAULT 0 CHECK (conta_demo IN (0, 1));

CREATE UNIQUE INDEX usuario_email_unico ON usuario (email);
CREATE UNIQUE INDEX usuario_conta_demo_unica ON usuario (conta_demo) WHERE conta_demo = 1;
