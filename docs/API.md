# API do V.Chef

A interface React usa a API Flask no mesmo endereço local. Envie JSON nas operações com corpo. Preserve o cookie de sessão. Para escritas, envie `X-CSRF-Token` com o valor da sessão atual.

## Sessão

| Método e rota | Entrada e resultado |
| --- | --- |
| `GET /api/auth/csrf` | Retorna `{"csrf_token":"..."}` e inicia a sessão anônima quando necessário. |
| `GET /api/demo/login` | Retorna `email` e `senha` fictícios no modo de demonstração em loopback. Fora desse modo, retorna 404. |
| `POST /api/auth/login` | Recebe `email` e `senha`, com o token anônimo. Retorna `perfil` e um novo `csrf_token`. |
| `GET /api/me` | Retorna `id`, `nome`, `email` e `tema`. |
| `PATCH /api/me` | Atualiza `nome`, `email` ou `tema` (`claro` ou `escuro`). Retorna o perfil atualizado. |
| `POST /api/auth/logout` | Encerra a sessão e retorna 204. |

## Chat

| Método e rota | Resultado |
| --- | --- |
| `GET /api/conversas` | Lista as conversas da conta por atividade recente. Cada item contém `id` e `titulo`. |
| `GET /api/conversas/{id}` | Retorna `id`, `titulo`, `use_pantry` e `mensagens`. Cada mensagem traz `id`, `texto`, `resultado`, `generation_id`, `status` e `erro`. |
| `PATCH /api/conversas/{id}` | Recebe `titulo`, `use_pantry` ou ambos e retorna o resumo atualizado. |
| `DELETE /api/conversas/{id}` | Exclui a conversa e suas mensagens e retorna 204. As receitas da coleção continuam acessíveis. |
| `POST /api/mensagens` | Inicia uma tentativa em NDJSON ou retorna o estado de um envio já registrado. |
| `POST /api/geracoes/{id}/cancelar` | Retorna `generation_id` e o `status` que prevaleceu. |
| `GET /api/sugestoes-do-dia` | Retorna resultado do tipo `recipes`. Retorna 202 com `{"status":"pending"}` se a geração estiver em andamento. |

Exemplo de primeiro envio:

```json
{"client_request_id":"pedido-001","text":"Sugira receitas de arroz","use_pantry":true}
```

Em conversa existente, use `conversation_id`. A opção de despensa vem então da conversa. Para refazer o último pedido cancelado, interrompido ou com falha, envie `conversation_id`, `retry_message_id` e um novo `client_request_id`, sem `text`. Um reenvio com o mesmo ID devolve HTTP 200 em JSON com `conversation_id`, `message_id`, `generation_id` e `status`.

```jsonl
{"type":"started","conversation_id":"conv-1","message_id":1,"generation_id":"gen-1"}
{"type":"text_delta","generation_id":"gen-1","text":"Use uma frigideira quente."}
{"type":"completed","generation_id":"gen-1","assistant_message_id":"gen-1","result":{"type":"text","text":"Use uma frigideira quente."}}
```

O cliente deve ler linhas completas em UTF-8, pois os trechos de transporte podem dividir uma linha. Depois de `started`, o desfecho vem como `completed`, `failed`, `cancelled` ou `interrupted`. `failed` inclui `error`. Em uma desconexão, consulte a conversa para recuperar o resultado oficial. Cancelar descarta respostas tardias quando o cancelamento vence a gravação.

Um resultado de receita tem `type: "recipes"`, `receitas` e `aviso` opcional. Nas novas respostas de receita, `convite` contém a pergunta sobre as opções exibida após os cards. Nas respostas em texto, o convite para gerar uma receita aparece no fim de `text` no evento terminal. Cada card inclui `recipe_id`, `version_id`, `title`, `category`, `prep_minutes`, `difficulty`, `yield`, `description`, `image_ref`, `ingredients`, `steps`, `pantry` e `saved_version_id`. Cada ingrediente tem `name`, `display`, `quantity` e `unit`. Com a despensa ativa, `pantry` guarda `compared_at`, `missing` e `needs_review` da data do pedido.

## Despensa, observações e coleção

| Método e rota | Entrada e resultado |
| --- | --- |
| `GET /api/despensa` | Lista itens com `id`, `nome`, `quantidade`, `categoria`, `unidade` e `emoji`. |
| `POST /api/despensa` | Recebe `nome`, `quantidade` e `unidade`, com `categoria` e `emoji` opcionais. Retorna 201 com o item, inclusive em uma soma. |
| `PATCH /api/despensa/{id}` | Recebe os campos de um item ou `{"ajuste":1}` ou `{"ajuste":-1}`. Retorna o item atualizado. |
| `DELETE /api/despensa/{id}` | Remove o item e retorna 204. |
| `GET /api/observacoes` | Retorna `observacoes` e `versao_obrigatorias`, a revisão de toda a lista. |
| `PUT /api/observacoes` | Substitui o conjunto em uma transação. Cada item recebe `categoria` (`restricao`, `nao_gosta`, `preferencia`), `texto` e `prioridade` (`obrigatoria`, `flexivel`). |
| `GET /api/receitas-salvas` | Lista cards com `saved_at`. Aceita `busca`, `categoria` e `ordem` (`recentes`, `nome`, `tempo`). |
| `PUT /api/receitas-salvas/{recipe_id}` | Recebe `{"version_id":"..."}` e retorna o card salvo. Repetir a mesma versão preserva a data original. |
| `DELETE /api/receitas-salvas/{recipe_id}` | Remove o vínculo de salvo e retorna 204. |

Na despensa, as unidades canônicas são `un`, `g`, `kg`, `ml` e `l`. A confirmação de uma observação obrigatória nova exige uma exclusão reconhecida. A resposta das observações expõe `ingrediente_excluido` quando há uma correspondência.

## Imagem do prato

| Método e rota | Resultado |
| --- | --- |
| `GET /api/receitas/versoes/{version_id}/imagem` | Retorna `habilitada` e `url` da imagem existente ou `null`. |
| `POST /api/receitas/versoes/{version_id}/imagem` | Sem corpo. Gera uma imagem no Workers AI ou devolve a imagem já guardada. Requer CSRF. |
| `GET /api/receitas/versoes/{version_id}/imagem/arquivo` | Retorna a imagem JPEG ou PNG da versão. |

As rotas exigem sessão e acesso à versão. A interface envia o POST automaticamente para cards próximos da área visível que ainda precisam de imagem. O POST pode retornar `409` durante outra geração ou nos cinco minutos após uma falha, `502` se o provedor falhar ou `503` sem configuração. O card reserva espaço durante a geração e usa a imagem padrão em caso de falha.

## Erros e compatibilidade

```json
{"error":{"code":"invalid_csrf","message":"Recarregue a página e tente novamente."}}
```

`401` indica sessão ausente ou credenciais inválidas, `403` indica CSRF inválido, `404` indica recurso inexistente ou indisponível para a conta, `409` indica conflito de estado e `422` indica dados inválidos. Sugestões podem retornar `503` quando a geração estiver indisponível. Falhas após abrir o streaming aparecem no evento terminal.

O `PUT /api/observacoes` exige a revisão `versao_obrigatorias` obtida na última consulta. Uma revisão desatualizada retorna `409`. Qualquer alteração na lista invalida as sugestões diárias daquela conta.

A lista de conversas aceita `limite` de 1 a 100 e `deslocamento`. A consulta de uma conversa retorna as 50 mensagens mais recentes e sinaliza páginas anteriores com `mais_antigas`. Use `antes` com o ID da primeira mensagem da página para buscar as anteriores. Reutilizar o identificador de envio com um corpo diferente retorna `409`.

Requisições acima de 256 KiB retornam `413` quando o corpo é lido. O login aceita até vinte tentativas por origem em cada janela de cinco minutos. Ao atingir o limite, retorna `429` e `Retry-After`.

As rotas de compatibilidade da despensa `POST /api/despensa/{id}/aumentar` e `/diminuir` continuam disponíveis. O frontend legado redireciona ao React. A integração local da análise nutricional usa as rotas abaixo.


## Análise nutricional com J3

As operações exigem sessão. Escritas exigem `X-CSRF-Token`. Os identificadores das análises são distintos dos identificadores internos do J3. Para recursos de outra conta, a API responde com `404`.

| Operação | Rota e corpo |
|---|---|
| Iniciar | `POST /api/analises-nutricionais` com multipart `foto` e `modo` (`rapida` ou `detalhada`). |
| Consultar | `GET /api/analises-nutricionais/{id}`. |
| Rodar o outro modo | `POST /api/analises-nutricionais/{id}/modos` com JSON `{"modo":"detalhada"}` ou `{"modo":"rapida"}`. |
| Catálogo | `GET /api/analises-nutricionais/catalogo`. |
| Revisar | `PUT /api/analises-nutricionais/{id}/revisao` com `escolhas` e `excluidos`. Uma escolha tem `group_id`, `source_record_id`, `mass_g` e, para associação manual, `motivo_correcao`. |
| Salvar | `POST /api/analises-nutricionais/{id}/salvar`. Persiste resultados e remove arquivos temporários. |
| Listar análises salvas | `GET /api/analises-nutricionais`. |
| Descartar | `DELETE /api/analises-nutricionais/{id}`. |

O estado reúne `rapida`, `detalhada` e `refeicao`. A estimativa da CNN e a soma TACO têm representações independentes. O modo detalhado devolve grupos e identificadores candidatos do catálogo. O cálculo é feito no motor após a confirmação do alimento, preparo e massa.
