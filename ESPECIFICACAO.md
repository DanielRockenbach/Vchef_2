# Especificação técnica do V.Chef

**Versão 0.3 · Para revisão**

O V.Chef é um assistente culinário que gera receitas, responde a dúvidas de cozinha e adapta sugestões usando o contexto da conversa, a despensa e as observações alimentares. A entrega acadêmica será demonstrada no computador do apresentador em **27/11/2026 à noite**, com geração real de respostas. O aplicativo deve iniciar localmente com um único comando em Windows e Linux, após a instalação e a configuração inicial das dependências.

## 1. Escopo da entrega

O escopo inclui login com conta de demonstração, chat, sugestões do dia, histórico, despensa, observações, receitas salvas, configurações e modos claro e escuro. A demonstração tem como foco desktop e notebook. O tema terracota fica previsto como paleta selecionável em uma versão futura.

A análise nutricional por imagem é uma integração em desenvolvimento. As partes independentes dos modelos podem ser preparadas agora. A disponibilização da funcionalidade e sua demonstração com fotos reais dependem da validação dos modelos, do pipeline e dos contratos. Até a integração ser validada, o atalho no chat abre uma página com aviso de desenvolvimento.

O percurso principal da demonstração começa no login da conta fictícia. O usuário entra, consulta as sugestões do dia, cadastra um ingrediente pelo painel rápido, adiciona uma observação e pede receitas com a opção de despensa ativa. A resposta destaca o que falta comprar. O usuário salva uma receita, encontra o card na coleção e reabre a conversa pelo histórico. Alterar a aparência, sair e entrar novamente demonstra a persistência das preferências e do conteúdo.

A entrega contempla o escopo marcado no questionário, incluindo edição de título, exclusão de conversa com confirmação, resposta progressiva e cancelamento, além de busca, filtros e ordenação na coleção.

## 2. Arquitetura e migração

O código atual usa Flask, Jinja, JavaScript e SQLite. O chat envia dados para `POST /mensagem`, o Gemini é instanciado na importação, e a despensa e as preferências operam com um usuário fixo. A nova interface será publicada com todas as telas React juntas, com as rotas atualizadas na mesma entrega.

| Camada | Tecnologia e responsabilidade |
| --- | --- |
| Interface | React com TypeScript, Vite para desenvolvimento e build, React Router para as telas e Lucide React para ícones. CSS com variáveis de tema e componentes reutilizáveis. |
| API | Flask em Python, Flask-Login para sessão e Pydantic para validar requisições, respostas externas e estruturas entregues à interface. |
| Serviços | Regras de conversa, geração, sugestões diárias, despensa, observações, receitas salvas e conta. Adaptadores específicos traduzem as respostas de Gemini e NVIDIA para o contrato interno. |
| Persistência | SQLite, com migrações versionadas e transações para alterações relacionadas. Toda operação com dados particulares é limitada ao usuário autenticado. |

Frontend e backend permanecem no mesmo repositório. A proposta de execução local é servir o build do React e a API no mesmo endereço pelo Flask. O comando de demonstração inicia ambos como uma aplicação, e um fluxo de desenvolvimento pode usar o servidor do Vite com proxy para a API. O processo de inicialização informa se a geração está disponível, e as telas que usam apenas dados locais continuam acessíveis caso falte a configuração do provedor.

### Responsabilidades entre as camadas

- **React.** Controla navegação, formulários e estados de interface, como painel aberto, filtro selecionado e mensagem em digitação. Lê da API os dados persistentes e atualiza a tela após confirmação do servidor.
- **Flask.** Identifica o usuário pela sessão, valida o formato da requisição e chama o serviço correspondente. A mesma regra de acesso vale para a navegação normal, links diretos e chamadas feitas fora da interface.
- **Serviços.** Aplicam as regras do V.Chef, como comparar quantidades, decidir se uma geração pode ser concluída e determinar qual versão está salva. Usam modelos de dados comuns às duas integrações de IA.
- **Adaptadores de IA.** Enviam contexto ao provedor configurado, interpretam a resposta e traduzem falhas para estados entendidos pela API. O frontend usa o mesmo contrato após a troca de provedor.
- **Persistência.** Gerencia conexões, consultas, integridade e transações. Operações que gravam conteúdo relacionado, como uma mensagem de resposta e seus cards, confirmam todas as alterações em conjunto.

### Execução local

As dependências de Python e Node devem estar documentadas. A configuração local define, no mínimo, o caminho do banco, o modo de demonstração, o provedor, o identificador do modelo e as credenciais do servidor. O comando único é o ponto de entrada da apresentação após o preparo inicial. Deve servir o build, aplicar as migrações previstas e informar o endereço local ou a causa de uma falha de inicialização. A sintaxe do comando será definida no plano de execução.

Links diretos de páginas React são resolvidos pelo roteador mesmo após recarregar a aba. Rotas da API usam seu prefixo próprio e retornam respostas de API também quando o caminho não existe.

## 3. Interface e navegação

| Tela | Comportamento esperado |
| --- | --- |
| Login | Primeira tela quando não houver sessão. Exibe os campos fictícios da conta de teste preenchidos e aguarda **Entrar**. |
| Chat | Abre uma conversa nova quando o usuário entra ou inicia uma nova visita autenticada. Exibe até três mini cards de sugestões do dia e o campo de mensagem. |
| Conversa existente | A URL identifica a conversa. O histórico reabre mensagens e cards já registrados, sem nova chamada ao modelo. |
| Despensa | Página completa com busca, filtros por categoria, cadastro, edição e ajuste de quantidades. |
| Observações | Página com ícone de caderno na navegação. Reúne restrições alimentares, alimentos indesejados e preferências de dieta ou preparo. |
| Receitas salvas | Página própria com cards, busca, filtros por categoria, ordenação e acesso aos detalhes. |
| Configurações | Seções **Conta** e **Aparência**. Permite editar nome e e-mail e escolher o modo visual. |

A barra lateral começa recolhida e pode expandir ao passar o mouse, entrar com foco pelo teclado ou acionar o botão. Um alfinete mantém a barra aberta. **Nova conversa** fica no topo. **Histórico de conversas** é um cabeçalho, seguido dos títulos clicáveis em ordem de atividade mais recente. **Receitas salvas**, com bandeirinha, fica abaixo do histórico. **Despensa** e **Observações** aparecem no rodapé.

O menu do perfil mostra nome, e-mail, **Configurações** e **Sair**. Ao lado do perfil, o botão de sol e lua alterna o modo visual. O padrão é claro, em creme e oliva. O escuro usa oliva escuro e texto claro. A escolha acompanha a conta. No chat, **Usar minha despensa** e **Adicionar ingrediente** ficam centralizados abaixo do campo de mensagem.

### Estados e interações

| Situação | Comportamento |
| --- | --- |
| Barra recolhida | Exibe os ícones das ações e da navegação. Expandir revela os rótulos e os títulos. O controle de abrir e o alfinete também funcionam pelo teclado. |
| Barra expandida temporariamente | Mantém o conteúdo visível enquanto houver foco ou interação dentro da barra. Selecionar uma conversa abre seu conteúdo no chat. |
| Barra fixada | Continua aberta ao navegar entre as telas. A proposta para uma nova visita é voltar ao estado recolhido. |
| Perfil aberto | O menu fecha ao sair dele ou acionar Escape. **Configurações** abre a página correspondente. **Sair** encerra a sessão. |
| Painel rápido da despensa | Abre sobre o chat, conserva a conversa na tela e devolve o foco ao botão de origem ao fechar. Em caso de falha, mantém os campos para correção. |
| Lista vazia | Histórico sem conversas, despensa vazia e coleção vazia têm mensagens e ações apropriadas. Uma busca sem resultados indica que os filtros podem ser limpos. |
| Carregamento ou falha | A tela informa quando está buscando dados. Se a busca falhar, mostra a ação de tentar novamente e preserva o conteúdo anterior quando ainda for válido. |

Os dois temas usam os mesmos componentes. As variáveis de cor definem fundo, superfícies, texto, estados ativos, bordas e foco. A bandeirinha e o estado do alfinete também são distinguíveis por forma e rótulo. Diálogos de detalhe e confirmação mantêm a navegação por teclado.

## 4. Conta, sessão e dados iniciais

- A conta acadêmica é pré-cadastrada e começa com despensa, histórico, observações e receitas salvas vazios. A apresentação preserva as alterações feitas. O banco pode ser recriado fora do fluxo da interface.
- As credenciais exibidas são exclusivas da conta fictícia. O backend armazena o hash da senha e mantém as chaves do provedor exclusivamente na configuração do servidor. O preenchimento automático exige modo de demonstração ativo e servidor acessível somente pelo próprio computador, com escuta em `127.0.0.1` e sem publicação por proxy ou túnel. Fora desse modo, a rota de preenchimento automático retorna `404`.
- O login cria uma sessão de navegador. **Sair** encerra a sessão e volta ao login. A sessão é configurada sem a opção de lembrar o usuário entre sessões do navegador. Um novo login mantém os dados associados à conta.
- Alterar o e-mail atualiza o identificador usado para entrar, preservando o mesmo ID de usuário. O preenchimento automático da demonstração deve usar o e-mail atualizado. A edição de avatar fica fora do escopo atual.
- A API verifica a sessão e a propriedade dos recursos em todas as operações. Requisições autenticadas por cookie que alteram dados recebem proteção contra CSRF. O cenário de URL compartilhada fica condicionado a isolamento entre demonstrações.

### Fluxo de conta

1. Ao carregar o aplicativo, o React consulta a sessão. Sessão ausente ou expirada leva ao login. Em uma instalação local com modo de demonstração habilitado, o formulário recebe as credenciais fictícias da conta atual.
2. O usuário confirma **Entrar**. O Flask valida as credenciais, cria a sessão e retorna o perfil e o modo de aparência. Credenciais inválidas mantêm o formulário disponível.
3. Em **Configurações**, o usuário edita nome e e-mail. O servidor valida o formato do e-mail e verifica sua unicidade antes de gravar. Uma atualização inválida preserva o perfil salvo e indica o campo que precisa de correção.
4. Após salvar um novo e-mail, o perfil e os próximos logins usam esse endereço. Histórico, despensa, observações e receitas continuam ligados ao ID estável da conta.
5. **Sair** encerra a sessão e limpa os dados de conta mantidos na interface. Ao reabrir o navegador em uma nova sessão, o aplicativo pede login. As credenciais fictícias continuam sendo preenchidas no ambiente local de demonstração.

## 5. Chat e sugestões do dia

### Conversas

- **Nova conversa** abre uma tela vazia com sugestões. Abrir o detalhe de uma sugestão deixa o histórico como está. A conversa é criada quando a primeira mensagem válida é enviada. O título inicial é uma abreviação dessa mensagem.
- O usuário pode renomear e excluir conversas pelo histórico na barra lateral. A exclusão pede confirmação. Trocar de tela, sair da conta e começar outra conversa preservam as conversas anteriores.
- Ao voltar da Despensa ou de Observações, o usuário reencontra a conversa em andamento. O texto ainda em edição fica restrito à tela atual. Mensagens enviadas e respostas concluídas permanecem no banco.
- O agente responde sobre receitas, substituições e técnicas de cozinha. Pedidos de ideias, pedidos específicos e adaptações têm como meta três cards ou variações, sujeitos às verificações de restrições obrigatórias. Perguntas simples recebem texto curto. Para uma adaptação, o Flask inclui o contexto da mesma conversa e a receita referenciada quando identificável.

| Ação | Resultado esperado |
| --- | --- |
| Enviar mensagem vazia | O campo indica que é preciso digitar um pedido. Nenhuma conversa é criada. |
| Enviar o primeiro pedido válido | O Flask cria a conversa e registra a mensagem em uma transação, antes de iniciar a geração. A URL passa a apontar para a conversa criada. |
| Pedir ideias, uma receita específica ou adaptação | Buscar três opções relacionadas ao pedido e aplicar as verificações de restrições antes de exibir os cards. Uma referência como “a segunda receita” usa a ordem dos últimos cards relevantes na mesma conversa. |
| Fazer uma pergunta simples | Responder brevemente em português, com contexto recente quando necessário. |
| Fazer um pedido fora de escopo | Explicar brevemente que o assistente responde sobre receitas, substituições e técnicas de cozinha. |
| Renomear | Validar título não vazio e atualizar o texto no histórico sem mudar a URL. |
| Excluir | Pedir confirmação. Ao excluir a conversa aberta, voltar ao chat novo. A coleção de receitas salvas continua disponível. |
| Navegar e voltar ao chat | Recuperar a conversa da visita atual e os dados persistidos. Um rascunho ainda não enviado pode ser descartado ao sair da tela. |

### Sugestões do dia

- Buscar três sugestões reais por conta e por dia e reaproveitá-las nas novas conversas daquele dia. Considerar gostos, restrições e estoque da despensa no momento da geração.
- As referências iniciais são **Clássica**, **Vegetariana ou vegana** e **Sem lactose e sem glúten**. Ajustar os rótulos quando as regras da conta exigirem outras combinações. Todas as sugestões devem considerar as observações obrigatórias, com prioridade para as restrições configuradas também no terceiro card.
- Ao clicar em um card, abrir os detalhes da receita. A imagem é carregada automaticamente quando o card se aproxima da área visível, tanto nas sugestões do dia quanto no chat e na coleção. A bandeirinha continua disponível nas duas origens.
- Se o modelo estiver indisponível, informar a falha e permitir nova tentativa. A banca utiliza geração real.

Como regra proposta, a data das sugestões segue o fuso configurado para a demonstração, inicialmente `America/Sao_Paulo`. A primeira abertura da conta no dia solicita o conjunto ao provedor. Recarregar ou abrir outra conversa reutiliza o conjunto válido. A alteração de uma observação obrigatória invalida as sugestões que possam ter ficado incompatíveis. Alterações na despensa entram imediatamente nos pedidos do chat e no próximo conjunto diário. Essa política de renovação fica para revisão.

### Integração com modelos e resposta progressiva

Gemini é a referência já integrada. NVIDIA Build com Nemotron 3.5 Lightning é o segundo candidato. O provedor será configurável no Flask e escolhido após comparar os mesmos casos de teste em português. A avaliação considera latência, JSON válido, contexto em adaptações, observações alimentares e cota gratuita suficiente no ambiente acadêmico.

O contrato interno distingue `text` de `recipes`. Dúvidas recebem orientação em texto e um convite para gerar uma receita sobre o assunto. Pedidos de receita, adaptações e confirmações como “gere” com contexto recebem cards, com uma introdução opcional e uma pergunta sobre o que a pessoa achou das opções. Se o provedor devolver receitas em texto, o backend tenta obter o formato estruturado antes de responder. Uma receita tem identidade, título, categoria, tempo, dificuldade, rendimento, descrição, ingredientes, passos e referência de imagem. Quando a comparação com a despensa estiver ativa, o retorno inclui os itens faltantes. Pydantic valida a resposta completa antes de salvar ou exibir os cards.

### Imagens ilustrativas dos pratos

- O card pode ser aberto enquanto a ilustração está na fila. A geração é automática e a interface enfileira um pedido por vez por aba. O Flask gera com Cloudflare Workers AI e FLUX.1 Schnell usando o título e os ingredientes da receita. As credenciais ficam no servidor.
- O Flask guarda a imagem no SQLite pelo `version_id`, conforme a migração 006. Recarregar a página ou encontrar a versão na coleção reaproveita o arquivo salvo. Uma adaptação com nova versão pode receber uma nova imagem. A sessão só pode consultar ou gerar imagens das próprias versões.
- Durante a espera, o card reserva espaço para a imagem. Se o provedor estiver indisponível ou falhar, o card mantém a imagem padrão. Após falha de geração, uma nova visita ao card pode solicitar outra tentativa passados cinco minutos.

A interface mostra texto progressivamente. Para receitas, exibe o estado de geração até receber os cards validados. A ação **Cancelar** interrompe a apresentação da resposta e solicita o cancelamento ao backend. O Flask interrompe o consumo da resposta externa quando possível e descarta resultados tardios de uma solicitação já cancelada. O pedido permanece no histórico e pode ser reenviado. A interface impede envios duplicados durante uma geração e permite tentar novamente em caso de falha.

Uma tentativa passa de `pending` para `streaming` e termina em `completed`, `failed`, `cancelled` ou `interrupted`. Ao recarregar, respostas concluídas vêm do histórico. Se o processo responsável reiniciar ou a geração exceder seu prazo de execução configurado, a tentativa sem resultado confirmado passa para `interrupted`, libera a conversa e é exibida como **Interrompida**. A ação **Tentar novamente** cria uma nova tentativa para a mesma mensagem salva. Um resultado tardio de uma tentativa interrompida é descartado. A decisão entre concluir e cancelar é registrada de forma atômica. Se o resultado já tiver sido gravado quando o cancelamento chegar, a API informa que a tentativa terminou e conserva a resposta. Se o cancelamento vencer, a resposta tardia é descartada.

O comparativo Gemini–Nemotron usa entradas representativas da banca: pergunta curta de técnica, pedido de três receitas, adaptação da segunda opção e pedido com estoque insuficiente e uma exclusão alimentar. Registrar modelo, resultado, latência até o primeiro trecho de texto ou até o card validado e motivo de falha. Confirmar a geração real e a cota no computador e na conta usados para apresentar.

## 6. Despensa e Observações

- O painel rápido pede **nome, quantidade e unidade**. Salva na mesma despensa usada pela página completa. Para ingredientes novos, a proposta é usar **Outros** como categoria inicial, editável pela página completa.
- O Flask valida nomes, quantidades positivas e unidades. Para um ingrediente já existente, soma quantidades apenas quando as unidades forem compatíveis. As comparações convertem unidades equivalentes, como g e kg. Se a unidade exigir informação que o sistema não possui, como converter unidades de um alimento em gramas, a interface informa que a quantidade precisa ser conferida.
- **Usar minha despensa** fica ativo naquela conversa até ser desativado. Cada pedido lê o estoque atualizado. As sugestões podem incluir itens faltantes e indicam o que comprar, considerando nomes, quantidades e unidades. A geração das sugestões do dia considera o estoque mesmo antes do primeiro pedido.
- Cada observação usa um seletor **Obrigatória / Flexível**. As obrigatórias orientam filtros e verificações possíveis sobre os ingredientes. As flexíveis orientam a preferência. A interface diferencia recomendação do agente de verificação de ingredientes quando houver restrições alimentares. Alterações nas observações são salvas em uma transação.

### Comparação de estoque

1. Registrar o nome de exibição e uma forma normalizada para comparação. Preservar a quantidade e a unidade selecionada pelo usuário.
2. Estruturar cada ingrediente da receita de forma que o Flask consiga comparar o nome, a quantidade e a unidade quando houver medida explícita. Ingredientes “a gosto” continuam visíveis no preparo.
3. Calcular o déficit pela diferença entre o pedido e o estoque em unidades compatíveis. Uma receita que pede 300 g de arroz com 0,2 kg na despensa mostra **Faltam 100 g de arroz**. Um ingrediente ausente vai para a lista de compras com a quantidade solicitada, quando disponível.
4. Exibir separadamente itens com medida ou identidade incerta como **Conferir quantidade ou unidade**. O estoque permanece igual ao consultar ou salvar uma receita. A comparação feita para uma resposta é gravada junto aos dados do card com a data de referência. Ao reabrir o histórico, o V.Chef mostra a comparação original sob o rótulo **Estoque no momento do pedido**. Pedidos novos consultam a despensa atual.

No cadastro, uma duplicata com unidade compatível atualiza a quantidade em uma única transação. Uma unidade incompatível gera mensagem de correção. Os ajustes da página completa impedem saldo negativo e a remoção de um item é acessível como ação explícita.

### Cadastro e uso das observações

Cada item possui texto, categoria e prioridade. A tela permite adicionar, editar e remover itens. O backend mantém o conjunto anterior quando algum item do envio for inválido. As observações prevalecem sobre o estoque informado ao modelo. As obrigatórias são condições e eliminam cards com conflito ou verificação inconclusiva. Para restrições flexíveis reconhecidas, o backend prioriza opções sem conflito, tenta substituições e avisa quando precisa usar opções com conflito. Se o chat não conseguir validar três cards, oferece nova tentativa. As sugestões diárias podem mostrar um conjunto parcial validado.

## 7. Receitas salvas

A bandeirinha fica no canto da imagem dos cards de sugestões do dia e do chat. Ela muda de contorno para preenchida ao salvar, com rótulo acessível para os dois estados. O mesmo estado aparece em todos os cards com a mesma identidade de receita.

A coleção guarda uma versão completa da receita, com ingredientes e preparo consultáveis diretamente. Salvar uma adaptação de uma receita já presente substitui a versão da coleção. As mensagens antigas preservam as versões que foram exibidas no chat. O usuário pode remover uma receita pela bandeirinha ou pela coleção, sem apagar a conversa.

A página lista cards com foto, nome, tempo e categoria. Permite busca pelo nome, filtro por categoria e ordenação. A proposta é oferecer **Mais recentes**, **Nome** e **Tempo de preparo**. Os detalhes mostram os ingredientes e o modo de preparo.

### Identidade e versões

| Situação | Efeito na coleção |
| --- | --- |
| Salvar receita pela primeira vez | Criar uma entrada para a identidade e apontá-la para a versão exibida no card. |
| Salvar a mesma versão novamente | Manter a entrada existente. Reenvios da operação não criam duplicatas. |
| Salvar uma adaptação da receita | Atualizar a entrada para a versão adaptada. A proposta é mostrar uma ação **Salvar esta versão** quando o card representa uma versão diferente da que está na coleção. |
| Abrir um card antigo no histórico | Mostrar a versão original daquela mensagem. A bandeirinha indica que a identidade está na coleção e o detalhe informa quando a versão salva é diferente. |
| Remover da coleção | Remover o vínculo de salvo e atualizar os cards que representam a mesma identidade. O histórico continua disponível. |

A identidade é atribuída pelo serviço, e adaptações relacionadas mantêm vínculo com a receita de origem quando essa referência estiver clara. Receitas distintas podem ter o mesmo título. A busca, o filtro e a ordenação podem ser combinados. Tempo de preparo indisponível aparece após os tempos conhecidos na ordenação por duração.

## 8. Contrato proposto da API

Os nomes abaixo são propostos para a revisão da especificação. Todas as rotas de dados particulares usam a identidade obtida da sessão.

| Recurso | Rotas e comportamento |
| --- | --- |
| Sessão e conta | `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/me`, `PATCH /api/me`. Login, sessão atual, perfil e aparência. |
| Conta de demonstração | `GET /api/demo/login`, habilitada apenas nas condições de acesso local da seção 4. Fornece o e-mail atual e a senha fictícia configurada para preencher o formulário. |
| Sugestões | `GET /api/sugestoes-do-dia`. Retorna até três sugestões verificadas para a conta e um aviso quando o conjunto estiver incompleto ou indisponível. |
| Conversas | `GET /api/conversas`, `GET/PATCH/DELETE /api/conversas/{id}`. Lista, recupera, renomeia e exclui. O `PATCH` também atualiza a opção de usar a despensa. |
| Mensagens | `POST /api/mensagens`. Recebe texto, ID opcional de conversa e opção de despensa para conversa nova. Cria a conversa no primeiro envio e transmite eventos de início, texto parcial, resultado final, falha ou cancelamento. |
| Cancelamento | `POST /api/geracoes/{id}/cancelar`. Solicita cancelamento de uma geração da conta autenticada. |
| Despensa | `GET/POST /api/despensa`, `PATCH/DELETE /api/despensa/{id}`. Listagem, cadastro, edição, ajuste de quantidade e remoção. |
| Observações | `GET/PUT /api/observacoes`. Consulta e substituição validada do conjunto de observações. |
| Receitas salvas | `GET /api/receitas-salvas`, `PUT/DELETE /api/receitas-salvas/{id}`. Lista com busca, filtro e ordenação e atualiza o estado de salvo por identidade de receita. |

A API usa códigos HTTP adequados para erros de autenticação, validação e indisponibilidade. Falhas durante o streaming seguem pelo próprio fluxo de eventos. Mensagens para o usuário descrevem o estado da operação e podem ser exibidas sem expor detalhes internos do servidor.

### Convenções propostas

- A API recebe JSON nas operações de cadastro e atualização. Sucessos retornam a representação atualizada quando a interface precisa dela. Exclusão e logout podem retornar `204`.
- IDs em URLs e respostas são identificadores estáveis. O ID do usuário vem da sessão e é verificado no acesso a conversas, gerações, receitas e outros registros.
- Erros de validação informam os campos quando aplicável. O cliente usa `error.code` para decidir o tratamento e `error.message` para informar a pessoa.

| HTTP | Uso previsto |
| --- | --- |
| `400` | Corpo ausente ou JSON inválido. |
| `401` | Credenciais inválidas ou ausência de sessão. |
| `403` | Operação rejeitada pela proteção contra CSRF. |
| `404` | Recurso inexistente ou indisponível para aquela conta. |
| `409` | Conflito de estado, como e-mail em uso ou geração concorrente na mesma conversa. |
| `422` | Os campos têm estrutura válida, mas algum valor viola uma regra, como quantidade zero. |
| `503` | Provedor indisponível em uma operação que ainda pode retornar um status HTTP. |

Exemplo de erro de entrada:

```json
{
  "error": {
    "code": "invalid_quantity",
    "message": "Informe uma quantidade maior que zero.",
    "fields": ["quantity"]
  }
}
```

### Envio de mensagem e eventos

O exemplo abaixo inicia uma conversa. Em uma conversa existente, o cliente envia o `conversation_id`, e a API consulta a opção de despensa persistida. Um `client_request_id` estável identifica o envio. A repetição do mesmo envio por falha de rede devolve HTTP `200` com um resumo JSON da tentativa existente, incluindo `conversation_id`, `message_id`, `generation_id` e `status`. O frontend consulta a conversa indicada para recuperar o resultado confirmado ou acompanhar o estado da tentativa. O reenvio preserva a mensagem e a tentativa originais, inclusive quando o cliente perdeu o evento `started`. Uma nova tentativa solicitada pelo usuário usa um novo ID e, quando estiver refazendo a mesma mensagem, envia `retry_message_id` em lugar de um novo texto.

```json
{
  "client_request_id": "req-001",
  "conversation_id": null,
  "text": "O que posso preparar com o arroz que tenho?",
  "use_pantry": true
}
```

Formato de transporte proposto para revisão: resposta HTTP em fluxo com um objeto JSON por linha (NDJSON). O primeiro evento fornece os IDs para a interface atualizar a URL e habilitar o cancelamento. Um evento terminal encerra a tentativa. As linhas a seguir ilustram uma resposta curta:

```jsonl
{"type":"started","conversation_id":"conv-001","message_id":"msg-001","generation_id":"gen-001"}
{"type":"text_delta","generation_id":"gen-001","text":"Você pode preparar "}
{"type":"text_delta","generation_id":"gen-001","text":"um arroz de frigideira."}
{"type":"completed","generation_id":"gen-001","assistant_message_id":"msg-002","result":{"type":"text","text":"Você pode preparar um arroz de frigideira."}}
```

Para um pedido de receitas, o evento `completed` carrega `result.type = "recipes"` e até três receitas validadas, com um aviso quando o conjunto estiver incompleto. Se nenhuma sugestão for compatível, o fluxo retorna `failed` com um código que identifica a indisponibilidade. `failed` inclui código e mensagem de erro. `cancelled` indica que o usuário cancelou a tentativa. `interrupted` indica que a geração perdeu o processo responsável ou excedeu o prazo configurado. Ambos preservam o pedido sem gravar uma resposta parcial. O resultado terminal de sucesso só é enviado depois de confirmar a gravação da mensagem e das receitas. Se o cliente perder a conexão antes desse evento, a consulta da conversa é a fonte do resultado e do estado da tentativa.

### Representação de receita

Exemplo de um card dentro do resultado do chat com a opção de despensa ativa:

```json
{
  "recipe_id": "rec-001",
  "version_id": "ver-001",
  "title": "Arroz de frigideira",
  "category": "Vegetariana",
  "prep_minutes": 20,
  "difficulty": "fácil",
  "yield": "2 porções",
  "description": "Arroz salteado com legumes.",
  "image_ref": "chat-placeholder",
  "ingredients": [
    {"name": "arroz", "quantity": 300, "unit": "g", "display": "300 g de arroz"},
    {"name": "cenoura", "quantity": 1, "unit": "un", "display": "1 cenoura"}
  ],
  "steps": ["Prepare o arroz.", "Salteie a cenoura e misture com o arroz."],
  "pantry": {
    "compared_at": "2026-11-27T19:00:00-03:00",
    "missing": [{"name": "arroz", "quantity": 100, "unit": "g"}],
    "needs_review": []
  },
  "saved_version_id": null
}
```

Quando houver um ingrediente sem medida precisa, a descrição de exibição permanece disponível e a quantidade estruturada pode ser nula. Fora da comparação de estoque, `pantry` pode ser nulo. No histórico, `pantry` representa o estoque comparado no momento do pedido. `saved_version_id` representa a versão atualmente na coleção da conta, quando existir. Para salvar, `PUT /api/receitas-salvas/{id}` identifica a receita e recebe o `version_id` escolhido. O Flask confere se aquela versão pertence à receita e está disponível para a conta.

## 9. Modelo de dados e migração

| Entidade | Dados e vínculos essenciais |
| --- | --- |
| Usuário | ID, nome, e-mail único, hash da senha e modo de aparência. |
| Conversa | Usuário, título, opção de usar despensa, datas de criação e última atividade. |
| Mensagem | Conversa, papel, texto ou referência às receitas, estado da geração e ordem. |
| Geração | Identificador, mensagem de origem e estado da tentativa. Permite associar o cancelamento à tentativa correta e impedir que o resultado tardio seja gravado. |
| Receita | Usuário, identidade, versão, dados completos e vínculo de origem quando aplicável. |
| Receita salva | Usuário, identidade da receita, versão escolhida e data de salvamento. Uma entrada por identidade na coleção da conta. |
| Sugestão diária | Usuário, data e conjunto de receitas da abertura do chat. |
| Despensa | Usuário, referência ou nome normalizado do ingrediente, categoria, quantidade e unidade. |
| Observação | Usuário, categoria, conteúdo e classificação **Obrigatória** ou **Flexível**. |

Mensagens e sugestões referenciam versões estáveis das receitas, e a coleção aponta para a versão escolhida. Receitas salvas continuam acessíveis após a exclusão da conversa de origem.

O `banco.db` atual recebe uma cópia antes da migração. A demonstração usa um novo banco inicializado vazio, além da conta fictícia. Registros antigos só entram por importação selecionada e explícita. Os dados persistem entre execuções normais da aplicação e podem ser recriados para a demonstração. A entrega inclui um diagrama com chaves e cardinalidades.

### Relacionamentos e integridade

```mermaid
erDiagram
    USUARIO ||--o{ CONVERSA : possui
    CONVERSA ||--o{ MENSAGEM : contem
    MENSAGEM ||--o{ GERACAO : registra
    USUARIO ||--o{ RECEITA : possui
    RECEITA ||--|{ VERSAO_RECEITA : tem
    MENSAGEM ||--o{ CARD_MENSAGEM : exibe
    VERSAO_RECEITA ||--o{ CARD_MENSAGEM : referencia
    USUARIO ||--o{ RECEITA_SALVA : guarda
    RECEITA ||--o{ RECEITA_SALVA : identifica
    VERSAO_RECEITA ||--o{ RECEITA_SALVA : seleciona
    USUARIO ||--o{ SUGESTAO_DIARIA : recebe
    SUGESTAO_DIARIA ||--o{ CARD_SUGESTAO : agrupa
    VERSAO_RECEITA ||--o{ CARD_SUGESTAO : referencia
    USUARIO ||--o{ ITEM_DESPENSA : cadastra
    USUARIO ||--o{ OBSERVACAO : define
```

- Cada conversa tem uma sequência de mensagens. Os cards de uma mensagem têm posição própria para preservar referências como **a segunda receita** mesmo após reabrir o histórico.
- As versões de receita são estáveis. A coleção é única por usuário e identidade de receita. A exclusão de uma conversa pode remover seus vínculos com mensagens e gerações, preservando versões que continuam referenciadas na coleção ou nas sugestões.
- A geração recebe um ID próprio e está vinculada ao pedido. Um identificador de envio único por conta distingue um reenvio técnico da mesma solicitação de uma nova tentativa pedida pelo usuário. A data limite registrada na tentativa permite reconciliar execuções que perderam o processo responsável.
- O conjunto ativo de sugestões tem uma referência por usuário e dia. Se ele precisar ser renovado por mudança de observações, versões usadas anteriormente continuam acessíveis enquanto houver referências válidas.
- A recriação dos dados de demonstração é um procedimento explícito. Inicializar ou reiniciar normalmente o aplicativo aplica migrações pendentes e mantém os registros já existentes.

## 10. Análise nutricional por imagem

**Referência** — Relatório de Visão Final de 26/11/2026. A análise tem página própria e atalho no chat quando disponibilizada. O usuário pode selecionar um arquivo ou usar a câmera de um celular compatível. Após o envio, pode escolher **Rápida** ou **Detalhada** e passar da rápida para a detalhada usando a mesma imagem e o mesmo `image_id`.

| Fluxo | Resultado |
| --- | --- |
| Rápida | C-IMAGE e C-GLOBAL. Estimativa de calorias totais em kcal pela CNN, sem exigir massa. Exibe indisponibilidade se a inferência falhar. |
| Detalhada | C-IMAGE, C-SEG, C-REVIEW, C-NUTRI e C-MEAL. O usuário revisa os alimentos e preparações sugeridos e informa a massa. A TACO fornece kcal, proteínas, carboidratos e gorduras para os itens com correspondência verificada e massa positiva confirmada. O total indica cobertura completa ou parcial. |

A estimativa global e o total da TACO são exibidos separadamente. O detalhado calcula cada nutriente por `valor_por_100g × massa_confirmada_g / 100`. Campo nutricional ausente permanece nulo. A segmentação sugere classes e regiões que podem ser agrupadas. A revisão humana confirma os itens e exige confirmação ou correção da classe `pork` conforme o catálogo da equipe. Falhas de um modo preservam um resultado válido do outro.

O original e a cópia PNG RGB normalizada, com orientação corrigida, ficam disponíveis durante processamento e revisão e são descartados ao concluir ou abandonar a análise. **Salvar análise** registra apenas os resultados, os itens confirmados, as massas e os avisos em uma área própria da conta. O compartilhamento com o chat será avaliado após a integração.

A preparação independente pode abranger a interface de seleção de imagem, a escolha de modo e os estados de carregamento, revisão, conclusão ou falha. A navegação pública depende da integração validada. Os adaptadores serão definidos a partir dos contratos versionados de C-IMAGE a C-MEAL e dos artefatos executáveis da equipe. A execução junto ao Flask ou em serviço separado será escolhida após medir latência e pico de memória com fotos reais no ambiente da banca.

### Preparação e condição de disponibilização

| Pode ser preparado com as dependências atuais | Depende dos artefatos e da validação da equipe |
| --- | --- |
| Componentes de seleção e prévia de foto, escolha de modo e estados da interface em desenvolvimento local. | Execução da CNN, emissão de resultados reais, segmentação com máscara e integração com o catálogo e os mapeamentos TACO. |
| Formulário de revisão que permite corrigir alimento e preparo e informar a massa. | Campos finais do adaptador de revisão, busca nutricional e validação com as taxonomias e os contratos aprovados. |
| Estrutura de apresentação para mostrar os dois resultados, avisos e dados ausentes. | Validação do fluxo real, abertura das entradas na navegação e apresentação à banca com fotografias reais. |

Os contratos internos versionados dos componentes são a referência para os adaptadores. Os caminhos locais usados pelo pipeline, como `image_path` e `mask_path`, ficam no backend. A interface recebe apenas as referências ou representações necessárias à revisão. Requisições para consultar uma imagem ou análise precisam respeitar a sessão e a propriedade do recurso.

### Condições de liberação para a banca

Substituir o aviso pelo fluxo de análise após registrar os resultados das seguintes verificações no computador da apresentação, com o pipeline validado e fotos reais:

- Obter uma estimativa rápida válida e reutilizar a mesma imagem e o mesmo identificador ao abrir a análise detalhada.
- Segmentar a imagem, revisar os itens e confirmar massas antes do cálculo pela TACO.
- Exibir separadamente os dois resultados, manter um resultado válido quando o outro modo falhar e identificar um cálculo parcial.
- Confirmar o descarte do original e da cópia normalizada ao encerrar a análise e verificar que a análise salva continua consultável pelos dados registrados.

Enquanto houver verificações pendentes, a página acessível pelo atalho do chat apresenta apenas o aviso de desenvolvimento.

### Revisão e ciclo de vida

1. O envio valida se a foto pode ser lida. C-IMAGE mantém o original e cria uma única cópia normalizada reutilizada pelos dois modos. Uma imagem inválida gera orientação para selecionar outra.
2. Na análise rápida, apresentar **Estimativa calórica da foto** em kcal. Quando o modelo falhar ou retornar valor inválido, apresentar a indisponibilidade desse modo.
3. Na detalhada, mostrar as sugestões de alimentos ou regiões para revisão. Para contabilizar um item, exigir alimento e preparo válidos, mapeamento verificado e massa positiva e finita informada pelo usuário, com `mass_method = user_confirmed`.
4. Se a segmentação falhar, nenhum alimento for sugerido ou algum item ficar ambíguo, exibir o estado correspondente. Um total parcial identifica quais itens foram contabilizados e quais ficaram pendentes. Nutrientes ausentes continuam marcados como indisponíveis.
5. Enquanto a revisão estiver ativa, o usuário pode aproveitar a imagem nos dois modos. Ao encerrar ou abandonar a sessão de análise, remover as duas cópias temporárias. O mecanismo para limpar sessões abandonadas fica condicionado ao modo de execução escolhido.
6. A ação **Salvar análise** registra os resultados disponíveis, a cobertura e os avisos associados na área própria. Uma análise salva pode ser consultada sem recuperar a foto.

## 11. Critérios de aceitação

| Área | Verificação |
| --- | --- |
| Execução | Após instalar as dependências e configurar a chave, um único comando abre a aplicação local em Windows e Linux. |
| Conta e aparência | A tela de login aparece sem sessão, preenche a conta fictícia e aguarda confirmação. Alterar nome, e-mail e tema tem efeito nas visitas seguintes. Sair encerra a sessão e os dados continuam disponíveis após novo login. |
| Chat e histórico | Abrir uma sugestão não cria conversa. Enviar uma mensagem cria o histórico, uma pergunta simples recebe texto progressivo e uma adaptação usa o contexto. Cancelar preserva o pedido. A conversa pode ser retomada, renomeada e excluída com confirmação. |
| Despensa e observações | Adicionar pelo painel atualiza também a página completa. O próximo pedido com a opção ativa usa o estoque atualizado e sinaliza faltas. As observações obrigatórias e flexíveis aparecem com papéis distintos na avaliação do modelo. |
| Receitas salvas | A bandeirinha funciona nos dois tipos de card. A coleção permite localizar, filtrar, ordenar, abrir e remover receitas. Salvar uma adaptação atualiza a coleção e excluir a conversa mantém a receita salva. |
| Imagens dos pratos | Cards do chat e sugestões carregam imagens automaticamente. A mesma versão mantém o arquivo após recarga, outra versão recebe seu próprio arquivo e a receita continua disponível em caso de falha. |
| Provedor de IA | Comparar Gemini e Nemotron com os mesmos prompts. Comprovar geração real, latência aceitável, campos válidos e cota suficiente para a apresentação. |
| Análise por imagem | Liberar a página e o atalho somente após cumprir as condições de liberação da seção 10. |

A entrega inclui **testes automatizados**, **documentação da API** e **diagrama do banco**. Os testes devem incluir sessão e isolamento de dados, histórico, cancelamento, validação de cards, ajustes de estoque e persistência da coleção. Respostas controladas podem ser usadas nos testes automatizados. A geração real é verificada no fluxo de demonstração.

### Cenários de verificação

| Cenário | Resultado verificável |
| --- | --- |
| Conta sem sessão acessa uma URL de conversa | A interface abre o login. Uma chamada direta à API retorna `401`. |
| Conta tenta consultar ou cancelar recurso de outra conta | A API retorna `404`; nenhum dado ou estado da outra conta é alterado. |
| Usuário edita o e-mail, sai e retorna | A tela local preenche o e-mail atualizado, e o novo login acessa o mesmo histórico. |
| Usuário abre duas conversas novas no mesmo dia | O conjunto diário válido é reaproveitado. As conversas ficam fora do histórico até o primeiro envio de cada uma. |
| Cliente reenvia o mesmo identificador após perder o evento inicial | O Flask devolve os IDs e o estado da tentativa existente. A conversa pode ser recuperada e a mensagem aparece uma única vez. |
| Flask reinicia durante uma geração ou a tentativa excede seu prazo | A tentativa passa para **Interrompida**. O usuário pode iniciar uma nova tentativa para o mesmo pedido e um resultado tardio é descartado. |
| Servidor roda fora da demonstração local | O endpoint de preenchimento automático retorna `404` e o login deixa os campos disponíveis para preenchimento manual. |
| Restrição obrigatória deixa apenas duas receitas verificadas após a tentativa de substituição | A interface mostra dois cards e explica por que o trio ficou incompleto. |
| Usuário cancela enquanto o provedor está respondendo | Se o cancelamento for confirmado primeiro, a tentativa termina cancelada, o pedido continua disponível e um resultado que chegue depois é descartado. |
| Provedor devolve um card com campos inválidos | A interface exibe uma falha tratada e permite nova tentativa. Os cards só aparecem após validação. |
| Receita pede 300 g de arroz e o estoque tem 0,2 kg | A receita informa falta de 100 g. Se o usuário alterar o estoque depois, o histórico mantém os 100 g sob **Estoque no momento do pedido**. Um novo pedido considera o saldo atualizado. |
| Usuário salva uma adaptação e depois exclui a conversa de origem | A coleção conserva a versão adaptada. A conversa excluída deixa de aparecer na barra lateral. |
| Provedor está indisponível | A interface permite tentar novamente e as telas locais continuam acessíveis. |
| Análise detalhada tem um item sem massa ou sem mapeamento verificado | O item fica fora do cálculo e o resultado indica cobertura parcial quando houver itens válidos. |
| Análise rápida falha e o cálculo da TACO é válido | O modo rápido indica indisponibilidade e o detalhado continua exibindo seu resultado independente. |

## 12. Pontos para revisão

- **Fixação da barra lateral.** A proposta é começar recolhida em cada nova visita e manter a fixação durante a visita atual.
- **Renovação das sugestões.** A proposta é renovar o conjunto no dia seguinte ou após mudança de observação obrigatória. Mudanças no estoque entram imediatamente nos pedidos com despensa ativa.
- **Transporte do chat.** A proposta é usar NDJSON para texto progressivo, resultado terminal e identificação da tentativa cancelável. Os nomes de eventos e campos estão abertos à revisão.
- **Receitas com versões.** A proposta é deixar a bandeirinha sincronizada pela identidade e oferecer **Salvar esta versão** quando o card aberto for diferente da versão que está na coleção.
- **Persistência.** A especificação mantém SQLite e propõe migrações versionadas. A adoção de um ORM pode ser decidida no plano quando forem conhecidos os scripts de migração e os registros a importar.
- **Verificação de desempenho.** Os limites aceitáveis de tempo de resposta para o chat e para a análise por imagem serão definidos com medições no computador da demonstração.

O plano de execução será elaborado após a revisão e o aval desta especificação.
