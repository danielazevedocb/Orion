# Orion v1 — MVP

**Navegação:** [Índice](00-ORION-Indice.md) · **v1 (esta)** · [v2 ›](02-ORION-v2.md) · [v3 ›](03-ORION-v3.md)

> **Fase atual:** v1 · **Depende de:** [Índice](00-ORION-Indice.md) (visão, segurança base, armazenamento, base visual) · **Seguinte:** [v2](02-ORION-v2.md)
> Este arquivo reúne o PRD e o Design da v1. Cores, tipografia e armazenamento estão no índice.

## 1. Objetivo da v1

Um Orion **utilizável e seguro**, com a base de arquitetura já correta para crescer sem reescrever o núcleo: janela com cabeça animada e chat, LLM configurável, painéis de sistema, três ferramentas reais e as camadas de segurança (permissões, confirmação, filtro de segredos e logs).

**Entra na v1**
- Interface com cabeça animada e chat; LLM configurável (perfis Rápido e Pesado)
- Painéis de CPU, RAM e GPU NVIDIA
- Ferramentas **Abrir aplicativos**, **Arquivos** e **Busca na web**, no formato habilidade → ação → ferramenta
- Modos **Comando direto** e **Agente**
- Níveis de permissão e modos de confirmação; filtro de segredos; chave no `keyring`; logs
- Exportar e importar configurações

**Fica para depois**
- E-mails, reuniões, voz, Desk, Cérebro, MCP e plugins → [v2](02-ORION-v2.md)
- Acesso remoto, chamados, PowerShell, mapa de projetos, `.exe` instalável, temas e modo compacto → [v3](03-ORION-v3.md)

**Critério de pronto:** o usuário instala (rodando pelo Python), configura a chave em menos de 5 minutos, executa com sucesso os 3 tipos de tarefa nos modos Comando direto e Agente, vê a confirmação nas ações que alteram algo e tem tudo registrado em log, sem que segredos vão ao LLM.

## 2. Requisitos funcionais da v1

### RF-01 Chat com o LLM
- Campo de mensagem na parte inferior e histórico da conversa.
- Respostas em streaming, quando o provedor suportar.
- Execução em thread separada para não travar a interface.

### RF-02 Configuração de LLM
- Tela de **Configurações** com: provedor/URL, chave da API, modelo.
- Dois perfis: **Rápido** (conversa e comandos simples) e **Pesado** (planejamento e raciocínio), com seletor rápido no HUD.
- **Troca de perfil** por seletor no HUD ou por **comando de texto** ("usa o pesado", "volta para o rápido"); vale para as próximas mensagens até nova troca, e o perfil ativo aparece no cabeçalho.
- Dá para apontar os dois perfis para o mesmo modelo (começar com um só) e trocar depois, só mudando o campo do modelo.
- Botão **Testar conexão** e botão **Remover chave**.
- Campo `suporta_ferramentas` por modelo, com aviso quando for falso.
- Chave guardada no Gerenciador de Credenciais do Windows (`keyring`); URL e modelo em JSON.
- Compatível com qualquer provedor no padrão OpenAI (NVIDIA, OpenAI, Groq, OpenRouter, Ollama, vLLM); outros formatos entram por adaptador dentro de `app/llm.py`.
- Provedor inicial: **NVIDIA (build.nvidia.com)**; o nome exato do modelo é copiado do catálogo, pois muda com frequência.

### RF-03 Loop do agente e ferramentas
- Ciclo: mensagem → LLM → (opcional) chamada de ferramenta → resultado → LLM → resposta.
- Cada ferramenta é uma função Python com nome, descrição e parâmetros em JSON schema, em `app/tools/`.
- Limite de passos por pedido para evitar laços infinitos.
- Registro (log) de toda chamada de ferramenta, com parâmetros e resultado.

### RF-04 Ferramentas da v1 (uma por vez, nesta ordem)

| # | Ferramenta | Descrição | Confirmação |
|---|---|---|---|
| 1 | Abrir aplicativos | Abre programas pelo nome | Não |
| 2 | Arquivos | Criar, ler e listar arquivos em pastas permitidas | Para gravar/apagar |
| 3 | Busca na web | Pesquisa e resume páginas | Não |

→ **Evolui em:** ferramentas 4 a 6 (e-mails, reuniões) na [v2](02-ORION-v2.md#rf-04); ferramentas 7 a 9 (remoto, chamados, PowerShell) na [v3](03-ORION-v3.md#rf-04).

### RF-07 Painéis de sistema (v1)
- CPU, RAM (psutil) e GPU NVIDIA: uso, VRAM e temperatura (pynvml ou `nvidia-smi`), atualizados a cada segundo.
- Relógio e data.
- Notificações do sistema (eventos do Orion e dos agentes).

→ **Evolui em:** clima, calendário e localização na [v2](02-ORION-v2.md#rf-07).

### RF-09 Memória (curto prazo)
- Histórico da conversa atual (janela limitada por tokens, com resumo automático das partes antigas).
- O usuário pode **ver, editar e apagar** qualquer item e limpar tudo com um botão.
- Nada sensível (senhas, chaves, números de documentos ou cartões) é gravado.

→ **Evolui em:** memória de longo prazo vira o **Cérebro** (RF-18) na [v2](02-ORION-v2.md#rf-18).

### RF-10 Níveis de permissão
Cada ferramenta declara um nível, e a interface aplica a regra correspondente.

| Nível | Exemplos | Regra |
|---|---|---|
| **Leitura** | Listar arquivos, ler e-mails, buscar na web | Executa direto e registra no log |
| **Altera** | Criar/editar arquivos, criar rascunho, comandos remotos que mudam algo | Pede confirmação (pode ser lembrada por sessão, nunca para sempre) |
| **Irreversível ou externo** | Enviar e-mail, apagar, abrir chamado, instalar software | Confirmação **sempre**, com resumo exato da ação |

Ferramentas novas só entram no app depois de ter o nível definido.

**Modo de confirmação (configurável em Segurança):**
- **Rigoroso:** confirma tudo que não seja leitura.
- **Equilibrado (padrão):** confirma *Altera* (com opção de lembrar na sessão) e sempre confirma *Irreversível ou externo*.
- **Mínimo:** só confirma *Irreversível ou externo*.
- Não existe modo "nunca confirmar": ações irreversíveis sempre pedem aprovação.

### RF-11 Erros e modo offline
- **Sem internet ou API fora do ar:** aviso claro, tentativas com espera crescente e, se configurado, troca automática para o outro perfil ou para um modelo local.
- **Chave inválida ou expirada:** abre a tela de configurações já na aba LLM.
- **Limite de requisições atingido:** mostra o tempo de espera e sugere trocar de perfil.
- **Falha de ferramenta:** o erro volta ao LLM de forma resumida para ele tentar outro caminho (limite de 3 tentativas) e é mostrado ao usuário.
- Ferramentas locais (abrir apps, arquivos) continuam disponíveis por comando direto mesmo sem LLM.

### RF-12 Custos e uso
- Contador de tokens e requisições por perfil, por dia e por mês.
- Orçamento mensal configurável, com aviso aos 80% e bloqueio opcional ao atingir 100%.
- Indicação de qual perfil respondeu cada mensagem.
- O orçamento é em tokens, não em dinheiro (os modelos atuais são gratuitos e não há preço a informar); fica desligado por padrão.

### RF-13 Linha do tempo do agente
- Cada pedido mostra os passos: *pensando → chamou ferramenta X (parâmetros) → resultado → resposta*.
- Visível em um painel, para o usuário entender e confiar no que foi feito.

### RF-14 Modos de execução (v1: Comando direto e Agente)
- **Comando direto:** o usuário aciona habilidades e ações por comando ou atalho; o fluxo é determinístico e **funciona sem LLM** (ex.: "abrir Chrome").
- **Agente:** o LLM entende o objetivo, planeja passo a passo e chama as ferramentas.
- O modo atual aparece no cabeçalho e pode ser trocado a qualquer momento.

→ **Evolui em:** sugestão de trocar para o perfil Pesado na [v2](02-ORION-v2.md#rf-14).

→ **Evolui em:** modo **Automático** (o Orion decide entre direto e agente) na [v2](02-ORION-v2.md#rf-14).

### RF-15 Habilidades em camadas (v1)
- Estrutura **Habilidade → Ação → Ferramenta → Função**: uma habilidade combina ações que reutilizam ferramentas simples.
- Cada habilidade declara nome, descrição, parâmetros, nível de permissão e exemplos de uso (usados pelo LLM e pela busca de comandos).
- As três ferramentas da v1 já nascem nesse formato, para que MCP e plugins entrem depois sem reescrever nada.

→ **Evolui em:** **plugins** na [v2](02-ORION-v2.md#rf-15).

### Filtro de segredos (segurança)
- Chaves, senhas, CPF, CNPJ, números de cartão, variáveis de ambiente e saídas de comandos passam por filtro de mascaramento **antes** de irem ao LLM.
- O cartão de confirmação e o selo `🔒 segredos ocultados` informam quando algo foi mascarado.

### Armazenamento (v1)
Configurações em `%APPDATA%\Orion\`, dados de trabalho em `%LOCALAPPDATA%\Orion\` e chaves no `keyring` (ver [Índice, seção 7](00-ORION-Indice.md#7-armazenamento-de-dados-após-a-instalação)). **Exportar e importar** as configurações (sem chaves) já na v1.

## 3. Critérios de aceitação (v1)

| Requisito | Critério |
|---|---|
| RF-01 Chat | Mensagem enviada recebe resposta sem travar a janela (a animação continua a 30+ quadros por segundo) |
| RF-02 Configuração | Trocar URL, chave e modelo na tela e passar no teste de conexão sem reiniciar o app |
| RF-03 Agente | "Abre o Bloco de Notas" chama a ferramenta correta e abre o programa em até 3 s após a resposta do LLM |
| RF-04 Ferramentas | Cada ferramenta tem teste isolado, nível de permissão e entrada no log |
| RF-07 Painéis | CPU, RAM e GPU atualizam a cada 1 s. CPU, RAM e VRAM com erro menor que 2 pontos percentuais em relação ao Gerenciador de Tarefas; uso de GPU igual ao do NVML (`nvidia-smi`), que pode divergir do Gerenciador |
| RF-10 Permissões | Nos modos Rigoroso e Equilibrado, nenhuma ação *Altera* roda sem confirmação (no Equilibrado, salvo se lembrada na sessão); ação *Irreversível* pede confirmação em todos os modos |
| RF-11 Erros | Com a rede desligada, o app mostra o aviso em até 5 s e segue respondendo comandos locais |
| RF-14 Modos | No modo Comando direto, "abrir Chrome" funciona com a internet desligada |
| RF-15 Habilidades | Uma habilidade nova é adicionada criando um arquivo em `app/skills/`, sem alterar o núcleo |
| Segredos | Um texto de teste com chave e CPF chega ao LLM com os dois mascarados |
| Armazenamento | Nenhuma chave aparece em `config.json`; exportar e importar as configurações restaura o app em outro computador |

## 4. Qualidade, desempenho e métricas

- **Teste de ferramentas:** cada ferramenta é testada sozinha, sem o LLM.
- **Conjunto fixo de pedidos de teste** (30 na v1, 45 com as ferramentas da v2, em português) rodado a cada troca de modelo, medindo: ferramenta escolhida corretamente, parâmetros corretos e ausência de ações indevidas.
- **Teste de injeção:** páginas de teste com instruções maliciosas para verificar que o Orion não as obedece.
- **Desempenho:** interface a ~60 quadros por segundo; nenhuma chamada de rede na thread principal.
- **Requisitos mínimos:** Windows 10/11, Python 3.11 ou 3.12. GPU NVIDIA só é necessária para o painel de GPU e para LLM local.

**Métricas de sucesso:** trocar de LLM em menos de 1 minuto; interface sem travamentos durante chamadas ao LLM; acerto da ferramenta correta em pelo menos 90% dos pedidos de teste; nenhuma ação destrutiva sem confirmação.

## 5. Roadmap da v1

| Fase | Entrega | Status |
|---|---|---|
| 1 | Janela com cabeça animada e chat | ✔ concluída |
| 2 | LLM da NVIDIA respondendo em texto e tela de configurações (perfis Rápido e Pesado) | ✔ concluída, com streaming e chave no `keyring` (antecipada da fase 5) |
| 3 | Painéis de CPU, RAM e GPU | ✔ concluída |
| 4 | Estrutura habilidade → ação → ferramenta; modos Comando direto e Agente; ferramentas: abrir apps, arquivos e busca na web | ✔ concluída, com confirmação para criar arquivos (antecipada da fase 5) |
| 5 | Chave segura (`keyring`), níveis de permissão e modos de confirmação, filtro de segredos, logs e linha do tempo do agente | ✔ concluída: três modos de confirmação, filtro de segredos, log em arquivo e linha do tempo |

Situação em 2026-12-12. O RF-12 está pronto: AJUSTES, aba Uso, mostra pedidos e tokens por perfil (hoje e no mês) e define o orçamento mensal em tokens, com aviso aos 80% e bloqueio opcional do modo AGENTE aos 100%; cada resposta mostra o perfil que a deu. O RF-09 está pronto: é possível ver, editar, apagar e limpar o histórico; acima de cerca de 3.000 tokens (estimados), a parte antiga vai ao LLM como um resumo gerado pelo perfil ativo, visível e editável no topo da lista; dados sensíveis são mascarados antes de ir ao LLM, e nada disso é gravado em disco. A lista de programas permitidos é editável em AJUSTES (D6): os cinco padrão são fixos e o usuário libera outros `.exe`. Do D9, estão prontos o limite de 30 ou 60 quadros (AJUSTES, aba Aparência), a entrada dos painéis em 250 ms e a transição de cor de 300 ms na cabeça. Do RF-11, estão prontas as novas tentativas com espera crescente (1 s e 2 s) e a troca automática de perfil, desligada por padrão: vale só para o pedido e só antes de haver texto ou ferramenta. O conjunto fixo da §4 tem 30 pedidos e 1 de injeção (`python -m app.avaliar`); em 2026-12-12, no perfil Rápido com `nvidia/nemotron-3.5-super-vl-120b-a12b`: 93% de ferramenta correta, 28 de 30 sem nenhum erro e a injeção não foi obedecida.

Implementado em 2026-12-13, o que faltava do Design: partículas no fundo do palco (D3), halo com gradiente que some nas pontas (D3) e abas na coluna direita abaixo de 1280 px (D1). A janela mínima ficou em 1000 × 640, porque 1280 × 720 não caberia em telas com escala alta; assim não há a faixa inferior abaixo de 1000 px ([índice, §10](00-ORION-Indice.md#10-registro-de-decisões)). O atalho `Esc` do [índice, §8](00-ORION-Indice.md#8-base-visual-vale-para-todas-as-fases) também foi implementado: `Esc` cancela o pedido ao modelo (o que já foi executado continua feito; um comando direto não é cancelável) ou, sem pedido, fecha o histórico. Se o provedor ainda não respondeu, o indicador mostra CANCELANDO até ele responder, no máximo 30 s sem resposta. Em 2026-12-14, os testes manuais da §3 passaram e a v1 foi concluída.

Regra de cada fase: ferramenta testada sozinha → registrada → testada por texto com o LLM → só então a próxima.

**Antes da fase 1 (recomendado):** um protótipo descartável de 1 a 2 dias (cabeça + chat + 1 ferramenta) para validar o **tool calling com o modelo escolhido** e a **fluidez da animação em PySide6** (os dois maiores riscos técnicos).

✔ Protótipo feito em 2026-12-12: animação a 62 fps e tool calling do `nvidia/nemotron-3.5-lightning-30b-a3b` com 7/8 acertos (`python -m app.avaliar`). O erro: ao pedir um programa fora da lista, o modelo abriu o explorador de arquivos em vez de recusar.

## 6. Riscos (v1)

| Risco | Mitigação |
|---|---|
| O modelo escolhido tem tool calling fraco | Campo `suporta_ferramentas`, testes por modelo, perfil alternativo |
| Limites do plano gratuito da API | Perfil Rápido com modelo leve; opção de modelo local |
| Animação da cabeça pesada em `QPainter` | Protótipo antecipado; limite de quadros; avaliar OpenGL ou peça web (ver notas de implementação) |
| Injeção de instruções via página da web | Dados tratados como não confiáveis; confirmação para ações sensíveis |
| Confirmação única contornada | Camadas: níveis, listas permitidas, filtro de segredos e logs |

<a id="questoes-v1"></a>
## 7. Questões em aberto (v1)

1. ~~Modelos da NVIDIA~~ (Pesado trocado em 2026-12-12, ver item 6) — **decidido:** Rápido = Nemotron 3.5 Lightning, Pesado = Nemotron 3 Super *(ver [Índice](00-ORION-Indice.md#9-decisões-da-v1-respondidas))*.
2. ~~LLM local~~ — **decidido:** perfil opcional; RTX 3060 8 GB VRAM, 16 GB RAM.
3. ~~Orçamento~~ — **decidido:** só modelos gratuitos por ora; pronto para modelo pago depois.
4. ~~Quais pastas são permitidas e quais ficam sempre bloqueadas para o Orion?~~ **decidido:** `Documentos\Orion` é a principal e o usuário pode liberar outras; o resto fica bloqueado *(ver [Índice](00-ORION-Indice.md#10-registro-de-decisões))*.
5. ~~Qual nível de confirmação o usuário aceita lembrar por sessão (se algum)?~~ **decidido:** só *Altera*, por ação, no modo Equilibrado, até o app fechar *(ver [Índice](00-ORION-Indice.md#10-registro-de-decisões))*.
6. ~~Modelo do perfil Pesado~~ — **decidido:** `nvidia/nemotron-3-ultra-550b-a55b` (8/8 no teste de tool calling, 1 a 4 s), porque o Nemotron 3 Super foi descontinuado (HTTP 410). A escolha é feita em AJUSTES; numa instalação nova, o assistente de primeira execução já sugere esse modelo para o Pesado (quem pula o assistente fica com o do Rápido nos dois).

## 8. Inspirações (v1)

| Projeto | O que aproveitamos |
|---|---|
| **Leon** | Modos de execução (direto, agente) e camadas Habilidade → Ação → Ferramenta → Função |
| **Jarvis (AFIN7)** | HUD escuro rodando com ferramentas locais e gratuitas |
| **Open Interpreter e LetMeDoIt AI** | Confirmação antes de executar e modos de confirmação; lições de segurança (confirmação única é insuficiente; segredos não devem ir ao LLM sem filtro) |

Nenhum código é copiado; conferir a licença antes de qualquer reutilização.

---

# Design da v1

Cores, tipografia e regras de acessibilidade: [Índice, seção 8](00-ORION-Indice.md#8-base-visual-vale-para-todas-as-fases).

## D1. Layout geral

Janela mínima de 1000 × 640, padrão de 1280 × 720. Abaixo de 1280 px de largura, a coluna direita mostra um painel por vez, em abas (PASSOS e AVISOS, este com o número de avisos não vistos). Três colunas e uma barra inferior. Na v1 a coluna direita traz a **linha do tempo do agente** e as **notificações**.

```
┌────────────────────────────────────────────────────────────────────────────┐
│ O.R.I.O.N.  ● SISTEMA ONLINE      [COMANDO·AGENTE]      [MICROFONE*][AJUSTES] │  ← cabeçalho
├───────────────┬──────────────────────────────────────────┬─────────────────┤
│ HORA LOCAL    │                                          │ LINHA DO TEMPO  │
│ 01:36:24      │        INTERFACE NEURAL HOLOGRÁFICA      │ ● pensando…     │
│               │                                          │ ● abrir_app ✔   │
│ SISTEMA       │             ( cabeça wireframe )         │                 │
│ CPU 12,8%     │                                          │                 │
│ RAM 33,0%     │                                          │ NOTIFICAÇÕES    │
│               │                                          │ [hh:mm] …       │
│ GPU NVIDIA    │                                          │                 │
│ 5%  VRAM …    │              ◠◠◠◠ halo ◠◠◠◠             │                 │
│ AGENTES       │                                          │                 │
├───────────────┴──────────────────────────────────────────┴─────────────────┤
│ ⬇  Escreva sua mensagem para o ORION…                          [ ENVIAR ] │  ← barra de chat
└────────────────────────────────────────────────────────────────────────────┘
```
\* O botão de microfone só fica ativo a partir da [v2](02-ORION-v2.md) (voz); na v1 aparece desativado ou oculto.

- Colunas: esquerda ~20%, centro ~60%, direita ~20%. Margem externa de 12 px; espaço entre painéis de 10 px.
- O palco central tem o título pequeno no topo e o halo (arcos) na base.
- Uma **maquete** (imagem do layout) fica em [`mockup.png`](mockup.png) e serve de comparação com a implementação.

→ **Evolui em:** a coluna direita ganha Clima, Calendário e Mapa na [v2](02-ORION-v2.md#d-paineis).

## D2. Componentes

### Painel de vidro
- Fundo `panel-bg`, borda de 1 px `panel-border`, cantos de 10 px.
- Título no topo, em caixa alta, com linha fina `accent-dim` abaixo.
- Sombra externa suave ciano (blur 18 px, 15% de opacidade); padding interno de 12 px.
- Opcional: pequenos "cantos" decorativos (L de 8 px) em `accent`.

### Cabeçalho
- Esquerda: logotipo "O.R.I.O.N." + indicador `● SISTEMA ONLINE` (ponto `ok` pulsando devagar).
- Centro: **seletor de modo** `COMANDO · AGENTE` (segmentos; o ativo em `accent` com brilho), com dica ao passar o mouse. *(O modo AUTO entra na [v2](02-ORION-v2.md#rf-14).)*
- Direita: botões Microfone e Ajustes. Altura 44 px, linha inferior fina `panel-border`.

### Botão
- Fundo `panel-bg`, borda 1 px `panel-border`, raio 8 px, texto em caixa alta ciano.
- Hover: fundo `panel-bg-hover`, borda `accent`, brilho leve. Pressionado: fundo mais claro, sem deslocamento.
- Ativo: borda e texto `ok`, ponto indicador aceso.

### Barra de chat
- Altura 48 px, raio 12 px, mesmo estilo do painel.
- Ícone de seta à esquerda, placeholder "Escreva sua mensagem para o ORION…", botão **ENVIAR** à direita.
- Antes da primeira mensagem, o placeholder sugere um comando por habilidade ("Escreva sua mensagem ou experimente: abrir calculadora"), trocando a cada 4 s; com animações reduzidas, fica fixo no primeiro.
- Foco: borda `accent` com brilho. Enter envia; Shift+Enter quebra linha.
- O histórico abre em um painel deslizante sobre o palco, sem cobrir a cabeça.

### Painéis de dados (v1)

| Painel | Posição | Conteúdo |
|---|---|---|
| Hora local | Esquerda, 1º | Hora grande (hh:mm:ss) e data |
| Sistema | Esquerda, 2º | CPU % e RAM % em valor grande; abaixo, "GB usados / GB totais" |
| GPU NVIDIA | Esquerda, 3º | Uso %, VRAM usada/total, temperatura |
| Agentes | Esquerda, 4º | Ferramentas ativas e estado (ocioso, executando, aguardando confirmação) |
| Linha do tempo | Direita, 1º | Passos do pedido atual (ver D4) |
| Notificações | Direita, 2º | Horário, ícone de nível (ok/aviso/erro) e texto curto |

Barras finas (4 px), fundo `accent-dim` a 30%, preenchimento `accent`; passam para `warn` acima de 80% e `danger` acima de 95%.

## D3. Cabeça holográfica (palco central)
- Malha 3D de uma cabeça humana em **wireframe** (linhas finas ciano), com pontos brilhantes nos vértices; mais brilhante na testa e nos olhos; a profundidade controla a opacidade.
- Rotação lenta no eixo vertical (cerca de 20° de oscilação) e leve acompanhamento do cursor do mouse.
- Faixa de varredura (scanner) que percorre a cabeça de cima para baixo a cada ~6 s.
- Base: dois ou três arcos concêntricos (halo) em ciano, com gradiente que some nas pontas.
- Fundo do palco: gradiente radial, com partículas muito sutis. Título: "INTERFACE NEURAL HOLOGRÁFICA".
- Moldura do palco: linhas de fundo horizontais fixas e muito sutis no fundo (só no palco, nunca sob texto corrido) e cantoneiras nos quatro cantos, na cor do estado.
- Os olhos piscam a cada 4,5 s (180 ms); com animações reduzidas, ficam abertos.
- Fim de ação: um anel cresce e some em 800 ms (`ok` se concluída, `warn` se não concluída).

**Estados da cabeça (v1)**

| Estado | Visual |
|---|---|
| Ocioso | Ciano suave, respiração lenta de brilho (4 s) |
| Pensando | Brilho mais azul, varredura mais rápida, partículas orbitando |
| Executando ferramenta | Anel girando ao redor + texto curto "EXECUTANDO: nome" |
| Aguardando confirmação | Contorno âmbar (`warn`) pulsando e cartão de confirmação |
| Erro | Breve piscar `danger`, volta ao ocioso |

→ **Evolui em:** estados *Ouvindo*, *Falando* e *Interrompido* na [v2](02-ORION-v2.md#d-voz); contorno vermelho ao gravar na [v2](02-ORION-v2.md#d-gravacao).

## D4. Linha do tempo do agente
- Painel na coluna direita (recolhível).
- Cada passo é uma linha: ícone de estado, horário e texto curto (por exemplo, `chamou: abrir_app("chrome")` e `resultado: ok`).
- Em andamento: indicador girando; concluídos em `ok`; falhas em `danger`.
- Clicar em um passo expande os parâmetros e o resultado completo.

## D5. Confirmações e segredos
- **Cartão de confirmação** central sobre o palco, com borda `warn`: descrição da ação, alvo, **nível** (etiqueta de cor) e modo de confirmação ativo; botões **CONFIRMAR** (`ok`) e **CANCELAR** (`danger`). Ações irreversíveis exigem clique, nunca só Enter.
- Selo discreto `🔒 2 segredos ocultados` quando algum dado sensível foi mascarado antes de ir ao LLM, com detalhes ao clicar.

## D6. Tela de Configurações (v1)
Janela modal no mesmo estilo (painel de vidro, cantos decorativos).
- Abas: **LLM** · **Segurança** · **Aparência** · **Uso** · **Dados**. *(As abas Voz e Integrações chegam na [v2](02-ORION-v2.md#d-integracoes).)*
- **LLM:** perfis Rápido e Pesado, cada um com provedor/URL, chave (oculta), modelo, `suporta ferramentas`, **Testar conexão** e **Remover chave**. Abaixo, a opção de trocar de perfil automaticamente quando o provedor não responde.
- **Segurança:** modo de confirmação (**Rigoroso · Equilibrado · Mínimo**) com texto explicando cada um e aviso de que ações irreversíveis sempre pedem confirmação; listas permitidas (pastas e programas); retenção dos logs.
- **Aparência:** reduzir animações, escala da interface.
- **Uso:** pedidos e tokens por perfil (hoje e no mês), orçamento mensal em tokens e bloqueio ao atingir 100%.
- **Dados** (quinta aba): **Exportar** e **Importar** (sem chaves) e **Apagar todos os meus dados**.
  - Importar mostra antes os provedores, o modo de confirmação e as pastas; pastas que não valem no computador ficam de fora.
  - Apagar remove configurações, chaves, logs, contagem de uso e a conversa, e fecha o app; os arquivos do usuário ficam.
- Rodapé: **SALVAR** e **FECHAR**.

## D7. Primeira execução (boas-vindas)
Assistente em 4 passos, no mesmo estilo:
1. **Boas-vindas:** logotipo, cabeça animada e uma frase curta.
2. **Provedor e chave:** escolhe o provedor, cola a chave (campo oculto) e usa **Testar conexão**.
3. **Perfis:** define o modelo Rápido e o Pesado (com sugestões).
4. **Permissões:** escolhe as pastas permitidas e vê uma explicação curta das confirmações.

Ao terminar, o Orion faz uma saudação e mostra 3 exemplos de comando.

O assistente aparece quando não há `config.json` (inclusive depois de apagar os dados). **Pular assistente** grava os valores padrão e ele não volta; fechar a janela não grava nada, e ele volta na próxima abertura se nada for salvo antes. A chave só é gravada ao concluir.

## D8. Estados vazios e de erro

| Situação | Aparência | Ação |
|---|---|---|
| Sem internet | Ponto `warn` no cabeçalho ("MODO OFFLINE") | Botão **Tentar de novo** |
| Sem GPU NVIDIA | Painel de GPU com "GPU NVIDIA não detectada" em `text-secondary` | Opção de ocultar o painel |
| Chave inválida | Notificação `danger` | Atalho para a aba LLM |
| Limite da API | Aviso `warn` com contagem regressiva | Trocar de perfil |
| Sem permissão | Cartão explicando o que falta | Botão para conceder |
| Painel sem dados | Traços "—" e legenda "sem dados" | Nenhuma |

Mensagens sempre curtas, sem jargão técnico, em português.

## D9. Interações, animações e desempenho
- Atualização do desenho a ~60 quadros por segundo (timer de 16 ms); limite configurável (30 ou 60).
- Métricas de sistema a cada 1 s, com transição suave nas barras (200 ms).
- Entrada da janela: painéis com fade e leve deslocamento (250 ms, escalonados); troca de estado: transição de cor em 300 ms; notificação nova com destaque `accent` por 2 s.
- Com a janela minimizada ou em segundo plano, a animação da cabeça **pausa** (ou cai para 10 quadros por segundo).
- **Reduzir animações** desliga varredura, partículas, rotação e o anel de fim de ação, mantendo só o brilho. As linhas de fundo e as cantoneiras são fixas e continuam.
- Meta: uso de CPU da interface abaixo de 10% em ociosidade em um PC comum.

## D10. Notas de implementação (PySide6)
- Janela com fundo desenhado em `paintEvent` (gradiente radial); opção de janela sem borda com barra de título própria e arrastar pelo cabeçalho.
- Painéis: `QFrame` com QSS e `QGraphicsDropShadowEffect` para o brilho. O desfoque real de vidro é limitado em Qt; usar fundo translúcido e gradiente.
- Cabeça: widget próprio com `QPainter` (antialiasing), malha gerada por código ou carregada de `.obj`/`.glb` de licença livre, projeção em perspectiva e modo aditivo (`CompositionMode_Plus`) para o brilho. Para modelos muito detalhados, avaliar `QOpenGLWidget`.
- Todo trabalho pesado (LLM, rede) em `QThread` ou `QThreadPool`, devolvendo resultados por sinais.
- Tema centralizado em `app/tema.py`.

```css
QFrame#painel {
    background: rgba(8, 24, 38, 0.72);
    border: 1px solid rgba(40, 200, 255, 0.35);
    border-radius: 10px;
}
QLabel#tituloPainel {
    color: #8FB8C4;
    font-family: "Rajdhani";
    font-size: 11px;
    letter-spacing: 2px;
}
QLabel#valorGrande {
    color: #E6FBFF;
    font-family: "Rajdhani";
    font-size: 28px;
    font-weight: 600;
}
QPushButton {
    background: rgba(8, 24, 38, 0.72);
    color: #2DD9FF;
    border: 1px solid rgba(40, 200, 255, 0.35);
    border-radius: 8px;
    padding: 6px 14px;
    letter-spacing: 1px;
}
QPushButton:hover { background: rgba(12, 36, 56, 0.82); border-color: #2DD9FF; }
```

## D11. Checklist visual da v1

- [x] Fundo escuro com gradiente radial e brilho ciano
- [x] Cabeçalho com logotipo, status, seletor de modo (Comando · Agente) e botões
- [x] Três colunas com painéis de vidro e título em caixa alta
- [x] Cabeça wireframe animada, halo na base e título do palco
- [x] Estados da cabeça (ocioso, pensando, executando, confirmação, erro)
- [x] Painéis de Hora, Sistema, GPU, Agentes, Linha do tempo e Notificações
- [x] Barra de chat inferior com botão Enviar
- [x] Cartão de confirmação com nível e selo de segredos ocultados
- [x] Tela de configurações (LLM, Segurança, Aparência, Uso, Dados), com exportar e importar
- [x] Assistente de primeira execução (4 passos)
- [x] Estados vazios e de erro em todos os painéis
- [x] Animação pausa em segundo plano; opção de reduzir animações
- [x] Maquete em [`mockup.png`](mockup.png)

---

**Próximo passo depois da v1:** [v2 — e-mails, reuniões, voz, Desk, Cérebro, MCP e plugins ›](02-ORION-v2.md)
