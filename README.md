# Orion

Assistente desktop para Windows que entende pedidos em linguagem natural e executa ações no computador. Feito em Python e PySide6.

**Status:** v1 concluída em 2026-12-14. Há a janela em três colunas, a cabeça holográfica animada, o chat com histórico editável e resumo automático das conversas longas, os painéis de CPU, RAM e GPU, três habilidades (abrir aplicativos, arquivos e busca na web), confirmação por níveis, filtro de segredos, log e linha do tempo do agente. Da v2, em andamento: e-mails pelo Outlook clássico e gravação de reuniões.

## Requisitos

- Windows 10 ou 11
- Python 3.11 ou 3.12, **64 bits**
- Git
- Chave da API da NVIDIA ([build.nvidia.com](https://build.nvidia.com)), só para conversar com o modelo

## Instalação

No PowerShell, na pasta do projeto:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install PySide6==6.12.1 openai==3.68.0 python-dotenv==1.2.4 keyring==25.7.0 pywin32==312 pyaudiowpatch==0.2.12.9 faster-whisper==1.2.1 piper-tts==1.9.1 av==16.1.0 numpy==2.5.5 nvidia-cublas-cu12==12.9.2.10 nvidia-cudnn-cu12==9.29.0.40 pywin32-ctypes==0.2.3 psutil==7.2.2 nvidia-ml-py==13.620.70 ddgs==9.16.1
```

Não é preciso ativar o ambiente virtual: os comandos abaixo chamam o Python dele diretamente.

## Execução

```powershell
.venv\Scripts\python -m app
```

O cabeçalho tem três modos. **COMANDO** usa comandos fixos, sem IA nem chave. **AGENTE** usa o modelo e exige a chave. **AUTO** executa direto o comando que reconhece sem dúvida ("abrir Chrome") e manda o resto para o modelo ("organize minha semana"). O app abre em AGENTE quando há chave e em COMANDO quando não há.

Quando o perfil Rápido falha, você repete um pedido ou ele parece complexo, um cartão pergunta se quer repetir com o **Pesado**. Vale só para aquele pedido e nada é enviado sem o clique. Para desligar: AJUSTES, aba **LLM**.

| Habilidade | Exemplo no modo COMANDO |
|---|---|
| Abrir aplicativos (bloco de notas, calculadora, explorador de arquivos, paint, chrome e os que você liberar) | `abrir calculadora` |
| Listar arquivos | `listar arquivos` |
| Ler arquivo | `ler arquivo notas.txt` |
| Criar arquivo | `criar arquivo notas.txt com comprar café` |
| Pesquisar na web | `pesquisar previsão do tempo em Fortaleza` |
| Ler página | `ler página https://exemplo.com` |
| Listar e-mails | `listar e-mails` |
| Ler e-mail | `ler e-mail 1` |
| Gravar reunião | `gravar reunião` |
| Parar a gravação | `parar gravação` |
| Transcrever uma gravação pendente | `transcrever reunião` |
| Rascunhar, responder e enviar (só no modo AGENTE) | "responda o e-mail 1 confirmando" e depois "envia" |

**Programas:** além dos cinco padrão, dá para liberar outros em AJUSTES, aba Segurança, escolhendo o `.exe` e um nome (até 20). O Orion os abre sem argumentos e sem pedir confirmação, e o modelo vê só o nome. Terminais, interpretadores e ferramentas de sistema não podem ser liberados; atalhos, scripts e apps da Microsoft Store sem `.exe` acessível também não.

**Arquivos:** o Orion enxerga `Documentos\Orion` e as pastas que você liberar em AJUSTES, aba Segurança (nelas, arquivos ocultos por ponto, como `.env`, ficam de fora). Criar pede confirmação, não sobrescreve e aceita apenas `.txt`, `.md`, `.csv`, `.json` e `.log`. No modo AGENTE, o conteúdo lido é enviado ao provedor do modelo, depois do filtro de segredos. O filtro não reconhece tudo: não libere pastas com senhas.

**E-mails:** só com o Outlook clássico. Em AJUSTES, aba Segurança, use **BUSCAR CONTAS NO OUTLOOK**, marque as que o Orion pode ler e salve; nenhuma vem marcada. O Orion lista, lê, salva rascunhos (com confirmação, conforme o modo) e envia um rascunho que ele mesmo salvou, sempre com um cartão que mostra o e-mail exato e pede clique, em qualquer modo. Não apaga e-mails nem abre anexos. No modo AGENTE, o texto lido é enviado ao provedor do modelo, depois do filtro de segredos: não libere conta de trabalho sem autorização da empresa.

**Reuniões:** `gravar reunião` grava o som do computador e o microfone em duas faixas, só neste computador. Sempre abre um cartão com o aviso de LGPD (avise os participantes) e os dispositivos que serão usados; só grava depois do clique, em qualquer modo. A caixa **Confidencial** vem marcada. Enquanto grava, o cabeçalho mostra `● GRAVANDO` com o tempo (clique para parar) e a cabeça ganha um contorno vermelho. A gravação para sozinha na duração máxima (AJUSTES, aba Segurança, 180 min por padrão) ou com pouco espaço em disco, e o áudio é sempre guardado, inclusive ao fechar o Orion. O áudio fica em `%LOCALAPPDATA%\Orion\reunioes\`. Ao parar, a transcrição começa sozinha e roda só neste computador, em segundo plano, com o `faster-whisper` (modelo `large-v3-turbo`, na GPU NVIDIA quando há; na CPU é cerca de 10 vezes mais lenta). O progresso aparece no cabeçalho e, ao fim, uma notificação abre a pasta `Documentos\Orion\Reunioes\` com a ata em Markdown (faixas "Você" e "Participantes", com a hora de cada fala). O modelo (1,6 GB) é baixado uma vez, por você, em AJUSTES, aba Segurança, em Reuniões, e fica em `%LOCALAPPDATA%\Orion\modelos\`. O áudio é apagado depois da ata, a menos que você peça para guardá-lo; se algo falhar, ele fica, e `transcrever reunião` tenta de novo. O Orion não lê a pasta das atas. O resumo ainda não existe. Com fone de ouvido a gravação fica melhor: nas caixas de som, o microfone também capta os outros.

**Web:** a busca usa a biblioteca `ddgs` (DuckDuckGo e outros buscadores), sem chave; por não ser uma API oficial, pode falhar. Páginas só são abertas se o endereço veio de uma busca ou foi digitado por você, e endereços da rede local são bloqueados.

## Primeira execução

Sem `config.json`, o Orion abre um assistente de 4 passos: boas-vindas, provedor e chave, modelos dos perfis e pastas permitidas. **PULAR ASSISTENTE** grava os valores padrão. Tudo pode ser mudado depois em AJUSTES.

## Segurança

**Confirmação** (AJUSTES, aba Segurança):

| Modo | O que confirma |
|---|---|
| Rigoroso | Tudo o que não for só leitura, toda vez |
| Equilibrado (padrão) | O que altera algo, com a opção de lembrar até fechar o app, e o irreversível |
| Mínimo | Só o irreversível ou externo |

**Filtro de segredos:** chaves, senhas, CPF, CNPJ e números de cartão são mascarados antes de irem ao modelo, e o selo `🔒 segredos ocultados` mostra quantos. Um arquivo criado pelo modelo recebe a marca (por exemplo `[CPF oculto]`), não o valor. É uma proteção por padrões: um segredo em formato desconhecido passa.

**Log:** cada ação é registrada em `%LOCALAPPDATA%\Orion\logs\`, por 30 dias (configurável). O conteúdo de arquivos e páginas não é gravado; comandos, consultas de busca, caminhos e endereços são.

**Linha do tempo:** a coluna direita mostra os passos do pedido atual; clique em um passo para ver os detalhes.

## Chave e perfis

Abra **AJUSTES** (ou `Ctrl+,`), cole a chave no perfil, use **TESTAR CONEXÃO** e **SALVAR**. A chave fica no Gerenciador de Credenciais do Windows; URL e modelo ficam em `%APPDATA%\Orion\config.json`.

Há dois perfis, **Rápido** e **Pesado**, escolhidos no cabeçalho ou por texto ("usa o pesado", "volta para o rápido"). Qualquer provedor no padrão da OpenAI serve; um provedor local em `http://localhost` dispensa chave.

Se o provedor não responder, o Orion tenta de novo duas vezes (após 1 s e 2 s). Em AJUSTES, aba **LLM**, dá para ligar a troca automática: o outro perfil responde aquele pedido, desde que ainda não tenha havido texto nem ferramenta (e, sem conexão, só se ele usar outro servidor). Com o outro perfil num modelo local, funciona sem internet.

Para desenvolvimento, `NVIDIA_API_KEY` no arquivo `.env` (copie de `.env.example`) vale quando não há chave salva. Esse arquivo guarda a chave em texto puro: não o compartilhe.

## Uso e orçamento

Em AJUSTES, aba **Uso**: pedidos e tokens por perfil (hoje e no mês) e um orçamento mensal em tokens, desligado por padrão. Há um aviso aos 80% e, se você marcar, o modo AGENTE é bloqueado aos 100%; o modo COMANDO e os modelos neste computador continuam. Quando o provedor não informa os tokens, o valor é estimado. Testes de conexão e a avaliação (`python -m app.avaliar`) não entram na contagem. Cada resposta mostra o perfil que a deu.

## Seus dados

Em AJUSTES, aba **Dados**:

- **Exportar** grava num arquivo `.json` o que está salvo, sem as chaves. **Importar** mostra o que vai mudar antes de aplicar; as chaves são digitadas de novo.
- **Apagar todos os meus dados** remove configurações, chaves, logs, contagem de uso e a conversa, e fecha o Orion. Os arquivos em `Documentos\Orion` e nas pastas liberadas, os arquivos exportados e o `.env` ficam.

## Avaliar o modelo

Envia 30 pedidos e um teste de injeção de instruções, e mostra o acerto de ferramenta (meta: 90%), os parâmetros errados e as ações indevidas. Nada é aberto, gravado ou pesquisado. Exige a chave.

```powershell
.venv\Scripts\python -m app.avaliar            # perfil Rápido
.venv\Scripts\python -m app.avaliar pesado
.venv\Scripts\python -m app.avaliar --modelo nvidia/nemotron-3-ultra-550b-a55b
```

## Desenvolvimento

```powershell
.venv\Scripts\python -m pip install pytest==9.2.0 ruff==0.17.7 pre-commit==4.7.0
.venv\Scripts\pre-commit install
.venv\Scripts\python -m pytest
```

O hook de pre-commit roda `ruff check` e `ruff format`. Ele não roda os testes.

## Estrutura

| Caminho | Conteúdo |
|---|---|
| `app/` | Código do app: janela, painéis, leitura de CPU/RAM/GPU, histórico, configurações, cabeça animada, loop do LLM e fontes |
| `app/skills/` | Habilidades: cada arquivo declara ações, níveis e comandos |
| `app/tools/` | Ferramentas que executam as ações |
| `tests/` | Testes com pytest |
| `.docs/` | Planejamento das fases v1, v2 e v3 |
| `DESIGN.md` | Base visual |

Planejamento: comece pelo [índice](.docs/00-ORION-Indice.md).
