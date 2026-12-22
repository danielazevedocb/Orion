# Orion v3 — Acesso remoto, chamados, mapa de projetos e `.exe`

**Navegação:** [Índice](00-ORION-Indice.md) · [‹ v1](01-ORION-v1.md) · [‹ v2](02-ORION-v2.md) · **v3 (esta)**

> **Fase atual:** v3 · **Anterior:** [02-ORION-v2.md](02-ORION-v2.md) · **Base:** [00-ORION-Indice.md](00-ORION-Indice.md)
> **Depende de:** v1 (núcleo, permissões) e v2 (Cérebro, MCP, voz). O mapa de projetos usa as notas e links do Cérebro (RF-18, [v2](02-ORION-v2.md#rf-18)).

## 1. Objetivo da v3

Fechar o ciclo: o Orion passa a **agir em outras máquinas** e no site de suporte, ganha o **mapa de projetos** em grafo (locais e GitHub), vira um programa **instalável** (`.exe`) e fica personalizável (layout, temas, modo compacto). O Cérebro cresce com agentes de base própria e pode ser exposto como servidor MCP.

| Entrega | Requisito |
|---|---|
| Acesso remoto, chamados no suporte e PowerShell | RF-04 (7 a 9) |
| `.exe`, bandeja, atalho global e instalador | RF-08 |
| Agentes com base própria e Cérebro como servidor MCP | RF-18 (parte 2) |
| Mapa de projetos (locais e GitHub) | RF-19 |
| Layout configurável, temas, modo compacto | Design |

**Critério de pronto da v3:** instalar o Orion pelo instalador em outro Windows, abrir pela bandeja com atalho global, executar um comando remoto em uma máquina da lista permitida com confirmação, preencher um chamado no site de suporte (parando antes de enviar para confirmação) e abrir o mapa com os projetos locais e os repositórios do GitHub sem enviar código ao LLM.

<a id="rf-04"></a>
## 2. Requisitos funcionais da v3

### RF-04 Ferramentas da v3 (continuação da tabela da [v2](02-ORION-v2.md#rf-04))

| # | Ferramenta | Descrição | Confirmação |
|---|---|---|---|
| 7 | Acesso remoto (SSH/WinRM) | Executa comandos em máquinas da lista permitida | Para comandos que alteram |
| 8 | Abrir chamados no site de suporte | Preenche o formulário via navegador automatizado, incluindo o ID do RustDesk | **Sempre** antes de enviar |
| 9 | PowerShell | Executa comandos no Windows | Para comandos que alteram |

Notas:
- **RustDesk:** o Orion apenas lê o ID da máquina e abre a sessão; comandos automáticos vão por SSH ou WinRM. O RustDesk sozinho abre uma sessão gráfica, não um terminal.
- **Site de suporte:** Playwright; login no `keyring`; captcha e autenticação em dois fatores exigem ajuda do usuário. Se o sistema tiver API, preferir a API.
- Ferramentas 1 a 3: [v1](01-ORION-v1.md#rf-04-ferramentas-da-v1-uma-por-vez-nesta-ordem); 4 a 6: [v2](02-ORION-v2.md#rf-04).

<a id="rf-08"></a>
### RF-08 Distribuição
- Build com PyInstaller (`--noconsole`), ícone próprio e ícone na bandeja do sistema.
- Depende de RF-15 da [v2](02-ORION-v2.md#rf-15): um plugin poderá declarar ações no menu da bandeja, que só passa a existir aqui.
- Atalho global para chamar o Orion (`Ctrl+Espaço`) e opção de iniciar com o Windows.
- Instalador com Inno Setup (opcional); pasta única (`--onedir`) por padrão, por abrir mais rápido e dar menos alertas que `--onefile`.
- Modelos de voz e de LLM local ficam em pasta separada, fora do `.exe`.
- Desinstalar pergunta se os dados (configurações, logs, notas) também devem ser apagados; versão portátil opcional.
- Em desenvolvimento, o app usa as mesmas pastas de dados do `.exe` ([Índice, seção 7](00-ORION-Indice.md#7-armazenamento-de-dados-após-a-instalação)).
- Alerta do SmartScreen é esperado em `.exe` sem assinatura; assinar no futuro.

<a id="rf-18"></a>
### RF-18 Cérebro — parte 2 (v3)
Depende da versão básica da [v2](02-ORION-v2.md#rf-18).
- **Agentes com base própria:** perfis de agente com conhecimento, persona e ferramentas próprios (ex.: "Projetos", "Reuniões"), cada um consultando só as pastas que o usuário liberar.
- **Cérebro como servidor MCP:** expõe leitura e busca do acervo a outros programas de IA, sempre com controle do usuário sobre o que é exposto (itens privados nunca).

<a id="rf-19"></a>
### RF-19 Mapa de projetos (visão em grafo)
Visualização em grafo, no estilo do "graph view" do Obsidian, dos projetos do usuário, **locais e do GitHub**, junto com notas e reuniões.

**Nós (tipos e cores)**

| Tipo | Origem | Cor |
|---|---|---|
| Projeto local | Pastas configuradas (com `.git` ou marcadas manualmente) | Ciano |
| Repositório GitHub | Conta do usuário (somente leitura) e remotos dos projetos locais | Violeta |
| Nota | Cérebro (v2) | Azul |
| Reunião | Resumos de reuniões (v2) | Âmbar |
| Tarefa ou chamado | Ferramentas do Orion | Verde |
| Tecnologia ou tag | Detectada (linguagens, `package.json`, `requirements.txt`) ou manual | Cinza |

**Conexões**
- Projeto local ↔ repositório GitHub (mesmo remoto)
- Projeto ↔ notas e reuniões que o mencionam
- Projeto ↔ tecnologias que usa; projetos ↔ projetos que compartilham tecnologia ou dependência
- Notas ↔ notas (links `[[ ]]`)

**Comportamento**
- Tamanho do nó proporcional ao número de conexões; brilho maior para projetos com atividade recente.
- Zoom, arrastar, busca por nome, filtros por tipo, por tecnologia e por período, e destaque dos vizinhos ao passar o mouse.
- Clicar em um nó abre um cartão com: resumo (README), tecnologias, últimos commits, issues e PRs abertos (GitHub), notas ligadas e tarefas.
- Ações no cartão: abrir pasta, abrir no editor, abrir no GitHub, "resumir este projeto" e "criar nota".

**Layout e análise**
- **Layout estável:** as posições são calculadas em segundo plano, **salvas e restauradas**, para o mapa abrir sempre igual; botão para recalcular.
- **Estilos de layout:** *Constelação* (forças, padrão), *Orbital* (anéis por número de conexões) e *Galáxia de tags* (agrupado por tecnologia).
- **Grupos nomeados:** detecção de comunidades com nome automático e cor própria.
- **Órfãos e lacunas:** destaque para notas e projetos sem conexões, e links quebrados, com sugestão de ligação.
- **Pastas grandes** recolhem em um nó de metadados, expandindo ao dar zoom.
- **Nota de saúde do projeto:** índice simples a partir de atividade recente, última atualização, issues e PRs abertos e presença de README e testes; exibido no cartão e usado para filtrar ("projetos parados").

**Fontes e sincronização**
- **Local:** varredura periódica das pastas configuradas (somente leitura), com cache.
- **GitHub:** acesso **somente leitura**, de escopo mínimo, por uma destas formas, em ordem de preferência: (1) reaproveitar o login do `gh` CLI, se instalado; (2) fluxo de dispositivo (código mostrado no navegador); (3) token colado manualmente, guardado no `keyring`. Atualização sob demanda e a cada intervalo configurável; funciona sem GitHub (só projetos locais).
- Repositórios privados só aparecem se o usuário permitir, e podem ser ocultados individualmente.

**Privacidade**
- Por padrão, só **metadados e README** podem ir ao LLM, e apenas quando o usuário pedir um resumo; o código-fonte **nunca** é enviado sem pedido explícito.
- Itens e projetos privados nunca vão ao LLM.
- Entrega: projetos locais primeiro e GitHub em seguida.

<a id="futuro"></a>
### Futuro (depois da v3): zoom semântico
Ao entrar em um projeto, mostrar o grafo de código (arquivos, módulos, imports e funções), construído por análise sintática (Tree-sitter), e não por LLM.

### Futuro: ideias para avaliar (sem fase definida)
Vistas na página do assistente comercial [Kobi](https://kobiia.com.br/) em 2026-12-13. Aproveitar só a ideia, nunca nome, personagem, textos ou arte.

- **Timers e lembretes:** habilidade nova ("timer de 10 minutos para a pizza"), também no modo COMANDO, sem IA.
- **"Como está meu PC?":** responder no chat com CPU, RAM e GPU, que os painéis já medem.
- **Desfazer:** ações que movem ou organizam arquivos pedem confirmação e podem ser desfeitas.

Vistas nos READMEs de projetos abertos em 2026-12-13, também só como ideia:

- **Ler a tela:** "que erro é esse?" captura a tela e envia ao modelo, só quando pedido e com confirmação, porque a imagem pode ter segredos que o filtro de texto não mascara ([sosoj92](https://github.com/sosoj92/jarvis-assistant-vocal), [isair](https://github.com/isair/jarvis)).
- **Pausar a escuta:** um botão que desliga o microfone em reuniões, mantendo o chat (com a voz, v2; isair).
- **Ditado em outros programas:** segurar um atalho, falar e colar o texto transcrito (com a voz, v2; isair).
- **Diagnóstico:** um teste em AJUSTES que confere chave, conexão, modelo, pastas e microfone ([OpenJarvis](https://github.com/open-jarvis/OpenJarvis)).
- **Refazer resposta:** editar uma mensagem enviada e pedir de novo a partir dela (isair).
- **Tarefas agendadas:** "todo dia às 9h, resumo de notícias". Como não há ninguém para confirmar, só ações de leitura (OpenJarvis).
- **Selo local ou nuvem:** cada resposta mostra se o pedido saiu do computador (OpenJarvis, que prioriza o modelo local).
- **Configurações prontas:** "só local", "rápido" ou "pesado" num clique no assistente de primeira execução (OpenJarvis).

Fora: instalar habilidades de terceiros, porque roda código alheio no computador.

Fora por ora, por custo alto e pouco ganho: acessórios do personagem, acesso pelo celular por QR Code e widgets na área de trabalho.

<a id="seguranca-v3"></a>
## 3. Segurança específica da v3
- **Acesso remoto:** só máquinas da lista permitida; comandos que alteram pedem confirmação; credenciais no `keyring`; registro completo no log.
- **Chamados:** o formulário é preenchido, mas o envio só ocorre após confirmação com o resumo exato; captcha e 2FA ficam com o usuário.
- **PowerShell:** nível *Altera* (ou *Irreversível* quando apaga/instala); saída passa pelo filtro de segredos.
- **GitHub:** token de escopo mínimo, somente leitura, no `keyring`, revogável nas configurações.
- **Distribuição:** o `.exe` nunca contém chaves; atualizações verificam integridade.

## 4. Critérios de aceitação (v3)

| Requisito | Critério |
|---|---|
| RF-04 (7) | Comando que altera algo em máquina remota só roda após confirmação; máquina fora da lista é recusada |
| RF-04 (8) | O chamado é preenchido e o Orion para antes de enviar, pedindo confirmação |
| RF-04 (9) | Comando PowerShell que apaga ou instala pede confirmação *Irreversível* |
| RF-08 | O instalador cria a bandeja e o atalho global; desinstalar pergunta sobre os dados |
| RF-18 | Um agente "Projetos" só enxerga as pastas liberadas; o servidor MCP não expõe itens privados |
| RF-19 | O mapa abre sempre com as mesmas posições; 300 nós permanecem fluidos; nenhum código-fonte vai ao LLM sem pedido |

## 5. Roadmap da v3

| Fase | Entrega |
|---|---|
| 11 | Acesso remoto (SSH/WinRM), PowerShell e chamados no site de suporte |
| 12 | `.exe`, bandeja, atalho global e instalador; layout configurável, temas e modo compacto; mapa de projetos (locais e GitHub) com layouts, grupos e nota de saúde; Cérebro como servidor MCP e agentes com base própria |

## 6. Riscos (v3)

| Risco | Mitigação |
|---|---|
| Site de suporte muda o layout | Preferir API; testes de regressão da automação |
| Piper (voz) é GPL-3.0 e o `.exe` o distribuiria | Decidir a licença ou trocar o motor antes do build (está isolado em `MotorPiper`) |
| Alerta do SmartScreen no `.exe` | Documentar falso positivo; assinar o executável no futuro |
| Token do GitHub com permissões demais ou vazado | Escopo mínimo, somente leitura, `keyring`, revogável |
| Mapa lento com muitos nós | Cache de posições, cálculo em thread separada, limite de nós e agrupamento |
| Mapa vira um emaranhado | Grupos nomeados, recolher pastas grandes, filtros, destaque de vizinhos e modo Orbital |
| Comando remoto destrutivo | Lista permitida, confirmação, logs |

<a id="questoes-v3"></a>
## 7. Questões em aberto (v3)

1. Qual é o site de suporte? Ele tem API?
2. Quais máquinas remotas entram na lista permitida e qual protocolo cada uma usa (SSH ou WinRM)?
3. Quais pastas locais entram no mapa de projetos e quais contas ou organizações do GitHub? Repositórios privados entram?
4. O mapa deve ficar na v2 junto do Cérebro ou continua na v3?
5. O `gh` CLI já está instalado e autenticado no computador?
6. Distribuir o Orion sob uma licença compatível com a GPL-3.0 do Piper ou trocar o motor de voz?

## 8. Inspirações (v3)

| Projeto | O que aproveitamos |
|---|---|
| **JARVIS AI (Product Hunt)** | Distribuição em pasta única pré-compilada para Windows (`--onedir`) |
| **Obsidian (visão em grafo)** | Grafo de nós e conexões, cores por tipo, tamanho por importância, clique para abrir (imagem de referência do usuário) |
| **Khoj** | Agentes com conhecimento, persona e ferramentas próprios (licença AGPL: só inspiração) |
| **engraph e Stellavault** | Cérebro exposto por MCP |
| **Plugins de grafo do Obsidian (Speed Graph, Advanced Graph View, Astra Graph, Deterministic Graph View, Fast Graph View)** | Layout em segundo plano salvo e restaurado; grupos nomeados; órfãos e links quebrados; layouts Constelação e Orbital; pastas recolhidas em nó de metadados |
| **gh-dashboard** | Nota de saúde por repositório, filtros, login via `gh` CLI, fluxo de dispositivo ou token |
| **Code-Graph e Code-Graph-RAG** | Grafo de código com Tree-sitter (zoom semântico futuro) |

Nenhum código é copiado; conferir a licença antes de qualquer reutilização.

---

# Design da v3

Cores, tipografia e componentes base: [Índice](00-ORION-Indice.md#8-base-visual-vale-para-todas-as-fases). Layout e componentes: [v1](01-ORION-v1.md#design-da-v1). Painel Cérebro e voz: [v2](02-ORION-v2.md#design-da-v2).

## D1. Layout configurável
- Painéis podem ser **reordenados, ocultados e redimensionados** pelo usuário; o layout é salvo em `%APPDATA%\Orion\`.
- Botão **Restaurar layout padrão**.

## D2. Modo compacto
- Janela pequena (barra lateral) com cabeça reduzida, chat e status; as colunas recolhem em ícones.
- Alternância por atalho e pela bandeja.

## D3. Temas
- Tema padrão: ciano. Alternativas (ex.: âmbar, verde, magenta) trocam `accent`, `accent-strong` e `accent-dim`, mantendo `ok`, `warn` e `danger`.
- Contraste mínimo de 4,5:1 mantido em todos os temas.

## D4. Ícone e bandeja
- Ícone próprio (cabeça estilizada em ciano) em 16, 32, 48 e 256 px.
- Menu da bandeja: **Abrir**, **Modo compacto**, **Pausar escuta**, **Configurações**, **Sair**. Fechar a janela minimiza para a bandeja (configurável).

## D5. Mapa de projetos (aba HOLOGRAMA · MAPA)
O palco central ganha duas abas no topo: **HOLOGRAMA** (cabeça) e **MAPA**.

**Aparência**
- Fundo `bg-base` com gradiente radial; nós com brilho e ligações em linhas finas de baixa opacidade que se intensificam ao passar o mouse.
- Cores: projeto local ciano `#2DD9FF`, repositório GitHub violeta `#9B7BFF`, nota azul `#4D8DFF`, reunião âmbar `#FFC857`, tarefa verde `#3DFFB0`, tecnologia cinza `#7D95A3`.
- Tamanho do nó proporcional às conexões; nós com atividade recente pulsam de leve.

**Interações**
- Zoom com roda do mouse, arrastar o fundo, arrastar nós; busca por nome; filtros (tipo, tecnologia, período); destaque dos vizinhos ao passar o mouse e esmaecimento dos demais.
- Clique abre o **cartão do projeto** (README, tecnologias, commits, issues/PRs, notas, saúde) com os botões: abrir pasta, abrir no editor, abrir no GitHub, resumir, criar nota.

**Estilos de layout:** seletor com **Constelação** (padrão), **Orbital** e **Galáxia de tags**; botão **Recalcular**; posições salvas.

**Grupos, órfãos e saúde:** grupos com cor e rótulo; órfãos com contorno tracejado; selo de saúde (verde, âmbar, vermelho) e filtro "projetos parados".

**Estados**

| Situação | Aparência |
|---|---|
| Sem pastas configuradas | Convite para escolher pastas |
| GitHub não conectado | Mapa só com projetos locais e botão **Conectar GitHub** |
| Calculando layout | Barra de progresso fina e nós aparecendo aos poucos |
| Muitos nós | Aviso e agrupamento automático |

**Conectar GitHub:** assistente com três opções, em ordem: usar o `gh` CLI, código de dispositivo (mostrado em um cartão, com botão de abrir o navegador) ou colar token (campo oculto, com aviso de escopo mínimo e somente leitura).

**Desempenho:** limite de nós com agrupamento; cálculo do layout em thread separada; reduzir animações desliga pulsos.

**Implementação (PySide6)**
- **Opção A:** `QGraphicsView` com `networkx` para o layout; simples e 100% nativa, boa até algumas centenas de nós.
- **Opção B:** `QWebEngineView` com Cytoscape, d3 ou Pixi (WebGL); melhor para milhares de nós e animações ricas, com mais peso.
- Recomendação: começar pela A e migrar para a B se o desempenho exigir.

## D6. Checklist visual da v3

- [ ] Layout configurável e botão de restaurar
- [ ] Modo compacto
- [ ] Temas alternativos com contraste mantido
- [ ] Ícone próprio e menu da bandeja
- [ ] Abas HOLOGRAMA · MAPA
- [ ] Nós, cores, tamanhos e brilho do mapa
- [ ] Cartão do projeto e ações
- [ ] Layouts Constelação, Orbital e Galáxia de tags, com posições salvas
- [ ] Grupos, órfãos e selo de saúde
- [ ] Estados do mapa e assistente de conexão com o GitHub

---

**Anterior:** [‹ v2](02-ORION-v2.md) · **Índice:** [00-ORION-Indice.md](00-ORION-Indice.md)
