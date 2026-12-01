# V.Chef integrado ao motor J3

Descompacte em uma pasta separada. O build React já acompanha o pacote. No ambiente do projeto, abra o PowerShell na pasta extraída e rode:

```powershell
.\iniciar_vchef_j3.ps1
```

Abra http://127.0.0.1:5050/analise-nutricional, entre com a conta local de demonstração e selecione uma foto JPEG ou PNG. Escolha **Rápida** para obter a estimativa da CNN. Para analisar a mesma foto em **Detalhada**, troque o modo, confirme alimento, preparo e massa e calcule com a TACO. Cada resultado é exibido em uma seção própria. Use **Salvar análise** para manter os resultados sem os arquivos temporários, ou **Descartar foto** para remover a análise em andamento.

O script usa os dois ambientes Python já disponíveis e lê os pesos da pasta G2. Se mudar de computador, indique `-PythonApp`, `-PythonJ3` e `-PastaG2`. O Flask usa as dependências de `requirements.txt`. O Python do J3 precisa de torch, torchvision, NumPy, pandas e Pillow, conforme o ambiente congelado do projeto. O SQLite e os rascunhos ficam em `.local/` desta cópia. O modo de demonstração escuta em loopback.

## Dados e execução

- O motor J3 congelado está em `motor_j3/`, incluindo a dependência B4. Os modelos A3 e F4 são externos e o motor confere seus hashes.
- A API reutiliza o mesmo PNG nos dois modos e a mesma segmentação para revisões. Os resultados salvos são restritos ao proprietário.
- O limite do corpo de upload é 8 MiB, incluindo o formulário multipart. O motor aceita JPEG/JFIF ou PNG de até 16 megapixels. O descarte e o salvamento removem os arquivos temporários. Rascunhos abandonados expiram em uma hora e são limpos quando uma nova análise é aberta.
- O processo local inicia um subprocesso CPU por etapa. A execução é serializada neste servidor de demonstração. As latências de bancada podem orientar uma futura otimização.
- A cópia usa o fluxo original do chat. A geração do chat exige a configuração separada dos provedores do V.Chef.

## Verificação dos cinco pratos

O relatório de execução fica em `docs/validacao_motor_j3.json`. Para repetir a verificação da API com os arquivos privados da Rodada 04, informe a pasta original do projeto, o Python do J3 e um caminho de saída fora da pasta original:

```powershell
& 'D:\Trabalho-Final-ML\VChef\.venv\Scripts\python.exe' -B .\testes_motor\validar_rodada04.py 'E:\ATITUS\4bi\ML\g2' 'D:\Vchef-ml-data\codex-i1-runtime\venv\Scripts\python.exe' 'C:\caminho-privado\validacao_motor_j3.json'
```

O teste usa um SQLite descartável, autenticação do V.Chef e a revisão humana v03. O caso do prato vazio não integra esta rodada.
