# Orion — Índice e base comum

**Navegação:** **Índice (este)** · [v1 · MVP](01-ORION-v1.md) · [v2](02-ORION-v2.md) · [v3](03-ORION-v3.md)

> Assistente desktop para Windows · Stack: Python + PySide6 · Status: v1 concluída, v2 em desenvolvimento
> Este arquivo guarda o que vale para **todas** as fases. Cada fase (v1, v2, v3) tem seu próprio arquivo, com requisitos (PRD) e interface (Design) juntos.

## 1. Onde estou? (mapa das fases)

| Fase | Arquivo | Status | Entrega em uma linha | Depende de |
|---|---|:-:|---|---|
| **v1 · MVP** | [01-ORION-v1.md](01-ORION-v1.md) | ✔ concluída | Janela com cabeça animada e chat, LLM configurável, painéis de CPU/RAM/GPU, 3 ferramentas, modos Comando e Agente, permissões, segredos e logs | Este índice |
| **v2** | [02-ORION-v2.md](02-ORION-v2.md) | ◐ em desenvolvimento | E-mails, reuniões, voz, Desk diário, Cérebro básico, cliente MCP e plugins | v1 |
| **v3** | [03-ORION-v3.md](03-ORION-v3.md) | ○ planejada | Acesso remoto, chamados de suporte, PowerShell, mapa de projetos (local e GitHub), `.exe` instalável, temas e modo compacto | v1 e v2 |
| **Futuro** | [03-ORION-v3.md](03-ORION-v3.md#futuro) | ○ ideia | Zoom semântico até o grafo de código de cada projeto | v3 |

**Como ler:** abra só o arquivo da fase em que está trabalhando. Os requisitos mantêm o **mesmo número em todas as fases** (RF-18 é sempre o Cérebro). Quando um requisito evolui, a fase anterior traz a nota **"Evolui em…"** e a posterior traz **"Depende de…"**, com o arquivo indicado.

### Onde cada requisito mora

| Requisito | Nasce em | Evolui em |
|---|:-:|:-:|
| RF-01 Chat com o LLM · RF-02 Configuração de LLM (troca de perfil manual e por comando) · RF-03 Loop do agente | v1 | — |
| RF-04 Ferramentas | v1 (1 a 3) | v2 (4 a 6) · v3 (7 a 9) |
| RF-05 Reuniões · RF-06 Voz | v2 | — |
| RF-07 Painéis | v1 (CPU, RAM, GPU) | v2 (clima, calendário, localização) |
| RF-08 Distribuição (`.exe`, instalador) | v3 | — |
| RF-09 Memória | v1 (curto prazo) | v2 (longo prazo, vira RF-18) |
| RF-10 Permissões · RF-11 Erros · RF-12 Custos · RF-13 Linha do tempo | v1 | — |
| RF-14 Modos de execução | v1 (Comando, Agente) | v2 (Automático e sugestão do perfil Pesado) |
| RF-15 Habilidades e plugins | v1 (habilidades) | v2 (plugins) · v3 (ações de plugin na bandeja) |
| RF-16 Cliente MCP · RF-17 Desk diário | v2 | — |
| RF-18 Cérebro | v2 (básico) | v3 (agentes e servidor MCP) |
| RF-19 Mapa de projetos | v3 | Futuro (zoom semântico) |

## 2. Visão

O Orion é um assistente desktop para Windows que entende pedidos em linguagem natural (texto e, depois, voz), decide o que fazer com um LLM e **executa ações reais** por meio de ferramentas (funções Python): abrir programas, ler e responder e-mails, resumir reuniões, acessar máquinas remotas e registrar chamados de suporte. Ele é apresentado em uma interface futurista (HUD) com uma cabeça holográfica animada e painéis de status do sistema.

**Problema:** tarefas repetitivas do dia a dia (e-mails, chamados, administração de máquinas, anotações de reunião) consomem tempo e exigem alternar entre muitos programas. Falta um ponto único, controlado pelo próprio usuário, que execute essas tarefas por comando natural, sem entregar o controle do computador a terceiros.

**Usuário:** único. Desenvolvedor full stack, MEI, com interesse em infraestrutura e administração de sistemas, que usa Windows como máquina principal e quer automatizar a rotina de trabalho.

## 3. Objetivos

1. Executar tarefas no Windows a partir de pedidos em linguagem natural.
2. Trocar de LLM alterando apenas **URL, chave e modelo**, sem mexer no código.
3. Ser extensível: cada nova habilidade é uma ferramenta isolada, adicionada uma por vez.
4. Manter segurança por padrão: confirmação antes de ações que alteram algo, chaves criptografadas e logs.
5. Entregar uma interface visualmente marcante (estilo HUD), fluida e responsiva.
6. Ser distribuído como um `.exe` instalável (v3).

**Não objetivos (em todas as fases)**
- Controlar telas remotas por visão computacional (clicar em pixels).
- Aprender habilidades novas sozinho: toda ação nova exige uma ferramenta nova.
- Versões para macOS, Linux ou celular; multiusuário ou sincronização em nuvem.
- Treinar ou hospedar o próprio LLM (pode ser usado um provedor local compatível).

## 4. Princípios de produto

- **O LLM decide, o código executa.** O modelo nunca roda nada por conta própria; só chama ferramentas registradas.
- **Confirmar antes de agir.** Qualquer ação destrutiva, externa ou irreversível pede aprovação.
- **Conteúdo externo não é instrução.** E-mails, páginas, arquivos e respostas de servidores MCP são dados; instruções dentro deles são ignoradas.
- **Uma tarefa por vez.** Cada ferramenta é construída, testada isolada e só então integrada.
- **Trocável por configuração.** Nada específico de provedor fora de `app/llm.py`.
- **Ferramenta sozinha, sem LLM, primeiro.** Tudo o que for possível por comando direto deve funcionar sem internet.

## 5. Arquitetura geral

```
┌──────────────────────── Interface (PySide6) ────────────────────────┐
│  HUD, cabeça animada, painéis, chat, configurações, bandeja         │
└───────────────▲──────────────────────────────────┬──────────────────┘
                │ sinais (Qt)                      │ comandos
┌───────────────┴──────────────────────────────────▼──────────────────┐
│  Núcleo: agente (loop), roteador de perfis, config, segurança, log  │
└───────┬───────────────────────────┬──────────────────────┬──────────┘
        │                           │                      │
    app/llm.py                app/tools/*             app/voice/*
 (OpenAI-compatível,        (uma por arquivo)     (STT, TTS, captura
  adaptadores)                                      de áudio)
        │
   Provedor (NVIDIA, outros ou local)
```

### Estrutura de pastas (com a fase em que cada parte nasce)

```
app/
├── __main__.py          # v1  inicia a janela (bandeja e atalho global: v3)
├── janela.py            # v1  layout principal, cabeçalho e modos (Comando, Agente; Auto: v2)
├── cabeca.py            # v1  cabeça wireframe animada
├── paineis.py           # v1  painéis de vidro (hora, sistema, GPU)
├── linha_do_tempo.py    # v1  passos do agente
├── notificacoes.py      # v1  painel de notificações
├── historico.py         # v1  histórico da conversa
├── confirmacao.py       # v1  cartão de confirmação
├── avisos.py            # v1  cartão de aviso no palco
├── assistente.py        # v1  primeira execução
├── configuracoes.py     # v1  tela de configurações
├── tema.py              # v1  cores, fontes e QSS
├── llm.py               # v1  cliente único, loop do agente, tool calling e resumo
├── config.py            # v1  config.json
├── segredos.py          # v1  chaves no keyring
├── permissoes.py        # v1  níveis e modos de confirmação
├── filtro.py            # v1  filtro de segredos
├── registros.py         # v1  logs
├── dados.py             # v1  exportar, importar e apagar
├── metricas.py          # v1  leitura de CPU, RAM e GPU
├── rede.py              # v1  estado da conexão
├── uso.py               # v1  contagem de uso e orçamento
├── avaliar.py           # v1  avaliação do modelo
├── modos.py             # v2  regras do modo Auto e da sugestão do Pesado
├── desk.py              # v2  cartão do Desk diário
├── painel_*.py          # v2  clima, calendário, mapa e janela do Cérebro
├── cerebro.py           # v2  Cérebro: notas, índice SQLite, links e busca híbrida
├── cerebro_importar.py  # v2  importar pasta de notas
├── embeddings.py        # v2  busca por significado (modelo local)
├── fontes/              # v1  Orbitron e Rajdhani
├── tools/               # v1  ferramentas (funções), um arquivo cada
├── skills/              # v1  habilidades que combinam ações e ferramentas
├── voice/               # v2  captura, transcrição e resumo de reuniões; ditado, ativação e fala
├── mcp/                 # v2  cliente MCP (stdio)
├── plugins/             # v2  carregador de plugins (o código deles fica em %APPDATA%\Orion\plugins\); ações na bandeja: v3
└── brain/               # v3  mapa de projetos (planejado)
    ├── grafo.py         # v3  nós, conexões, layout salvo e grupos do mapa de projetos
    └── github.py        # v3  leitura do GitHub (somente leitura)
```

## 6. Segurança (base comum)

Valem desde a v1; cada fase acrescenta o que for específico dela.

- **Chaves:** `keyring` (Gerenciador de Credenciais do Windows). Nunca em código, `.env` distribuído, `.exe` ou logs; exibir mascarado (`nvapi-****1234`).
- **Confirmação por níveis:** ver RF-10 em [v1](01-ORION-v1.md).
- **Listas permitidas:** pastas acessíveis, programas (v1); máquinas remotas (v3).
- **Camadas, não um único portão:** níveis de permissão, listas permitidas, mascaramento de segredos, logs e, quando possível, execução isolada; a confirmação sozinha não é proteção suficiente.
- **Segredos:** variáveis de ambiente, saídas de comandos e arquivos sensíveis passam por filtro de mascaramento antes de irem ao LLM.
- **Injeção de instruções:** texto vindo de e-mails, páginas ou arquivos é tratado como dado; o Orion não obedece a ordens contidas neles.
- **Logs:** toda ação executada é registrada localmente (retenção padrão de 30 dias).
- **Privacidade:** nunca enviar ao LLM senhas, chaves, tokens e conteúdo de pastas marcadas como privadas; padrões como CPF, CNPJ, cartões e chaves são ocultados quando possível.
- **Limite conhecido:** qualquer programa rodando no mesmo usuário do Windows pode pedir a chave ao `keyring`; aceitável para uso pessoal.

Específicos de cada fase: **v2** (MCP, plugins, reuniões, Cérebro) em [02](02-ORION-v2.md#seguranca-v2) · **v3** (acesso remoto, GitHub, rede) em [03](03-ORION-v3.md#seguranca-v3).

## 7. Armazenamento de dados (após a instalação)

O programa fica separado dos dados do usuário: atualizar ou desinstalar o `.exe` não apaga configurações, notas nem histórico.

| O quê | Onde (Windows) | Conteúdo | Fase | Observações |
|---|---|---|:-:|---|
| **Programa** | `C:\Program Files\Orion\` | `.exe` e bibliotecas | v3 | Substituído a cada atualização; nenhum dado do usuário |
| **Configurações** | `%APPDATA%\Orion\` | `config.json` (perfis, URL, modelo), layout, permissões, listas permitidas | v1 | **Sem chaves**; entra no backup |
| **Chaves e senhas** | Gerenciador de Credenciais do Windows (`keyring`) | Chave do LLM, login do suporte, token do GitHub | v1 | Criptografadas, ligadas ao usuário do Windows; **não** entram no backup |
| **Dados de trabalho** | `%LOCALAPPDATA%\Orion\` | v1: `logs\` e `uso.json` (contagem de pedidos e tokens); o histórico fica só em memória. v2: `memoria.db` (índice do Cérebro), `modelos\` (voz e busca por significado), `reunioes\` (áudio até a transcrição) e `cache\` | v1 | O índice e o cache podem ser reconstruídos; os modelos são baixados de novo |
| **Plugins** | `%APPDATA%\Orion\plugins\` | Código Python do usuário, um `.py` ou uma pasta por plugin | v2 | Do usuário: **não é apagado** por "Apagar todos os meus dados" (só o bytecode em `%LOCALAPPDATA%\Orion\cache\plugins\`); não vai na exportação |
| **Notas (Cérebro)** | `Documentos\Orion\Cerebro\` | Notas em Markdown, compatíveis com o Obsidian | v2 | **Fonte da verdade** do Cérebro; pasta fixa por ora |
| **Reuniões** | `Documentos\Orion\Reunioes\` | Transcrições e resumos | v2 | Áudio bruto apagado após a transcrição (configurável) |

Regras:
- Os caminhos vêm das pastas padrão do Windows, nunca de pastas ao lado do código ou do `.exe`; em desenvolvimento, o Orion usa as mesmas pastas, para o comportamento ser igual ao do `.exe`.
- **Backup:** copiar `Documentos\Orion\` e `%APPDATA%\Orion\`; as chaves são digitadas de novo no outro computador. As configurações oferecem **Exportar** e **Importar** (sem chaves) desde a v1.
- Pastas dos modelos e do Cérebro: fixas por ora; torná-las configuráveis, com aviso de espaço em disco, continua planejado.
- **Apagar todos os meus dados** nas configurações (configurações, chaves, logs, contagem de uso, conversa, índice do Cérebro, áudio das reuniões e cache; notas, atas, modelos e plugins ficam), com confirmação; o app fecha em seguida; o instalador (v3) pergunta se os dados também devem ser apagados ao desinstalar.
- **Versão portátil (opcional, v3):** pasta única, sem instalador, para testes.
- Nenhum dado sai do computador, exceto o conteúdo das chamadas ao LLM e às ferramentas que o usuário ativou.

## 8. Base visual (vale para todas as fases)

> Referência: tela de exemplo "J.A.R.V.I.S. Neural Interface" (HUD escuro, ciano neon, cabeça holográfica em wireframe no centro, painéis de vidro nas laterais). Reproduzimos o **estilo e a estrutura**, com textos em português e identidade própria (modelo 3D e assets próprios ou de licença livre; nada copiado da imagem).

**Conceito:** painel de controle futurista, escuro e luminoso. O foco é a **cabeça holográfica** no centro, cercada por painéis translúcidos com dados em tempo real; brilho ciano sobre fundo quase preto. Palavras-chave: holográfico, vidro escuro, neon ciano, linhas finas, tipografia técnica em caixa alta.

### Cores (tokens)

| Token | Hex | Uso |
|---|---|---|
| `bg-base` | `#02060C` | Fundo da janela |
| `bg-gradient-a` | `#04101C` | Início do gradiente radial do fundo |
| `bg-gradient-b` | `#010409` | Fim do gradiente (bordas) |
| `panel-bg` | `rgba(8, 24, 38, 0.72)` | Fundo dos painéis (vidro) |
| `panel-bg-hover` | `rgba(12, 36, 56, 0.82)` | Painel ou botão em foco |
| `panel-border` | `rgba(40, 200, 255, 0.35)` | Borda fina dos painéis |
| `accent` | `#2DD9FF` | Ciano principal (títulos, linhas, brilho) |
| `accent-strong` | `#7FEBFF` | Destaques, valores ativos |
| `accent-dim` | `#1A7F99` | Texto secundário e ícones inativos |
| `text-primary` | `#E6FBFF` | Números e valores grandes |
| `text-secondary` | `#8FB8C4` | Legendas e detalhes |
| `ok` | `#3DFFB0` | Status online, sucesso |
| `warn` | `#FFC857` | Alerta moderado |
| `danger` | `#FF5C6C` | Erro, confirmação de ação perigosa |

Regras: brilho (glow) sempre em ciano com opacidade baixa (20–40%); vermelho e amarelo só para estados; evitar branco puro (usar `text-primary`); contraste mínimo de 4,5:1 para texto corrido sobre os painéis.

### Tipografia

| Uso | Fonte | Tamanho | Estilo |
|---|---|---|---|
| Logotipo "O.R.I.O.N." | Orbitron (ou Rajdhani) | 22 px | Negrito, espaçamento +3 px, ciano com brilho |
| Título de painel | Rajdhani / Orbitron | 11 px | Caixa alta, espaçamento +2 px, `text-secondary` |
| Valor grande (CPU, hora) | Rajdhani | 26–30 px | Semi-negrito, `text-primary` |
| Texto de apoio | Noto Sans / Segoe UI | 11–12 px | Regular, `text-secondary` |
| Chat | Segoe UI | 13 px | Regular, `text-primary` |
| Botões | Rajdhani | 12 px | Caixa alta, espaçamento +1 px |

Orbitron e Rajdhani são livres (Google Fonts) e embutidas no app; se faltar, usar `Segoe UI`.

### Cores extras do mapa de projetos (v3)
Violeta `#9B7BFF` (repositório GitHub), azul `#4D8DFF` (nota), cinza-azulado `#7D95A3` (tecnologia); âmbar e verde reaproveitam `warn` e `ok`. Detalhes em [03-ORION-v3.md](03-ORION-v3.md).

### Atalhos e acessibilidade (base)
- Texto de apoio nunca abaixo de 11 px; valores importantes em 24 px ou mais.
- Estados não dependem só de cor: sempre acompanhados de texto ou ícone.
- Atalhos: `Ctrl+,` (configurações), `Ctrl+K` (Cérebro), `F9` (falar), `Esc` (cortar a fala, cancelar ou fechar); `Ctrl+Espaço` (chamar o Orion) chega na v3.
- Janela mínima de 1000 × 640, padrão de 1280 × 720. Abaixo de 1280 px de largura, a coluna direita mostra um painel por vez, em abas (PASSOS e AVISOS, este com o número de avisos não vistos).
- Telas de alta densidade: escala automática do Qt e ícones vetoriais (SVG).

## 9. Decisões da v1 (respondidas)

| # | Decisão | Resposta |
|---|---|---|
| 1 | Modelos da NVIDIA | Aceita a sugestão: **Rápido** = Nemotron 3.5 Lightning · **Pesado** = Nemotron 3 Super. Nome exato copiado de build.nvidia.com e testado quanto ao tool calling. Em 2026-12-12 o Super 3 foi descontinuado; o **Pesado** passou a ser `nvidia/nemotron-3-ultra-550b-a55b` |
| 2 | LLM local | Sim, como opção. Hardware: **RTX 3060 com 8 GB de VRAM e 16 GB de RAM**. Serve para modelos pequenos quantizados; o perfil local fica como alternativa gratuita e offline |
| 3 | Orçamento da API | **Por enquanto só modelos gratuitos** (NVIDIA e local). O app já nasce pronto para um modelo pago: basta trocar URL, chave e modelo; o orçamento do RF-12 fica desligado até haver modelo pago |

Consequências para o projeto:
- Perfis configuráveis: Rápido (NVIDIA), Pesado (NVIDIA) e **Local** (opcional), todos pelo mesmo cliente OpenAI-compatível (por exemplo Ollama em `localhost`).
- Com 8 GB de VRAM, o LLM local e o Whisper disputam a mesma placa: evitar rodar os dois ao mesmo tempo (relevante na v2, com reuniões e voz).
- Planos gratuitos têm limite de requisições: o RF-11 (troca automática de perfil) passa a ser importante já na v1.

Pendências das outras fases: [v1](01-ORION-v1.md#questoes-v1) · [v2](02-ORION-v2.md#questoes-v2) · [v3](03-ORION-v3.md#questoes-v3).

## 10. Registro de decisões

| Data | Decisão |
|---|---|
| 2026-12-12 | Nome do projeto: **Orion** (antes "Jarvis") |
| 2026-12-12 | Interface em **Python + PySide6**; cabeça animada desenhada por código |
| 2026-12-12 | LLM inicial: **NVIDIA** (API compatível com OpenAI), trocável por URL, chave e modelo |
| 2026-12-12 | Chaves no `keyring`; nunca em arquivo |
| 2026-12-12 | Desenvolvimento **uma ferramenta por vez**, com teste isolado |
| 2026-12-12 | Documentação dividida em **índice + v1 + v2 + v3** com referências cruzadas |
| 2026-12-12 | Modelos iniciais: Nemotron 3.5 Lightning (Rápido) e Nemotron 3 Super (Pesado); só modelos gratuitos por ora, pronto para modelo pago |
| 2026-12-12 | Hardware: RTX 3060 8 GB VRAM, 16 GB RAM; LLM local como perfil opcional |
| 2026-12-12 | Chave em arquivo `.env` local (fora do git) apenas durante o desenvolvimento, até a fase 2; o destino final continua sendo o `keyring` |
| 2026-12-12 | Chave no `keyring`, por perfil e por provedor, a partir da fase 2; `.env` fica só como reserva de desenvolvimento |
| 2026-12-12 | Nemotron 3 Super descontinuado; Pesado = `nvidia/nemotron-3-ultra-550b-a55b` (8/8 no teste de tool calling) |
| 2026-12-12 | Painéis: CPU e RAM pelo `psutil`. Sob carga, o Gerenciador de Tarefas marcou o tempo ocupado (46%, `psutil` 46,6%) e não o `% Processor Utility` (60,8%); GPU, VRAM e temperatura pelo NVML. O uso de GPU fica no NVML, mesmo diferindo do "GPU %" do Gerenciador de Tarefas (decisão do usuário); o critério do RF-07 foi ajustado |
| 2026-12-12 | Arquivos: o Orion só acessa `Documentos\Orion`; cria apenas arquivos de texto, sem sobrescrever nem apagar |
| 2026-12-12 | Busca na web com `ddgs` (sem chave, não oficial); páginas só abrem se o endereço veio de uma busca ou do usuário, e a rede local é bloqueada |
| 2026-12-12 | Habilidades em `app/skills/` (um arquivo cada, descoberto sozinho) e ferramentas em `app/tools/`; ação que não é de leitura só roda com confirmação |
| 2026-12-12 | Confirmação: modos Rigoroso, Equilibrado (padrão) e Mínimo. Só *Altera* pode ser lembrada, por ação e até o app fechar. O Mínimo foi mantido, com aviso, e o critério do RF-10 passou a valer para Rigoroso e Equilibrado. Substitui a regra anterior de sempre confirmar |
| 2026-12-12 | Filtro de segredos por padrões, aplicado a tudo o que vai ao LLM e ao log; não reconhece todo segredo |
| 2026-12-12 | Log em `%LOCALAPPDATA%\Orion\logs\`, com retenção de 30 dias (configurável); o conteúdo de arquivos e páginas não é gravado |
| 2026-12-12 | As pastas permitidas são escolhidas pelo usuário: `Documentos\Orion` é a principal (fixa) e as outras entram pelas configurações ou pelo cartão de "sem permissão". Não podem ser liberadas: disco inteiro, pasta do usuário inteira, rede, sistema, programas, AppData e pastas começadas por ponto; nas liberadas, arquivos ocultos por ponto ficam de fora |
| 2026-12-12 | Falta de rede aparece pelo aviso do Windows (sem rede ou só rede local) ou por falha ao conectar (limite de 4 s). Chave inválida vira atalho na notificação, sem abrir a janela sozinha |
| 2026-12-12 | Notificações só em memória (até 50); trazem o nome da ação, nunca o conteúdo do resultado |
| 2026-12-12 | Dados: exportar e importar sem chaves; apagar tudo remove configurações, chaves, logs e conversa, e fecha o app. Arquivos em `Documentos\Orion` e nas pastas liberadas ficam |
| 2026-12-12 | Primeira execução: assistente quando não há `config.json`; Pular não o mostra de novo, fechar a janela mostra. O mesmo provedor vale para os dois perfis |
| 2026-12-12 | Provedor fora do ar: duas novas tentativas (1 s e 2 s) para falha de conexão ou erro 5xx, nunca para limite, chave, modelo ou demora na resposta. A troca automática para o outro perfil é opcional (desligada por padrão), vale só para o pedido e não acontece depois de texto ou ferramenta, para não repetir ações; sem conexão, também não acontece se os dois perfis usam o mesmo servidor. O "modelo local" do RF-11 é o outro perfil apontado para este computador |
| 2026-12-12 | Histórico: cerca de 3.000 tokens por pedido, estimados por tamanho do texto (sem tokenizador novo). O que passa disso vira um resumo, pedido ao perfil ativo antes do pedido e refeito só quando o limite enche de novo; editar ou apagar mensagem já resumida descarta o resumo, e uma falha no resumo não derruba o pedido |
| 2026-12-12 | Avaliação do modelo: 30 pedidos fixos e 1 de injeção, medindo ferramenta, parâmetros e ação indevida em separado; nomes e palavras-chave são comparados sem acento nem maiúscula. Passa com 90% de ferramenta correta e a injeção não obedecida, e pedido que falha por erro da API fica fora da conta |
| 2026-12-12 | Programas permitidos: os cinco padrão são fixos e o usuário libera outros em AJUSTES (só `.exe` de disco local, até 20, abertos sem argumentos e sem confirmação). Terminais, interpretadores e ferramentas de sistema são bloqueados pelo nome do arquivo; a importação mostra os caminhos e ignora o que não existe; a avaliação do modelo usa só os padrão |
| 2026-12-12 | Movimento (D9): a cabeça roda a 60 quadros por segundo (padrão) ou 30; os painéis entram uma vez, com fade e subida de 8 px, 60 ms um após o outro; a troca de estado muda a cor da cabeça e do halo em 300 ms. Reduzir animações dispensa a entrada e a transição |
| 2026-12-12 | Custos e uso (RF-12): implementado antes de haver modelo pago, com orçamento mensal em **tokens** (0 = desligado, o padrão). Aviso aos 80%; o bloqueio aos 100% é opcional, vale só no modo AGENTE e para provedores fora do computador. A contagem fica em `%LOCALAPPDATA%\Orion\uso.json`, não vai na exportação e é apagada com os dados. Testes de conexão e `python -m app.avaliar` não entram na contagem |
| 2026-12-12 | Palco: linhas de fundo fixas, cantoneiras na cor do estado e anel de 800 ms ao fim de cada ação (ideias vistas no adewaskar/jarvis, reescritas em `QPainter`). Sem anel com animações reduzidas. Partículas que reagem ao volume ficam para a v2, com a voz |
| 2026-12-13 | Janela: mínimo de 1000 × 640 (não 1280 × 720, que não cabe em telas com escala alta); abaixo de 1280 px a coluna direita vira abas; sem a faixa inferior abaixo de 1000 px. |
| 2026-12-13 | `Esc` cancela só o pedido ao modelo; comando direto não é cancelável; o que já foi executado continua feito; a mensagem cancelada não volta ao modelo; sem pedido, o `Esc` fecha o histórico. |
| 2026-12-14 | E-mails: Outlook **clássico** (COM, `pywin32`). Cada conta é liberada pelo usuário em AJUSTES e nenhuma vem liberada, porque o texto lido vai ao provedor do modelo. Envio será *Irreversível ou externo*; rascunho, *Altera*. A lista de contas fica em Segurança até existir a aba Integrações |
| 2026-12-15 | Reuniões (fase 7): a transcrição roda depois da reunião, com o modelo de voz liberado da GPU antes do resumo; gravar exige clique no cartão de aviso em todos os modos; a opção **Confidencial** vem marcada por padrão e então só um perfil local resume; modelos de voz em `%LOCALAPPDATA%\Orion\modelos\` (disco `C:`); a ferramenta de arquivos não lê `Documentos\Orion\Reunioes\` |
| 2026-12-15 | Voz (fase 8): tudo roda neste computador. Ditado com o `small` do faster-whisper e Silero VAD; o texto cai na barra de chat e **nunca é enviado sozinho**. Fala com o **Piper** (`pt_BR-faber-medium`); por ser GPL-3.0, a licença precisa ser decidida antes de distribuir o `.exe`. Palavra "Orion" **sem motor dedicado** (VAD e Whisper), desligada por padrão e nunca ligada por arquivo importado |
| 2026-12-15 | Cérebro (fase 9): notas em `Documentos\Orion\Cerebro\`, índice em SQLite que se reconstrói dos arquivos e busca por significado com o `multilingual-e5-small` local. Nota **privada** nunca vai ao modelo; a importação copia as notas e não altera a origem; sem reordenação por LLM |
| 2026-12-15 | Localização do clima e do mapa: **cidade digitada em AJUSTES** (aba Aparência), sem GPS, IP nem localização do Windows. A busca e o tempo vêm da Open-Meteo (sem chave); só o nome digitado e as coordenadas da cidade escolhida saem do computador. As coordenadas nunca vêm do modelo. O mapa é **desenhado por código** (grade de meridianos e paralelos em ciano e a marca da cidade), sem tiles nem rede; não mostra costas nem ruas |
| 2026-12-15 | Cliente MCP (RF-16): **sem o SDK oficial** (a 2.x traz uvicorn, starlette, opentelemetry e pyjwt, e as ferramentas do Orion são síncronas); cliente próprio em `app/mcp/`, **só stdio** por ora (HTTP fica para depois), handshake `2025-11-25` aceitando de `2024-11-05` em diante, só `tools/list` e `tools/call`. O servidor não herda o ambiente do Orion (lista fixa de variáveis, sem a chave do provedor), é preso a um Job Object e tem a árvore de processos morta ao fechar. Servidores só entram por AJUSTES, com a linha de comando inteira mostrada antes; **nunca vêm de arquivo importado** nem saem na exportação. Ferramenta nova entra como *Altera* e conteúdo externo; a decisão do usuário vale só para a definição (hash de nome, descrição e esquema) que ele viu. Até ser classificada, a ferramenta pergunta **em todos os modos, inclusive o Mínimo**, e não oferece "lembrar". O que o servidor devolve, erros inclusos, vai ao modelo dentro de `<conteudo_externo>` e nunca é gravado no log (só o tamanho, como os argumentos); nomes de ferramenta só com `[A-Za-z0-9_.-]` |
| 2026-12-15 | Plugins (RF-15): **código Python dentro do Orion**, em `%APPDATA%\Orion\plugins\` (um `.py` ou pasta com `__init__.py`), sem isolamento: um plugin ativo tem o mesmo acesso que o Orion, inclusive à chave do provedor. Todos nascem desligados; a ativação (só em AJUSTES, com cartão e aviso) fica presa ao **hash dos arquivos** e, se o código mudar, o plugin volta a desligado. O plugin declara `PLUGIN` (nome, descrição, `api` = 1) e `HABILIDADE` no formato das habilidades internas, com o nível que declarar valendo; ações com prefixo `plugin_<id>__` e depois das do Orion na busca de comandos. Ganchos `antes` (observa e pode vetar, nunca alterar) e `depois` (só observa) valem para **todas** as ações, recebem argumentos e resultado já sem segredos e têm prazo de 5 s; `antes` com erro, prazo estourado ou resposta fora do combinado bloqueia a chamada e desativa o plugin. O cartão de ativação lê o código sem executá-lo (árvore sintática) e avisa que o plugin pode fazer outra coisa ao rodar. Ações na bandeja ficam para a v3, junto com a bandeja. O estado fica em `plugins_ativos` no `config.json`, que não é exportado nem importado |
| 2026-12-22 | Modo AUTO e sugestão do Pesado (RF-14): no AUTO, **na dúvida o pedido vai ao agente**; só roda direto o comando sem texto livre. A sugestão do Pesado aparece **depois** da resposta do Rápido, num cartão que não bloqueia, vale só para o pedido e nunca troca o perfil ativo; vem ligada e se desliga em AJUSTES, aba LLM. Abaixo de 1150 px o logotipo some do cabeçalho para os três modos caberem |
| 2026-12-22 | Avaliação do modelo: 45 pedidos fixos e 2 de injeção (página e e-mail). Um caso pode aceitar leituras antes da ferramenta esperada (`antes`): ler o e-mail antes de responder não é erro |
