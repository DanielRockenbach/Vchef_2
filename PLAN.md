# Plano de execução do V.Chef

**Versão do plano** — 1.1  
**Base** — [Especificação técnica v0.3](ESPECIFICACAO.md)  
**Entrega acadêmica** — 27/11/2026 à noite, no computador do apresentador  
**Resultado esperado** — Aplicação React + TypeScript com API Flask, banco SQLite, geração real de respostas, testes automatizados, documentação da API e diagrama do banco.

## 1. Ordem de execução

| Etapa | Entrega | Dependência | Condição de conclusão |
| --- | --- | --- | --- |
| 0 | Ambiente, cópia do banco legado e teste inicial dos provedores | Ambiente local. Os testes reais dependem das credenciais da equipe. | Cópia verificável, configuração identificada e resultado do teste inicial ou bloqueio registrado por provedor. |
| 1 | Estrutura React e Flask, migrações, conta fictícia e navegação protegida | 0 | Login e logout funcionam, o React abre pelo Flask e o banco pode ser recriado sem tocar no legado. |
| 2 | Despensa e Observações | 1 | As duas telas e o painel rápido persistem dados da conta. O backend está pronto para fornecer contexto ao chat. |
| 3 | Conversas, adaptadores de IA, streaming, cancelamento e sugestões do dia | 1, 2 | O fluxo passa pelos testes de persistência e recuperação. O comparativo real tem resultado próprio e fica pendente se faltar acesso a um dos provedores. |
| 4 | Receitas salvas, versões, busca, filtros e ordenação | Contrato e identidade dos cards da etapa 3 | A coleção funciona nos cards diários e do chat e sobrevive à exclusão da conversa de origem. |
| 5 | Preparação independente da análise nutricional | Estrutura React da etapa 1 | Os componentes preparatórios ficam disponíveis para desenvolvimento local. A liberação depende dos artefatos e da validação do pipeline. |
| 6 | Integração final, documentação e ensaio da banca | 1 a 4 para a entrega culinária. Etapa 5 e suas verificações para liberar a análise. | Todas as telas do escopo culinário são publicadas juntas, com evidências dos testes e do ensaio real. |

A verificação de credenciais começa na etapa 0. Se uma chave estiver indisponível, avançar com o banco, a interface e os testes com respostas controladas. Reservar as chamadas reais para assim que o acesso da equipe estiver disponível. Após a etapa 1, os adaptadores e a preparação da análise por imagem podem avançar enquanto Despensa e Observações são concluídas. A coleção pode avançar quando o contrato dos cards estiver estável. Qualquer mudança no escopo da banca exige decisão do responsável pelo projeto.

## 2. Decisões de implementação

- **Estrutura.** Usar `frontend/` para React, TypeScript e Vite e manter o pacote Python em `app/`. Rotas, serviços, persistência e adaptadores de IA têm responsabilidades separadas. `run.py` permanece como ponto de entrada do Flask.
- **Banco.** Usar `sqlite3` e migrações SQL versionadas nesta entrega. Abandonar a conexão global do fluxo legado em favor de uma conexão por operação ou requisição, fechada ao final. Ativar chaves estrangeiras e manter transações curtas. Consultas privadas recebem o ID do usuário da sessão.
- **Execução de demonstração.** O comando proposto é `python run.py`, após configurar o ambiente, instalar dependências e preparar o build React. O Flask aplica migrações pendentes e serve o frontend e a API no mesmo endereço local. O servidor usa `127.0.0.1` e inicia sem recarregamento automático.
- **API.** Adotar os caminhos da seção 8 da especificação como contrato inicial. Usar Pydantic no backend e tipos TypeScript no frontend. As rotas `/api/*` retornam erros JSON próprios. O fallback do React resolve apenas URLs de interface.
- **Chat.** Usar NDJSON no fluxo de uma tentativa nova. Repetir o mesmo `client_request_id` retorna um resumo JSON com o estado da tentativa existente. O cliente consulta a conversa para recuperar uma resposta ou acompanhar uma tentativa já iniciada.
- **Sugestões.** Reutilizar o conjunto válido do dia em `America/Sao_Paulo`. Invalidá-lo após mudança em observação obrigatória. Alterações no estoque entram no próximo pedido com despensa ativa e no próximo conjunto diário.
- **Imagens dos pratos.** Carregar automaticamente nos cards compartilhados pelo chat, sugestões do dia e coleção quando se aproximarem da área visível. Consultar a versão primeiro e enfileirar uma geração por vez por aba. Usar Cloudflare Workers AI com FLUX.1 Schnell e persistir por versão no SQLite. Se falhar, usar a imagem padrão e aguardar cinco minutos antes de aceitar nova tentativa naquela versão.
- **Interface.** Começar com o tema claro creme e oliva. Usar oliva escuro no modo escuro. A conta guarda a aparência e a barra lateral mantém a fixação durante a visita. Receitas adaptadas oferecem **Salvar esta versão** quando a versão na coleção for diferente.

As decisões desta seção dão forma às propostas da seção 12 da especificação. O HTML servido ao iniciar a demonstração vem do build React, e o Flask concentra sessão, regras de domínio e acesso a dados. A equipe pode desenvolver em ordem incremental e mantém a mudança pública das páginas para a entrega conjunta. O tema terracota permanece previsto para uma etapa futura.

## 3. Etapas de implementação

### Etapa 0 — Preparar ambiente, banco e provedores

- [ ] Conferir os pontos de entrada atuais em `run.py`, `app/controllers/`, `app/models/` e `app/ai/`. Registrar versões de runtime disponíveis e o comando atual de inicialização.
- [ ] Criar uma cópia consistente do `banco.db` legado antes de mudanças de esquema. Verificar a integridade da cópia, abrir um banco separado para a demonstração e registrar onde o backup foi guardado. Importar somente registros selecionados pelo responsável. A conta começa com despensa, observações, histórico e coleção vazios.
- [ ] Definir configuração local para caminho do SQLite, sessão, modo de demonstração, credenciais fictícias, provedor e modelo. Documentar os nomes das variáveis com valores de exemplo. Manter as chaves dos provedores no servidor.
- [ ] Usar as credenciais da equipe para testar, em Gemini e NVIDIA Build/Nemotron, uma resposta curta com texto progressivo e uma receita estruturada. Registrar o modelo, a resposta recebida, as latências observadas e qualquer falha de acesso, cota, streaming ou estrutura. Essa verificação antecede a implementação do chat. O comparativo funcional completo permanece na etapa 3.
- [ ] Se apenas um provedor passar no teste inicial, adotá-lo provisoriamente e registrar o outro como pendente. Se nenhum passar, registrar o bloqueio do ensaio com geração real e avançar nas partes independentes com respostas controladas para testes.

**Evidência** — Cópia íntegra, banco de trabalho separado e registro dos dois testes por provedor ou do bloqueio que impediu executá-los.

### Etapa 1 — Estruturar a aplicação, proteger rotas e implementar a conta

- [ ] Montar React com TypeScript, Vite, React Router, Lucide e os estilos de tema. Criar rotas de Login, Chat, Despensa, Observações, Receitas salvas e Configurações. Suportar recarga direta na URL de uma conversa protegida.
- [ ] Separar a criação da app Flask do processo de inicialização. Registrar as novas rotas, servir o build na execução local e configurar proxy da API no desenvolvimento. O Flask e as telas locais devem abrir mesmo quando o provedor de IA estiver indisponível.
- [ ] Consolidar a configuração do Flask em uma fábrica usada por `run.py` e pelos testes. Substituir os imports legados de `main` pelos blueprints efetivamente registrados. Fazer a troca das rotas de interface junto com a publicação do React. Conferir que o caminho de fallback da interface preserva respostas JSON em `/api/*`.
- [ ] Criar as migrações iniciais e uma rotina idempotente para preparar a conta fictícia. Usar um ID estável, e-mail único e hash da senha. Aplicar migrações pendentes sem recriar ou repopular dados em cada execução.
- [ ] Implementar login, logout, perfil e atualização do nome, e-mail e tema. Usar Flask-Login sem sessão persistente de lembrança e proteção CSRF nas operações que alteram dados. Testar acesso sem sessão, credenciais inválidas e isolamento entre contas.
- [ ] Habilitar o preenchimento de e-mail e senha fictícios apenas no modo de demonstração local, com servidor em `127.0.0.1` e sem publicação por proxy ou túnel. O endpoint retorna o e-mail atual da conta e responde `404` fora desse modo. O botão **Entrar** continua sendo a ação que cria a sessão.
- [ ] Implementar a barra lateral recolhível, expansão por ponteiro, foco ou botão, alfinete, menu de perfil e alternância de tema. Fixar a barra durante a visita e testar os controles por teclado.

**Evidência** — Entrar, alterar o e-mail e o tema, sair, entrar novamente e recarregar uma rota protegida. Confirmar que o banco mantém a mesma conta e que o preenchimento local usa o e-mail novo.

### Etapa 2 — Entregar Despensa e Observações

- [ ] Implementar as rotas de listagem, cadastro, edição, ajuste de quantidade e remoção da despensa. Reusar o mesmo serviço para a tela completa e o painel rápido do chat. O painel pede nome, quantidade e unidade. Usar **Outros** como categoria inicial para itens novos e permitir ajuste na tela completa.
- [ ] Definir a normalização de nomes e a lista inicial de unidades. Validar quantidades positivas e finitas. Somar duplicatas compatíveis dentro de uma transação e apresentar erro quando a unidade não permitir soma ou conversão segura.
- [ ] Implementar comparação no Flask. Calcular déficits com unidades equivalentes e listar medidas e nomes incertos para conferência. Guardar a comparação e a data junto ao card do pedido, com o rótulo **Estoque no momento do pedido** no histórico.
- [ ] Implementar a tela de Observações com categoria, texto livre e seletor **Obrigatória / Flexível**. Para uma condição obrigatória fora da cobertura verificável, explicar como reformulá-la ou mudar a prioridade. Validar o conjunto antes da gravação e mantê-lo intacto em caso de erro. Fornecer ao serviço de IA condições obrigatórias e preferências flexíveis separadamente.

**Evidência** — Adicionar pelo painel e localizar o item na tela completa. Demonstrar o déficit de 100 g quando o estoque tem 0,2 kg e a receita pede 300 g, além do tratamento de uma unidade incompatível.

### Etapa 3 — Entregar chat, histórico e sugestões

- [ ] Criar persistência para conversas, mensagens, tentativas, versões de receitas e sugestões por conta e dia. Garantir a ordem das mensagens e dos cards. Abrir detalhes de uma sugestão deixa o histórico intacto. A primeira mensagem válida cria a conversa e o título inicial em uma transação.
- [ ] Implementar listagem, retomada, renomeação e exclusão de conversas com confirmação. Preservar a conversa ativa ao voltar de Despensa ou Observações. Restaurar mensagens e cards do banco. O rascunho ainda não enviado pode ser descartado ao sair da tela.
- [ ] Criar adaptadores para Gemini e NVIDIA Build/Nemotron com o mesmo contrato interno. Inicializar apenas o provedor configurado quando necessário. Implementar respostas curtas em português e resultados de receitas estruturadas. Usar a conversa e a versão referenciada para pedidos como “adapte a segunda receita”.
- [ ] Aplicar verificações de restrições obrigatórias aos cards do chat e às sugestões do dia. Definir os casos cobertos pelas regras verificáveis e testar ingredientes explícitos e compostos. Tratar como inconclusiva uma condição que o sistema não consiga avaliar com os dados disponíveis. Excluir conflitos e casos inconclusivos e tentar substituições dentro do prazo da solicitação. Exibir até três cards verificados, com aviso se o conjunto ficar incompleto. Usar observações flexíveis como preferência. Em caso de resultado vazio, informar que as opções ficaram indisponíveis e permitir nova tentativa.
- [ ] Conectar o controle **Usar minha despensa** ao estado da conversa. Ler o estoque atual em cada novo pedido com a opção ativa. Validar os cards e persistir a comparação antes de confirmar a entrega ao navegador.
- [ ] Implementar o streaming NDJSON e o cancelamento. Emitir o evento inicial com os IDs, texto em trechos quando aplicável e evento terminal após confirmar a gravação. Cards aparecem após a validação completa. O cliente interpreta linhas completas mesmo se a rede entregar um objeto em vários trechos. Verificar que o servidor local consegue receber a solicitação de cancelamento enquanto o fluxo original ainda está aberto.
- [ ] Persistir o ID único do envio por conta e estados da tentativa. Conciliar tentativas vencidas ou órfãs após reinicialização. Um reenvio com o mesmo ID devolve o registro existente. **Tentar novamente** usa um novo ID para a mesma mensagem, vinculando a nova tentativa a ela. Cancelamento e conclusão disputam uma transição atômica. Resultados que chegam após cancelamento ou interrupção são descartados. A chamada externa fica fora das transações SQLite.
- [ ] Implementar sugestões reais por conta e dia, com os três perfis de receita e ajuste dos rótulos conforme as observações. Considerar o estoque na geração diária. Reaproveitar o conjunto válido e vincular cada reserva de geração à versão atual das observações obrigatórias, com prazo de expiração. Publicar apenas respostas da versão atual. Abrir o detalhe pelo card sem iniciar conversa.
- [ ] Comparar os dois provedores com o mesmo conjunto de pedidos. Usar ao menos uma dúvida técnica, um pedido de receitas, uma adaptação com contexto e um pedido com estoque insuficiente e exclusão obrigatória. Registrar modelo, cota disponível, tempo até o primeiro texto ou card válido, formato e aderência ao pedido. Priorizar disponibilidade para toda a apresentação, cota sem cobrança por chamada e cumprimento do contrato. Entre os candidatos aptos, escolher pelo resultado em português e pela latência medida. Definir o limite aceitável no ensaio.

**Evidência** — Uma conversa é criada após o primeiro pedido. O navegador recupera a conversa após perder a conexão. Cancelar, exceder o prazo ou reiniciar o Flask mantém o pedido disponível e permite nova tentativa sem duplicar a mensagem. O provedor escolhido gera uma resposta real em português e cards válidos na máquina da banca.

### Etapa 4 — Entregar receitas salvas

- [ ] Implementar identidade estável por receita, versões e vínculo único por conta na coleção. Adaptar uma receita preserva a identidade quando houver referência clara. Salvar uma versão substitui o vínculo da coleção e mantém as versões já exibidas no histórico.
- [ ] Implementar a bandeirinha nos cards do chat e dos destaques do dia, com rótulo acessível e mudança de forma. Ao salvar ou remover, sincronizar os cards com a mesma identidade. Quando o detalhe mostra outra versão, oferecer **Salvar esta versão**.
- [ ] Entregar a página **Receitas salvas** com estado vazio, busca por nome, filtro por categoria e ordenação por mais recentes, nome e tempo. O detalhe exibe ingredientes e modo de preparo.
- [ ] Verificar que excluir uma conversa remove suas mensagens e tentativas sem apagar uma receita que ainda esteja salva. Validar no backend a propriedade da receita e da versão solicitada.

**Evidência** — Salvar pelas duas origens, atualizar a versão, filtrar a coleção, excluir a conversa de origem e reabrir o preparo na coleção.

### Etapa 5 — Preparar e, após validação, integrar a análise nutricional por imagem

- [ ] Preparar os componentes independentes para seleção e prévia da imagem, captura em celular compatível, escolha de modo, revisão de item e massa e apresentação dos estados de falha, resultado parcial e resultado completo. Exibir no chat um atalho para a página de aviso enquanto a integração estiver pendente.
- [ ] Obter da equipe os contratos versionados, código executável, pesos, taxonomia e mapeamentos TACO aprovados. Conferir se o pipeline executa com fotos reais. Medir latência e pico de memória na máquina da banca para decidir entre execução junto ao Flask e um serviço separado.
- [ ] Quando os artefatos estiverem disponíveis, integrar os adaptadores pelos contratos acordados. Validar o reaproveitamento do mesmo `image_id` entre os modos, a confirmação humana de item e massa, os resultados independentes e o descarte das fotos temporárias.
- [ ] Depois de integrar os contratos, persistir os resultados apenas quando o usuário acionar **Salvar análise**. Restringir a consulta à conta proprietária. Implementar o descarte do original e da cópia normalizada ao concluir ou abandonar a análise. Verificar que a consulta salva funciona sem as fotos. O compartilhamento com o chat fica para uma decisão posterior à integração.
- [ ] **Condição de liberação.** Habilitar a página e o atalho juntos somente após demonstrar os dois modos com fotos reais, falhas independentes, cálculo parcial, descarte do original e da cópia normalizada e consulta ao resultado salvo sem a foto. Registrar as evidências no computador da apresentação.

**Evidência** — A preparação independente pode ser revisada localmente. A liberação para a banca requer o registro de todas as verificações da seção 10 da especificação.

### Etapa 6 — Validar, documentar e publicar a entrega

- [ ] Rodar os testes automatizados de API, persistência e regras do chat com um banco temporário e respostas controladas. Verificar o build e a tipagem no frontend. Executar um teste de navegação de todas as telas no build servido pelo Flask.
- [ ] Validar o comando único de inicialização em Windows e Linux, com as dependências e o build preparados. Fazer um teste em banco novo e outro em banco já inicializado. Registrar qualquer ambiente cuja validação ainda esteja pendente.
- [ ] Atualizar o README com instalação, build, configuração, comando de inicialização e recriação do banco de demonstração. Publicar junto a documentação da API com exemplos de erros e eventos NDJSON e o diagrama do banco com chaves e cardinalidades.
- [ ] Publicar as telas React e suas rotas juntas. Verificar links diretos, recarga, páginas de erro, foco dos controles e os modos claro e escuro no ambiente desktop.
- [ ] Ensaiar a apresentação com o provedor real escolhido, usando o fluxo da seção 6. Confirmar credenciais, disponibilidade, desempenho e cota. Registrar o resultado do ensaio e os problemas remanescentes antes da entrega.

**Evidência** — Relatório dos testes e do ensaio real, instruções de execução reproduzíveis, documentação da API e diagrama conferido contra as migrações.

## 4. Procedimentos por etapa

### 4.1 Ambiente, inicialização e banco

1. **Registrar o estado de partida.** Confirmar a situação do Git, a versão do Python e do Node e a porta local disponível. O `banco.db` pode conter alterações de uso do ambiente atual. Criar a cópia com a API de backup do SQLite se houver um processo usando o banco e executar `PRAGMA integrity_check` na cópia. Registrar seu caminho e manter o arquivo original disponível.
2. **Separar os ambientes.** Definir um caminho para o banco de demonstração e um arquivo temporário por execução de testes. A configuração aponta explicitamente para o banco correto. Adicionar exemplos comentados para a sessão, modo de demonstração, senha fictícia, provedor, modelo e chaves. Conferir que os valores reais e os arquivos de dados do novo ambiente ficam fora do versionamento.
3. **Versionar o esquema.** Criar migrações numeradas e registrar as versões aplicadas. Começar pelas tabelas de usuário, despensa e observações. Acrescentar os relacionamentos de conversa, mensagem, tentativa, identidade e versão de receita, card, coleção e conjunto diário conforme as respectivas etapas. Usar chaves estrangeiras, unicidade por conta e índices para a listagem do histórico e da coleção.
4. **Preservar relacionamentos.** Vincular todas as entidades privadas ao usuário, diretamente ou pela entidade pai. Reservar a unicidade de `client_request_id` por conta, uma posição por card na mensagem, uma entrada salva por conta e identidade e um conjunto ativo por conta e data. Excluir vínculos da conversa sem excluir versões ainda referenciadas por uma sugestão ou pela coleção.
5. **Preparar a conta e validar a repetição do início.** Manter um ID estável para a conta fictícia, independente do endereço de e-mail. A primeira inicialização cria a conta e deixa os dados de uso vazios. Reexecutar o comando depois de alterar o e-mail e cadastrar um ingrediente e verificar que os dois permanecem. Fazer importação antiga somente se o responsável indicar os registros e a associação pretendida.
6. **Configurar o comando único.** Documentar a preparação do ambiente Python e do build Vite separadamente da execução. `python run.py` deve aplicar migrações, localizar o build, iniciar em `127.0.0.1` e imprimir o endereço e o status da IA. Se o build estiver ausente ou a porta estiver em uso, exibir a ação necessária. Confirmar em Windows e Linux.

### 4.2 API, sessão e navegação

1. Criar a fábrica Flask e registrar as rotas da API. Em desenvolvimento, apontar o proxy do Vite para o Flask. No build da banca, servir os arquivos estáticos e encaminhar URLs da interface para a entrada do React. Testar recarga de uma URL de conversa e uma rota desconhecida de `/api`, que retorna erro JSON.
2. Implementar o carregamento inicial de sessão no React. Durante a consulta, mostrar carregamento. Em `401`, abrir Login. Em sessão válida, carregar a aparência e abrir o chat novo na entrada principal. Uma URL direta de conversa usa o ID da rota depois de confirmada a sessão.
3. Implementar a sequência de login, proteção CSRF, formulário de conta e logout. Definir como a interface obtém e envia o token CSRF para operações que alteram dados e como o token é renovado após login e logout. Testar token ausente e inválido e tentativas de consultar ou alterar recursos de outra conta.
4. Habilitar `GET /api/demo/login` exclusivamente quando o modo de demonstração estiver ativo, com escuta em loopback e sem proxy ou túnel publicado. Desabilitar cache da resposta de preenchimento. Consultar o e-mail atual pelo ID da conta de teste e obter a senha fictícia pela configuração local. A confirmação em **Entrar** cria a sessão. Fora dessas condições, retornar `404` e manter os campos editáveis.
5. Implementar **Configurações** com nome, e-mail e aparência, validação de e-mail único e feedback de erro sem perder o formulário. Usar a atualização de tema tanto na página quanto no botão junto ao perfil. Limpar dados da sessão na interface ao sair. Verificar login após fechar e reabrir o navegador usado na demonstração.
6. Construir o layout compartilhado. Mostrar **Nova conversa** no topo, **Histórico de conversas** como cabeçalho seguido dos títulos, **Receitas salvas** com bandeirinha abaixo e **Despensa** e **Observações** no rodapé. Implementar expansão por ponteiro, foco e botão, alfinete durante a visita, menu de perfil e fechamento por Escape. Tratar estados vazios, carregamento e erro. Conferir o retorno de foco ao fechar diálogos.

### 4.3 Despensa e observações

1. Montar os modelos de entrada e saída de itens. Preservar nome de exibição, chave normalizada, categoria, quantidade e unidade. Definir as unidades aceitas e quais são convertíveis. Aplicar categoria **Outros** ao criar pelo painel rápido. O cadastro e o painel usam a mesma operação e atualizam a mesma lista.
2. Criar a página completa com busca, filtros, edição, ajuste e remoção. Manter os dados do painel quando houver falha. Na soma de duplicatas, consultar, converter quando aplicável e gravar em uma transação. Rejeitar quantidade zero, negativa ou não finita e mudanças que deixem saldo negativo.
3. Montar a página de **Observações**, com categorias, texto livre e seletor binário. Validar o conjunto completo antes de alterar o banco e separar, na entrada entregue ao serviço de geração, condições obrigatórias de preferências flexíveis. Ao gravar uma alteração que afete o conjunto de condições obrigatórias, incrementar a versão desse conjunto e invalidar as sugestões anteriores na mesma transação.
4. Comparar o estoque no Flask. Para cada ingrediente estruturado, obter correspondência por nome, converter medidas compatíveis e calcular a diferença positiva. Registrar os demais casos como itens que precisam de conferência quando a identidade ou a medida for incerta. Preservar a lista de compras e a data no card do histórico. A comparação deixa o estoque intacto.

#### Cobertura inicial das condições obrigatórias

| Entrada | Regra prevista |
| --- | --- |
| Exclusão explícita, como **sem cebola** | Associar a um ingrediente que o verificador reconheça. O texto original permanece visível. |
| Condição subjetiva, como **prato leve** | Oferecer a prioridade **Flexível** ou explicar como reformular a condição antes de confirmar uma regra obrigatória. |
| Condição reconhecida e dados suficientes no card | Retornar **Compatível** quando o card satisfizer a regra verificável ou **Conflito** quando contrariá-la. |
| Condição reconhecida com dados insuficientes no card | Retornar **Inconclusivo**. Exemplo: a receita tem um molho pronto sem composição conhecida e a composição é necessária para verificar a exclusão. |

Documentar os padrões e ingredientes reconhecidos no verificador inicial. Testar os três resultados com dados controlados. As sugestões compatíveis passam pela verificação disponível do aplicativo. Um resultado em conflito ou inconclusivo segue para substituição ou exclusão conforme a etapa 3.

### 4.4 Conversas, geração e sugestões

1. **Persistir primeiro.** Validar texto, sessão e propriedade. Em uma transação curta, reservar o identificador do envio, criar a conversa se for o primeiro pedido, gravar a mensagem e abrir a tentativa. Derivar o título inicial do texto e retornar o ID para atualizar a URL. Ao reabrir, obter as mensagens por ordem e renderizar as versões salvas. Adicionar edição de título e exclusão com confirmação.
2. **Montar o contexto.** Ler as observações atuais e o saldo do estoque quando **Usar minha despensa** estiver ativo. Resolver referências como “segunda receita” usando os cards relevantes daquela conversa. Preservar a opção de despensa ao reabrir e aplicar o estado atualizado aos pedidos seguintes. Limitar o contexto enviado ao provedor ao necessário para o pedido.
3. **Padronizar a resposta.** Fazer ambos os adaptadores retornar o mesmo contrato `text` ou `recipes`. O serviço responde a dúvidas culinárias simples em texto curto e busca três opções para pedidos de receitas ou adaptações. Consultas fora de escopo recebem orientação breve. Validar com Pydantic título, ingredientes, medidas e passos. Gerar IDs, posições e referências de imagem no aplicativo.
4. **Aplicar as regras de restrição antes de exibir cards.** Verificar as condições obrigatórias dentro da cobertura disponível. Tratar um ingrediente composto sem informação suficiente como resultado inconclusivo. Substituir cards rejeitados dentro do prazo da tentativa. Se sobrarem uma ou duas receitas verificadas, persistir e mostrar o conjunto com aviso. Se nenhuma passar, mostrar a indisponibilidade e liberar nova tentativa. Se a despensa estiver ativa, persistir também o retrato da comparação.
5. **Controlar o fluxo NDJSON.** Enviar `started` imediatamente após gravar os IDs. Transmitir `text_delta` para texto e mostrar andamento para receitas até o resultado validado. Ler o fluxo no React com um buffer por linha. Emitir o evento terminal após registrar o desfecho no banco. Tratar separadamente o resumo JSON devolvido quando o mesmo ID de envio já existe.
6. **Resolver recuperação e cancelamento.** Usar `pending` e `streaming` como estados ativos, com prazo registrado na tentativa. Gravar a conclusão somente se a tentativa ainda estiver ativa. Gravar cancelamento ou interrupção com a mesma condição, de modo que uma transição terminal prevaleça. Realizar a chamada externa fora da transação. Reconciliar tentativas órfãs na inicialização do processo local e tentativas vencidas antes de iniciar outra geração na conversa. Se a conexão cair, consultar ou recuperar a tentativa pelo mesmo ID. A ação **Tentar novamente** envia um novo `client_request_id` e o ID da mensagem original em `retry_message_id`, sem criar uma segunda mensagem para o mesmo pedido.
7. **Gerar sugestões do dia.** Resolver a data pelo fuso configurado, usar o conjunto válido do dia se existir e reservar a geração por conta, data e versão atual das condições obrigatórias. Registrar um identificador para a reserva e seu prazo. Antes de publicar o trio, verificar na mesma transação se a versão continua atual e se a reserva ainda pertence à tentativa ativa. Se a versão tiver mudado, descartar a resposta e solicitar uma geração com as regras atuais. Se uma reserva falhar, ficar órfã após reinicialização ou vencer, liberar nova tentativa. Considerar gostos, restrições e estoque, ajustar os rótulos das três referências e reutilizar a validação de cards. A ficha de uma sugestão abre detalhes e bandeirinha sem criar conversa.
8. **Executar a comparação real.** Usar os mesmos quatro pedidos em ambos os provedores, com o mesmo contexto e o mesmo critério de avaliação. Para cada caso, registrar provedor e modelo, estado do acesso, resultado, latência até o primeiro texto ou card válido, conformidade, cancelamento quando aplicável e cota. Escolher o candidato que atende ao contrato e à demonstração. Se faltar acesso a um provedor, manter a comparação pendente e usar provisoriamente o candidato aprovado no teste inicial, quando houver. Sem um candidato que funcione, os testes locais usam o adaptador de teste e o ensaio real fica bloqueado.

### 4.5 Coleção e versões

1. Separar identidade de receita de versão. Uma adaptação referenciada propaga a identidade com uma versão nova. Resultados distintos podem compartilhar título e ter identidades próprias. O vínculo com a coleção aponta para a versão selecionada.
2. Implementar a gravação idempotente com `PUT` e a remoção com `DELETE`. Validar a unidade formada por conta, receita e versão. Retornar a versão salva para sincronizar os cards da mesma identidade. Na versão divergente, apresentar **Salvar esta versão**.
3. Montar a coleção com cards, busca por nome, filtro por categoria e ordenação combináveis. Na ordenação por tempo, valores desconhecidos vêm depois dos conhecidos. O detalhe usa a versão salva e apresenta ingredientes e preparo. A remoção da coleção preserva o histórico, e a exclusão da conversa preserva o conteúdo salvo.

### 4.6 Análise nutricional por imagem

1. Preparar em desenvolvimento local a seleção e a prévia, opção de câmera em dispositivo compatível, escolha de modo, formulário de revisão e apresentação dos estados. Usar dados controlados somente para validar interface e estados. Manter o recurso indisponível na navegação da banca até a liberação.
2. Conferir os artefatos executáveis e os contratos de C-IMAGE, C-GLOBAL, C-SEG, C-REVIEW, C-NUTRI e C-MEAL. Confirmar que C-SEG aceita a imagem normalizada pelo C-IMAGE. Medir início a frio, tempo das análises seguintes e pico de memória com fotos reais. Observar se o restante da aplicação permanece responsivo para decidir onde executar a inferência.
3. Integrar upload e normalização pelo contrato recebido. Reusar o mesmo `image_id` nos dois modos. O backend guarda as referências a arquivos e fornece à interface apenas os dados de apresentação autorizados. Implementar o resultado rápido em kcal e o modo detalhado com revisão de alimento e preparo, massa positiva e finita confirmada e mapeamento TACO verificado. Confirmar ou corrigir a classe `pork` antes do cálculo. Preservar valores ausentes como indisponíveis.
4. Mostrar estimativa rápida e cálculo TACO separadamente. Registrar cobertura parcial e itens pendentes. Cada modo mantém seu resultado válido se o outro falhar. Salvar somente a pedido do usuário, associar resultados à conta e descartar arquivos temporários ao encerrar ou após abandono. Validar consulta salva sem as imagens.
5. Executar os cenários da seção 10 da especificação na máquina da apresentação e registrar resultados. Habilitar a página e o atalho juntos quando todas as verificações passarem. O envio dos resultados ao chat permanece para decisão após a integração.

### 4.7 Integração final

1. Montar e validar o build em uma instalação separada. Executar o comando único com banco novo e reiniciar com dados persistidos. Conferir a API e as rotas React no Flask, inclusive uma rota direta, o login, o teclado e os dois temas.
2. Conferir a documentação da API com as rotas finais e exemplos JSON e NDJSON. Derivar o diagrama das migrações aplicáveis e verificar chaves, cardinalidades e efeitos de exclusão. Incluir no README instalação, build, configuração, inicialização, testes, recriação explícita do banco da demonstração e referência aos artefatos.
3. Executar os testes automatizados com banco temporário e provedores controlados. Confirmar o fluxo da banca com a conta real da demonstração e o provedor selecionado. Registrar o que passou, o que está pendente e as evidências. Tratar itens pendentes na etapa correspondente, mantendo a decisão de escopo com o responsável pelo projeto.

### 4.8 Imagens dos pratos

1. Configurar `CLOUDFLARE_ACCOUNT_ID` e `CLOUDFLARE_API_TOKEN` no Flask. Usar as [rotas autenticadas de imagem](docs/API.md#imagem-do-prato) e a migração 006 para guardar o arquivo pela versão.
2. Ao aproximar o card da área visível, consultar a imagem salva. Se houver arquivo, exibi-lo. Se faltar e o provedor estiver habilitado, agendar a geração sem bloquear o chat ou os detalhes da receita. Usar a imagem padrão em caso de falha ou indisponibilidade.
3. Validar com respostas controladas a persistência, o reaproveitamento, o isolamento por versão e o intervalo após falha. Com o provedor real, verificar a geração automática nas sugestões e no chat e recarregar a conversa para confirmar que a imagem permanece.

## 5. Matriz mínima de testes

| Área | Casos indispensáveis | Como verificar |
| --- | --- | --- |
| Sessão e privacidade | Login, logout, troca de e-mail, acesso sem sessão, recurso de outra conta e preenchimento local desabilitado | Testes de integração da API com duas contas e validação da interface no navegador. |
| Despensa e Observações | Quantidades inválidas, conversão de unidades, condição subjetiva marcada como obrigatória, resultados compatível, conflito e inconclusivo | Testes de regras e integração. Conferir o caso de 100 g faltantes no histórico após alterar o estoque. |
| Conversas e sugestões | Primeiro envio cria a conversa, abrir sugestão deixa o histórico intacto, novo dia, alteração obrigatória durante geração, reserva vencida ou órfã e menos de três cards compatíveis | Usar relógio e respostas controladas. Uma resposta de versão antiga ou de reserva substituída fica fora do conjunto ativo. A tentativa seguinte pode ser iniciada com as condições atuais. |
| Envio e recuperação | Repetição do mesmo ID antes de receber o evento inicial, evento dividido em trechos, cancelamento antes ou depois da conclusão, prazo vencido e reinicialização | Testes de contrato, parsing e integração. Conferir que o banco conserva apenas o resultado da tentativa concluída e mantém o pedido. |
| Receitas salvas | Bandeirinha no chat e nas sugestões, versão adaptada, exclusão da origem, busca, filtros e ordenação | Testes de API e um percurso completo no navegador. |
| Imagens dos pratos | Geração automática, cache por versão, falha do provedor e recarga | Conferir o card na interface e verificar na API que repetir uma versão já gerada deixa o número de chamadas externas intacto. |
| Provedores | Teste inicial de texto progressivo e receita estruturada. Comparativo de resposta curta, três cards quando compatíveis, referência à segunda receita, estoque e restrições. | Testar os candidatos na etapa 0, concluir o comparativo na etapa 3 e confirmar o provedor escolhido no computador da banca. Registrar acesso indisponível e comparação pendente quando aplicável. |
| Análise por imagem | Foto inválida, dois modos com o mesmo `image_id`, revisão humana, cobertura parcial, falhas independentes, descarte e consulta salva | Teste integrado com fotos reais quando os artefatos forem entregues. Condição para habilitar as duas entradas. |

## 6. Roteiro da banca

1. Iniciar pela linha de comando e abrir o endereço local no navegador. Confirmar o login pela conta de teste já preenchida.
2. Mostrar as imagens automáticas nas sugestões do dia. Abrir uma sugestão e verificar que o histórico permanece igual. Criar um pedido e confirmar o novo título no histórico.
3. Cadastrar um ingrediente pelo painel rápido, conferir a despensa e adicionar uma observação. Voltar à conversa, ativar **Usar minha despensa** e pedir ideias. Mostrar a lista de compras associada ao estoque consultado.
4. Fazer uma pergunta curta de técnica. Pedir uma adaptação referenciando a segunda receita ou solicitar “Pode adicionar abacaxi?” em uma conversa com receita. Mostrar os cards, aguardar uma imagem automática e recarregar para verificar a mesma versão. Demonstrar o texto progressivo e cancelar uma tentativa separada para mostrar a recuperação.
5. Salvar uma receita, abrir a coleção, usar busca ou filtro e conferir o preparo. Retomar a conversa pelo histórico, trocar o modo visual, sair e entrar novamente para mostrar persistência.
6. Se a análise por imagem tiver cumprido as condições de liberação, abrir pelo atalho, rodar os dois modos com a mesma foto e demonstrar a revisão humana, os resultados independentes e a consulta do registro salvo.

## 7. Controle da entrega

Para cada etapa, registrar **estado**, **evidência** e **pendência**, quando houver. A entrega principal está pronta quando o roteiro culinário passa com geração real, os testes de regressão passam e os artefatos acadêmicos refletem a aplicação executada. A liberação da análise nutricional é verificada separadamente, com base no resultado dos testes com os modelos reais.

### Rastreabilidade da especificação v0.3

| Seção da especificação | Onde executar no plano | Evidência de conclusão |
| --- | --- | --- |
| 1. Escopo da entrega | Etapas 1 a 6 e roteiro da banca | Fluxo culinário completo no ambiente local, com levantamento de pendências antes de apresentar. |
| 2. Arquitetura e migração | Etapas 0 e 1, procedimentos 4.1 e 4.2 | Build React servido pelo Flask, rotas atualizadas e execução em Windows e Linux. |
| 3. Interface e navegação | Etapas 1, 2, 3 e 4 | Navegação, foco, estados de tela, painel rápido e aparência verificados no navegador. |
| 4. Conta, sessão e dados iniciais | Etapas 0 e 1, procedimentos 4.1 e 4.2 | Conta inicial vazia, preenchimento restrito a loopback, e-mail e aparência persistidos e isolamento verificado. |
| 5. Chat e sugestões do dia | Etapa 3, procedimento 4.4 | Histórico recuperável, streaming e cancelamento testados, sugestões diárias e geração real comparativa. |
| 6. Despensa e Observações | Etapas 2 e 3, procedimentos 4.3 e 4.4 | Painel e página consistentes, conversão de medidas, condição obrigatória e retrato do estoque verificados. |
| 7. Receitas salvas | Etapa 4, procedimento 4.5 | Bandeirinha nas duas origens, coleção pesquisável e receita preservada após excluir conversa. |
| 8. Contrato da API | Etapas 1 a 4 e 6 | Rotas, status, erros e exemplos de eventos verificados com testes de contrato e documentados. |
| 9. Modelo de dados e migração | Etapas 0 a 4 e 6, procedimento 4.1 | Cópia íntegra, migrações reproduzíveis, chaves, cardinalidades e diagrama consistentes. |
| 10. Análise nutricional por imagem | Etapa 5, procedimento 4.6 | Estados da interface preparados separadamente. Liberação registrada somente depois dos testes com artefatos reais. |
| 11. Critérios de aceitação | Etapa 6 e matriz da seção 5 | Resultados dos testes automatizados e do ensaio da banca conferidos contra a especificação. |
| 12. Pontos para revisão | Decisões da seção 2 e procedimentos 4.1, 4.4, 4.5 e 4.6 | Escolhas de implementação registradas e limites de desempenho definidos após as medições. |

### Registro de execução

| Estado | Evidência ou ação |
| --- | --- |
| Validado no Windows | Ensaio real pela API com Nemotron, build React e 18 testes após a mudança para imagens automáticas. Documentação da API e diagrama do SQLite disponíveis. |
| Imagens validadas | Uma geração real com Cloudflare em banco isolado. A repetição após recriar o Flask recuperou o mesmo arquivo com zero chamadas adicionais. O teste visual com abacaxi confirmou três cards e a imagem após recarga. O responsável confirmou o funcionamento do fluxo automático na interface. |
| Antes da banca | Confirmar rede e saldo ou cota do Nemotron e do Workers AI nas contas da apresentação. Fazer uma passada curta no roteiro com o build final na máquina e conta da apresentação, incluindo login inicial e imagens das sugestões. |
| Validação do projeto pendente | Executar o comando único em Linux e concluir ou registrar formalmente a pendência da comparação Gemini–Nemotron com os mesmos pedidos. O Nemotron já foi usado no ensaio. |
| Análise nutricional condicionada | Liberar e incluir no roteiro apenas após a integração e a validação com fotos reais conforme a etapa 5. Até lá, o atalho no chat exibe o aviso de desenvolvimento e a demonstração segue com o fluxo culinário. |

Cada evidência informa a etapa, a versão testada, o ambiente, o comando ou cenário executado e o resultado observado. Para a IA, acrescentar modelo e latências, mantendo credenciais na configuração. Para o SQLite, registrar o caminho da cópia e o resultado da verificação de integridade. Para a análise por imagem, registrar individualmente os testes de liberação e se as entradas ficaram habilitadas. Esse registro é preenchido durante a execução.
