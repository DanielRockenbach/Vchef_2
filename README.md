# V.Chef

Esta cópia contém a integração local J3. Veja o [guia de execução](LEIA_PRIMEIRO_J3.md).

O **V.Chef** é um assistente culinário inteligente que simula um chef profissional utilizando Inteligência Artificial.

[Documentação da API](docs/API.md) · [Diagrama do banco](docs/BANCO.md)

O sistema permite que o usuário converse com um chef virtual e receba **3 sugestões de pratos completas**, cada uma contendo:

- Nome do prato
- Tempo de preparo
- Dificuldade
- Descrição profissional
- Modo de preparo
- Imagem ilustrativa (gerada por IA) --em andamento

---

# Tecnologias Utilizadas

## Backend
- Python 3.11+
- Flask
- Gemini API (Google AI)
- python-dotenv
- Jinja

## Frontend
- React com TypeScript, Vite, React Router e Lucide
- CSS com modos claro e escuro
- Chat, Despensa, Observações e Configurações em React

---

# Como o Sistema Funciona

1. O usuário envia uma mensagem pelo chat (frontend)  
2. O Flask recebe a requisição em `POST /api/mensagens`.
3. O provedor configurado (Nemotron ou Gemini) gera a resposta.
4. A interface mostra texto progressivo ou até três receitas validadas em cards.

---

# Variáveis de Ambiente

Copie `.env.example` para `.env` na raiz do projeto. Com `VCHEF_DEMO_MODE=1`, o Flask cria uma conta fictícia e o login local abre com os campos preenchidos. Use **Entrar** para iniciar a sessão. O modo de demonstração é restrito a loopback.

Para gerar receitas, configure `VCHEF_AI_PROVIDER=gemini` e `GEMINI_API_KEY`, ou `VCHEF_AI_PROVIDER=nvidia` e `NVIDIA_API_KEY`. Login, histórico e despensa continuam acessíveis sem chave. [Google AI Studio](https://aistudio.google.com/api-keys) · [NVIDIA Build](https://build.nvidia.com/)

`VCHEF_CHAT_TIMEOUT` define o prazo de geração em segundos. `VCHEF_CHAT_TIMEZONE` define quando as sugestões viram o dia, começando em `America/Sao_Paulo`. A inicialização local assume um processo Flask com requisições concorrentes para que o cancelamento possa chegar enquanto o chat transmite.

O Flask aplica as migrações ao iniciar e usa `.local/vchef.db` por padrão. Defina `VCHEF_DATABASE` para usar outro banco de trabalho. O banco legado foi arquivado em `.local/backups`, fora da árvore distribuída. Cada banco de trabalho tem seu próprio cookie de sessão.

Para preparar outra demonstração com dados vazios, escolha um caminho novo em `VCHEF_DATABASE` e reinicie. Use `VCHEF_PORT` se a porta padrão 5000 estiver ocupada.

Para sondar as duas integrações em desenvolvimento, preencha as respectivas chaves no `.env` e execute `python -m app.ai.verificar_provedores`. O comando testa texto progressivo e uma receita JSON por provedor. O terminal informa os resultados e as credenciais ausentes, sem exibir seus valores.
---

# Instalação

## 1. Clone o repositório

git clone URL_DO_REPOSITORIO

## 2. Acesse a pasta

cd V.CHEF

## 3. Crie o ambiente virtual

### Windows
python -m venv .venv

### Linux/Mac
python3 -m venv .venv

---

## 4. Ative o ambiente virtual

### PowerShell
.\.venv\Scripts\Activate.ps1

### CMD
.\.venv\Scripts\activate.bat

### Linux/Mac
source .venv/bin/activate

---

## 5. Instale as dependências

pip install -r requirements.txt

---

# Executando o Projeto

Com Node.js e npm disponíveis, instale e compile o React a partir da raiz do repositório.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
```

Depois, inicie Flask e frontend com um único comando.

```sh
python run.py
```

Para desenvolver com recarga automática do React, mantenha o Flask em execução e rode `npm --prefix frontend run dev` em outro terminal. O proxy local do Vite encaminha a API ao Flask.

---

## Acesse no navegador

http://127.0.0.1:5000

Para rodar os testes da base Flask e SQLite, execute `python -m unittest discover -s tests`.

## Ensaio da demonstração

Em 26/11/2026, no Windows, o fluxo foi exercitado pela API com a conta fictícia e um SQLite isolado. O Nemotron 3.5 Lightning gerou as três sugestões do dia em 21,35 s na primeira consulta. A consulta seguinte reaproveitou a resposta armazenada. Um pedido com a despensa produziu três cards em 6,23 s, com uma falta de 100 g preservada após editar o estoque. A resposta de técnica começou a chegar em 1,50 s. A adaptação levou 7,34 s e sua versão substituiu a anterior na coleção.

O ensaio também confirmou o cancelamento após iniciar a transmissão, a nova tentativa na mesma mensagem e a persistência de histórico, tema e coleção após sair e entrar novamente. Os caminhos da análise nutricional retornaram 404 na distribuição. As latências são observações desse ensaio. A execução no Linux e a cota restante do provedor ficaram sem confirmação.

---

# Como Usar

No chat, **Adicionar ingrediente** abre um painel com nome, quantidade e unidade. Novos itens cadastrados por ali recebem a categoria **Outros**. Na tela **Despensa**, é possível buscar, filtrar, editar, ajustar e remover itens. Duplicatas são somadas na unidade do item existente quando há conversão entre g e kg ou entre ml e l. Contagem usa `un`.

As **Sugestões do dia** ficam disponíveis no chat novo e são reaproveitadas no mesmo dia enquanto as Observações permanecerem iguais. Enviar a primeira mensagem cria a conversa no histórico. Dúvidas culinárias recebem texto progressivo, e pedidos de receita exibem cards após validação. Use **Cancelar** para interromper uma geração e **Tentar novamente** para repetir um pedido que falhou ou foi interrompido.

Com **Usar minha despensa** ativo, abra o card para consultar a lista de compras. Ela guarda o resultado da comparação feita no momento do pedido. Alterações posteriores no estoque entram nos próximos pedidos.

Use a bandeirinha de um card do chat ou das sugestões do dia para guardar a receita em **Receitas salvas**. Na coleção, busque por nome, filtre por categoria ou ordene por mais recentes, nome e tempo de preparo. Em um card adaptado, **Salvar esta versão** troca a versão da coleção e preserva as versões que apareceram no histórico. Receitas salvas continuam disponíveis após excluir a conversa de origem.

## Imagens dos pratos

Para ativar as imagens automáticas, configure `CLOUDFLARE_ACCOUNT_ID` e `CLOUDFLARE_API_TOKEN` no `.env` e reinicie o Flask. O token precisa de acesso ao Workers AI da conta. Os cards do chat, das sugestões do dia e da coleção carregam a imagem ao se aproximar da área visível. Se a versão ainda não tiver imagem, a interface enfileira a geração com [FLUX.1 Schnell](https://developers.cloudflare.com/ai/models/%40cf/black-forest-labs/flux-1-schnell/). O Flask guarda a imagem no SQLite para reutilizá-la. Se a geração falhar, o card usa a imagem padrão e uma nova visita pode tentar novamente após cinco minutos.

## Prévia de desenvolvimento da análise por imagem

Rode `npm --prefix frontend run dev` e abra a rota `/__dev/analise-nutricional` no endereço do Vite. Ela permite verificar seleção de foto, escolha de modo, revisão dos alimentos e estados de erro ou cobertura parcial com dados fictícios. As imagens ficam na aba e os resultados de exemplo não são persistidos. No build desta cópia, o atalho do chat abre a análise real e usa o motor J3 quando configurado conforme o guia.

Em **Observações**, use **Flexível** para gostos e **Obrigatória** para exclusões reconhecidas, como glúten, lactose e frutos do mar. **Adicionar observação** grava a regra diretamente. O verificador consulta os ingredientes e o modo de preparo. Alterações invalidam sugestões antigas. Se a lista tiver mudado em outra aba, recarregue antes de salvar.

Digite qualquer pedido culinário, por exemplo:

- "Quero receitas de lasanha"
- "Ideias para jantar romântico"
- "Receitas rápidas"

Pedidos de receitas no chat apresentam três opções distintas em cards. Se o chat não conseguir validar três opções após tentar completar o conjunto, ele oferece nova tentativa. As sugestões do dia podem mostrar um conjunto parcial validado.

---

# Regras da IA

O V.Chef orienta o provedor a:

- Responder sobre culinária.
- Propor três opções em pedidos de receitas.
- Usar linguagem profissional de chef.
- Fornecer instruções detalhadas.

---

## Bloqueios

A IA NÃO responde sobre:

- Política  
- Tecnologia  
- Esportes  
- Assuntos pessoais  
- Qualquer tema fora da culinária  

---

# Objetivo do Projeto

Este projeto foi desenvolvido para praticar:

- Integração com IA  
- Engenharia de Prompt  
- Desenvolvimento Web (Flask)  
- Arquitetura de Software  
- Experiência do usuário  
- Integrações front end e back end

---

# Autores

Desenvolvido pelo turma 2026/1 de Engenharia de Software 
