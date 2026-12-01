# Diagrama do banco SQLite

Esquema aplicado pelas [migrações 001 a 009](../app/models/migrations). As chaves estrangeiras abaixo representam as relações físicas. Os cards e comparações de estoque são instantâneos em JSON.

```mermaid
erDiagram
    USUARIO ||--o{ DESPENSA : possui
    CATEGORIA_INGREDIENTE ||--o{ INGREDIENTE : classifica
    INGREDIENTE ||--o{ DESPENSA : identifica
    USUARIO ||--o{ OBSERVACAO_CULINARIA : define
    USUARIO ||--o{ CONVERSA : possui
    CONVERSA ||--o{ MENSAGEM_CHAT : contem
    MENSAGEM_CHAT ||--o{ GERACAO_CHAT : registra
    USUARIO ||--o{ GERACAO_CHAT : autoriza
    USUARIO ||--o{ VERSAO_RECEITA : possui
    USUARIO ||--o{ SUGESTAO_DIARIA : recebe
    USUARIO ||--o{ RECEITA_SALVA : guarda
    VERSAO_RECEITA ||--o| RECEITA_SALVA : selecionada
    VERSAO_RECEITA ||--o| IMAGEM_RECEITA : ilustra
    USUARIO ||--o{ OBSERVACAO : legado
    USUARIO ||--o{ USUARIO_RESTRICAO : legado
    RESTRICAO ||--o{ USUARIO_RESTRICAO : legado
    USUARIO ||--o{ NAO_GOSTA : legado
    INGREDIENTE ||--o{ NAO_GOSTA : legado
```

| Tabela | Chaves e dados relevantes |
| --- | --- |
| `usuario` | PK `id`. E-mail único sem distinção de caixa. Nome, hash da senha, tema, marca da conta de teste e revisão das observações na coluna `versao_obrigatorias`. |
| `categoria_ingrediente` | PK `id`. Nome único. |
| `ingrediente` | PK `id`. FK `id_categoria`. Nome único, unidade padrão e ícone. |
| `despensa` | PK `id`. FKs `id_usuario`, `id_ingrediente`. Quantidade e unidade/categoria específicas do item. |
| `observacao_culinaria` | PK `id`. FK `id_usuario`. Categoria, texto, prioridade e ingrediente excluído quando reconhecido. |
| `conversa` | PK `id`. FK `id_usuario`. Título, opção de despensa e data de atividade. |
| `mensagem_chat` | PK `id`. FK `id_conversa` com cascata. Texto do pedido, resultado JSON e identificador da resposta. |
| `geracao_chat` | PK `id`. FKs `id_usuario`, `id_mensagem` com cascata na mensagem. Par `(id_usuario, client_request_id)` único. |
| `versao_receita` | PK `id` da versão. FK `id_usuario`. Identidade `id_receita` compartilhada entre versões e dados JSON. |
| `imagem_receita` | PK e FK `id_versao` com cascata. Guarda a imagem como BLOB e seu tipo MIME, ou uma reserva temporária de geração. |
| `configuracao_local` | PK `chave`. Persiste a chave de assinatura da sessão quando ela não é fornecida no ambiente. |
| `tentativa_login` | PK `origem`. Guarda a contagem da janela atual de login por endereço de origem. |
| `sugestao_diaria` | PK composta `(id_usuario, dia)`. FK `id_usuario`. Versão das regras, reserva, prazo e resultado JSON. |
| `receita_salva` | PK composta `(id_usuario, id_receita)`. FKs para usuário e para a versão pela tripla `(id_usuario, id_receita, id_versao)`. |
| `nao_gosta`, `restricao`, `usuario_restricao`, `observacao` | Tabelas legadas mantidas para migração. A interface atual usa `observacao_culinaria`. |

Cada conta tem no máximo uma versão salva por identidade de receita. Excluir uma conversa remove seus pedidos e tentativas. A versão guardada na coleção permanece consultável. O estoque registrado no card fica no JSON da resposta e permanece disponível mesmo se a quantidade atual mudar. A análise por imagem ainda não possui tabelas próprias.
