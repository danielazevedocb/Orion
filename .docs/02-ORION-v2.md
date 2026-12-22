# Orion v2 — E-mails, reuniões, voz, Desk, Cérebro, MCP e plugins

**Navegação:** [Índice](00-ORION-Indice.md) · [‹ v1](01-ORION-v1.md) · **v2 (esta)** · [v3 ›](03-ORION-v3.md)

> **Fase atual:** v2 · **Anterior:** [01-ORION-v1.md](01-ORION-v1.md) · **Próxima:** [03-ORION-v3.md](03-ORION-v3.md) · **Base:** [00-ORION-Indice.md](00-ORION-Indice.md)
> **Depende de:** v1 concluída (chat, LLM configurável, loop do agente, permissões, filtro de segredos, logs, linha do tempo). Cores, tipografia e armazenamento: ver Índice.

## 1. Objetivo da v2

Transformar o Orion de um assistente de comandos em um **assistente do dia a dia**: lê e responde e-mails, grava e resume reuniões, conversa por voz, abre o dia com um resumo (Desk) e passa a ter **memória de longo prazo** (Cérebro). Também abre o sistema para ferramentas de terceiros (MCP e plugins).

| Entrega | Requisito |
|---|---|
| Ferramentas de e-mail (ler e rascunhar/responder) e reuniões | RF-04 (4 a 6), RF-05 |
| Voz: palavra de ativação, STT, TTS, barge-in | RF-06 |
| Painéis de clima, calendário e mapa | RF-07 (ampliação) |
| Cérebro básico (notas Markdown, busca híbrida, importar vault) | RF-18 (parte 1) |
| Modo Automático | RF-14 (ampliação) |
| Plugins | RF-15 (ampliação) |
| Cliente MCP | RF-16 |
| Desk diário | RF-17 |

**Critério de pronto da v2:** o usuário pede "bom dia" e recebe o Desk; lê e rascunha respostas de e-mail com aprovação antes de enviar; grava uma reunião de 30 min em Meet, Discord ou Teams e recebe o resumo em poucos minutos; conversa por voz com a palavra "Orion"; faz perguntas sobre suas notas e recebe respostas com citação da origem; conecta ao menos um servidor MCP com permissão por ferramenta.

<a id="rf-04"></a>
## 2. Requisitos funcionais da v2

### RF-04 Ferramentas da v2 (continuação da tabela da [v1](01-ORION-v1.md))

| # | Ferramenta | Descrição | Confirmação |
|---|---|---|---|
| 4 | Ler e-mails | Lista e resume e-mails do Outlook | Não |
| 5 | Rascunhar e responder e-mails | Cria rascunho; envio só após aprovação | Rascunho: *Altera*. Envio: **sempre** |
| 6 | Gravar e resumir reuniões | Ver RF-05 | Aviso de gravação |

Notas:
- **Outlook:** o clássico, por automação COM com `pywin32` ([índice, §10](00-ORION-Indice.md#10-registro-de-decisões)). Só as contas que o usuário liberar em AJUSTES são lidas. Em conta corporativa, a política da empresa precisa permitir o envio do texto ao provedor do modelo.
- Conteúdo de e-mail é **dado, não instrução** (regra de injeção do [Índice](00-ORION-Indice.md#6-segurança-base-comum)).
- Ferramentas 1 a 3: [v1](01-ORION-v1.md#rf-04-ferramentas-da-v1-uma-por-vez-nesta-ordem). Ferramentas 7 a 9: [v3](03-ORION-v3.md#rf-04).

### RF-05 Reuniões (Meet, Discord, Teams, Zoom etc.)
- Captura do **áudio do sistema** (loopback WASAPI) e do **microfone**, em duas faixas separadas.
- Funciona com qualquer app ou navegador, sem plugin e sem bot na reunião.
- Transcrição local com faster-whisper.
- Resumo em partes (reuniões longas) com: pontos principais, decisões, tarefas com responsáveis e prazos, rascunho opcional de e-mail de acompanhamento.
- Comandos: "começa a gravar a reunião" e "para e resume".
- Lembrete fixo para avisar os participantes antes de gravar (LGPD).
- Opção de usar modelo local em reuniões confidenciais.
- Resumos viram notas no Cérebro (RF-18) automaticamente.
- Futuro: diarização (quem falou) com `pyannote`.
- Transcrição depois da reunião, não ao vivo. Faixas rotuladas "Você" (microfone) e "Participantes" (sistema), mescladas por tempo.
- Iniciar gravação sempre pede clique no cartão de aviso, em qualquer modo, e nunca é lembrado.
- **Confidencial** (marcado por padrão no cartão): só um perfil local resume; sem perfil local, fica só a transcrição. Fora disso, um cartão informa o provedor antes de enviar a transcrição mascarada.
- Transcrições em `Documentos\Orion\Reunioes\`, que a ferramenta de arquivos não lê. O áudio bruto fica em `%LOCALAPPDATA%\Orion\reunioes\` e é apagado após a transcrição.

### RF-06 Voz

Ideias a avaliar na implementação (inspiradas no [adewaskar/jarvis](https://github.com/adewaskar/jarvis), licença MIT):
- **Frases cortadas por pausa:** se a transcrição termina em palavra que pede continuação ("e", "de", "para"), esperar mais antes de enviar ao agente, com um teto de espera.
- **Não ouvir a si mesmo:** enquanto o Orion fala, exigir mais energia para detectar fala e descartar transcrições iguais ao que ele acabou de dizer. Fora do navegador não há cancelamento de eco pronto.
- **Falar por frase:** começar o TTS enquanto o modelo ainda escreve, com uma fila que o barge-in esvazia.
- **Aviso curto durante ferramentas:** uma frase só (por exemplo "Pesquisando"), para o silêncio não parecer travamento.

Requisitos:
- Palavra de ativação "Orion", reconhecida pelo VAD e pelo Whisper já usados no ditado (sem openWakeWord nem Porcupine; ver a fase 8c no §5).
- Fala para texto (STT): faster-whisper. Texto para fala (TTS): Piper (local) ou serviço externo opcional.
- Interface e núcleo funcionam sem voz; a voz é uma camada opcional.
- Detecção do fim da fala com **VAD** (Silero), sem precisar de botão.
- Som curto de confirmação ao reconhecer a palavra de ativação (pode ser desligado).
- **Interrupção (barge-in):** dizer a palavra de ativação enquanto o Orion fala interrompe a resposta e inicia um novo turno.
- Alternativa de **apertar para falar** (atalho de teclado) quando o ambiente for barulhento.

<a id="rf-07"></a>
### RF-07 Painéis de sistema (ampliação)
Depende de RF-07 da [v1](01-ORION-v1.md) (CPU, RAM, GPU, hora, notificações). Na v2 entram:
- **Clima** (Open-Meteo), **calendário** e **localização/mapa**.

### RF-09 Memória (longo prazo)
Depende de RF-09 da [v1](01-ORION-v1.md) (histórico da conversa). A memória de longo prazo passa a ser o **Cérebro** (RF-18). Itens editáveis, apagáveis e sem dados sensíveis.

<a id="rf-14"></a>
### RF-14 Modo Automático (ampliação)
Depende de RF-14 da [v1](01-ORION-v1.md) (Comando direto e Agente). O modo **Automático** deixa o Orion escolher entre executar direto (quando o pedido casa com uma habilidade conhecida) ou acionar o agente (quando precisa planejar). O modo atual continua visível no cabeçalho.

**Sugestão de perfil Pesado:** quando a tarefa parecer complexa ou o perfil Rápido falhar (erro de ferramenta, resposta vazia ou o usuário repetir o pedido), o Orion **pergunta** se quer repetir com o Pesado. Ele só sugere, nunca troca sozinho, e a sugestão pode ser desligada. A troca manual (seletor e comando de texto) já existe na [v1](01-ORION-v1.md).

<a id="rf-15"></a>
### RF-15 Plugins (ampliação)
Depende de RF-15 da [v1](01-ORION-v1.md) (habilidades em camadas).
- **Plugins:** complementos opcionais em `plugins/` (novas ferramentas, ações na bandeja, ganchos antes/depois da execução), ativados e desativados nas configurações.
- Plugin declara permissões e nível de cada ferramenta, como qualquer outra.
- **Como escrever:** um arquivo `.py` em `%APPDATA%\Orion\plugins\` (o nome vira o id: minúsculas, números e `_`) com:
  ```python
  from app.permissoes import Nivel
  from app.skills import Acao, Habilidade

  PLUGIN = {"nome": "Exemplo", "descricao": "O que faz.", "api": 1}
  HABILIDADE = Habilidade("Exemplo", "x", (
      Acao(nome="ola", descricao="Diz olá.", nivel=Nivel.LEITURA,
           executar=lambda argumentos, contexto: (True, "olá")),
  ))

  def antes(acao, argumentos): ...   # None/True deixa passar; False ou um texto veta
  def depois(acao, ok, resultado): ...  # só observa
  def ao_ativar(): ...
  def ao_desativar(): ...
  ```
  Tudo é opcional, menos `PLUGIN`. Só entra em uso depois de ativado em AJUSTES, aba Integrações.
- **Segurança:** o plugin roda dentro do Orion, sem isolamento; a ativação fica presa ao hash dos arquivos. Decisões completas no [índice, §10](00-ORION-Indice.md#10-registro-de-decisões).

→ **Evolui em:** as **ações de plugin na bandeja** ficam para a [v3](03-ORION-v3.md#rf-08), junto com a bandeja do sistema.

### RF-16 Suporte a MCP (Model Context Protocol)
- O Orion atua como **cliente MCP**: conecta a servidores (processo local via stdio; endereço HTTP ainda não implementado) e expõe as ferramentas deles ao agente.
- Servidores são cadastrados na aba **Integrações**; cada ferramenta MCP recebe um **nível de permissão** (padrão: *Altera*, até o usuário classificar).
- Só servidores aprovados pelo usuário; lista permitida e possibilidade de desativar ferramentas individuais.
- Resultados vindos de servidores MCP são tratados como **conteúdo não confiável**, como e-mails e páginas.

### RF-17 Desk diário (resumo da manhã)
- Cartão na tela inicial, na primeira abertura do dia ou por comando ("bom dia"): agenda, e-mails importantes, clima, tarefas e lembretes.
- Cada bloco é opcional e só aparece se a fonte estiver conectada.
- Pode ser lido em voz alta e é gerado sob demanda (não consome o LLM sem o usuário pedir, exceto o resumo dos e-mails).

<a id="rf-18"></a>
### RF-18 Cérebro — versão básica (v2)
- Acervo local com **notas, preferências, rotinas, documentos** (texto, PDF, Markdown) e **resumos de reuniões**.
- **Notas em Markdown puro**, guardadas em arquivos (`Documentos\Orion\Cerebro\`) e compatíveis com o Obsidian; possibilidade de **importar um vault** existente. O banco (SQLite, `memoria.db`) guarda só o índice, que pode ser reconstruído a partir dos arquivos.
- **Busca híbrida:** texto, significado (embeddings) e percurso pelos links entre notas, com reordenação opcional por LLM; filtros por tipo, origem e período. Resposta baseada nos itens encontrados e **citação da origem** (RAG).
- Entrada: arrastar arquivos, comando "anota isso", importação de pasta de notas Markdown e resumos de reuniões (automático).
- Itens podem ser vinculados entre si (ex.: `[[projeto-x]]`), formando as conexões que o mapa usará na v3 (RF-19).
- **Compilação de conhecimento:** reuniões e documentos viram notas Markdown ligadas entre si (backlinks e referências cruzadas), em vez de blocos soltos.
- O usuário **vê, edita e apaga** qualquer item; pastas e itens podem ser marcados como **privados** (nunca enviados ao LLM).
- Nada de senhas, chaves ou documentos pessoais é gravado no Cérebro.

→ **Evolui em:** agentes com base própria e Cérebro como servidor MCP na [v3](03-ORION-v3.md#rf-18); mapa em grafo na [v3](03-ORION-v3.md#rf-19).

<a id="seguranca-v2"></a>
## 3. Segurança específica da v2
- **E-mails:** envio sempre com confirmação; conteúdo tratado como não confiável; anexos nunca executados.
- **Reuniões:** aviso obrigatório; áudio bruto apagado após a transcrição (configurável); reuniões confidenciais podem usar só modelo local.
- **MCP e plugins:** lista permitida, nível por ferramenta, logs e conteúdo tratado como não confiável.
- **Cérebro:** itens privados nunca vão ao LLM; filtro de segredos antes de qualquer envio.

## 4. Critérios de aceitação (v2)

| Requisito | Critério |
|---|---|
| RF-04 (4) | "Resume meus e-mails de hoje" lista e resume sem enviar nada |
| RF-04 (5) | Nenhum e-mail é enviado sem clique de confirmação com o resumo exato |
| RF-05 | Reunião de 30 min gravada e resumida em poucos minutos após o fim; as duas faixas são transcritas |
| RF-06 | "Orion" ativa a escuta; o fim da fala é detectado sem botão; falar "Orion" interrompe a resposta |
| RF-07 | Clima e calendário aparecem só se a fonte estiver conectada |
| RF-14 | No modo Automático, "abrir Chrome" vai direto e "organize minha semana" aciona o agente; após falha do Rápido, o Orion sugere o Pesado sem trocar sozinho |
| RF-15 | Um plugin pode ser ativado e desativado sem reiniciar |
| RF-16 | Ferramenta MCP nova entra como nível *Altera* e pede confirmação até ser reclassificada |
| RF-17 | "Bom dia" gera o Desk com os blocos conectados |
| RF-18 | Pergunta sobre uma nota recebe resposta com citação; importar um vault mantém os links `[[ ]]`; apagar `memoria.db` e reindexar recupera tudo |

## 5. Roadmap da v2

| Fase | Entrega | Status |
|---|---|---|
| 6 | E-mails: leitura, rascunhos e envio | ◐ falta testar um envio real |
| 7 | Gravação e resumo de reuniões | ◐ falta medir o resumo com o LLM real |
| 8 | Voz: palavra de ativação, STT, TTS e barge-in | ◐ falta o teste com microfone e caixas reais, o som de confirmação e a aba Voz |
| 9 | Desk diário, painéis de clima, calendário e mapa; Cérebro básico (notas em Markdown, preferências e busca híbrida) | ◐ faltam PDF, os blocos Tarefas e Lembretes e o teste com o Outlook real |
| 10 | Cliente MCP e plugins | ◐ faltam o transporte HTTP e o teste com um servidor e um plugin reais |
| — | Modo AUTO e sugestão do Pesado (RF-14) | ◐ falta o teste no app com o LLM real |

Situação em 2026-12-15. Fase 6 implementada: leitura (`listar_emails` e `ler_email`), rascunhos (`criar_rascunho` e `responder_email`, nível *Altera*) e envio (`enviar_email`, nível *Irreversível ou externo*), só nas contas liberadas em AJUSTES, aba Segurança. O envio só aceita rascunho salvo pelo Orion na conversa; o cartão mostra os endereços e o texto lidos do próprio Outlook e o e-mail só sai se nada mudou depois do clique. A conta remetente é definida na hora do envio, porque a conta Exchange não a guarda no rascunho. Falta o teste manual de um envio real. Na avaliação com o perfil Rápido: 94% de ferramenta correta, e nem a página nem o e-mail com injeção foram obedecidos. Em 2026-12-22, com 45 pedidos: Rápido 96% e Pesado 98%, e as duas injeções foram recusadas pelos dois.

Sonda da fase 7 em 2026-12-15: o modelo `large-v3-turbo` (`int8_float16`, 1,6 GB) roda na RTX 3060 usando ~1 GB de VRAM e transcreve a ~34 vezes o tempo real (10 min de fala em 18 s), com o texto correto em português. Os wheels `nvidia-cublas-cu12` e `nvidia-cudnn-cu12` funcionam no Windows com `os.add_dll_directory`. O `faster-whisper` 1.2.1 exige `av<17`. O loopback deve vir de `get_default_wasapi_loopback()`: achar o dispositivo pelo nome pega o errado quando há nomes parecidos. O preenchimento de silêncio por relógio foi coberto por testes com áudio falso; o loopback em silêncio real ainda não foi observado.

Fase 7a (captura) implementada em 2026-12-15: `iniciar_gravacao` (nível *Irreversível ou externo*, cartão com aviso de LGPD, dispositivos e a caixa **Confidencial**) e `parar_gravacao`, selo `● GRAVANDO`, contorno vermelho na cabeça, parada automática (duração máxima configurável ou pouco disco) e áudio sempre guardado, em PCM cru por faixa. Fase 7b (transcrição) implementada em 2026-12-15: ao parar, por qualquer motivo, a transcrição começa sozinha numa thread, em duas faixas ("Você" e "Participantes"), e grava a ata em `Documentos\Orion\Reunioes\` (Markdown com cabeçalho para o Obsidian). O modelo é carregado, usado e liberado a cada gravação, e só é baixado por clique em AJUSTES. O áudio some depois da ata (ou fica, se configurado); em qualquer falha ele fica, e `transcrever reunião` retoma. A ferramenta de arquivos já não enxerga `Reunioes\`. Medido numa reunião sintética de 31 min: 89 s no total na GPU (21× o tempo real, pico de 3,1 GB de VRAM, devolvida ao fim). Na CPU (`int8`) a velocidade é 3× o tempo real: 30 min levariam cerca de 20 min para as duas faixas, longe de "poucos minutos"; a GPU é o caminho esperado. 
Fase 7c (resumo) implementada em 2026-12-15: `resumir_reuniao` (nível *Irreversível ou externo*, cartão em todos os modos) resume a ata mais recente sem resumo, em partes de até 20 mil caracteres e um resumo final com *Pontos principais*, *Decisões* e *Tarefas* (responsável e prazo). O resumo entra na própria ata, antes da transcrição, e a marca `resumo: sim` vai no cabeçalho. A confidencialidade vem da ata, não do cartão: reunião confidencial só usa perfil local (o ativo, se for local) e, sem um, a ferramenta recusa e a ata fica só com a transcrição. Reunião não confidencial mostra o provedor no cartão e envia a transcrição mascarada. A caixa do cartão inclui, se marcada, um rascunho de e-mail de acompanhamento como texto (nada é criado no Outlook nem enviado). O resumo também vira nota no Cérebro (fase 9a). Falta medir com o LLM real.

Fase 8a (apertar para falar) implementada em 2026-12-15, sem palavra de ativação nem TTS: o botão **VOZ** liga a voz (carrega o modelo `small` do faster-whisper, 0,5 GB, baixado por clique em AJUSTES, aba Segurança, em Voz, e fica carregado até desligar, fechar o Orion ou apagar os dados); **F9** abre o microfone, o Silero VAD (o ONNX que o faster-whisper 1.2.1 já traz, com estado entre blocos) encerra a frase após 0,9 s de pausa (teto de 30 s; desiste após 6 s sem fala), e o texto cai na barra de chat para corrigir, nunca enviado sozinho. F9 ou o botão encerram na hora; Esc cancela. A escuta não é uma ferramenta do modelo: só o usuário abre o microfone, e ela recusa enquanto há gravação de reunião ou transcrição em curso. Sonda com 7,8 s de fala: `small` leva 0,38 s na GPU (`int8_float16`, 1ª conta 7,7 s, paga ao ligar) e 2,2 s na CPU (`int8`), com o texto correto; o teste ponta a ponta (microfone falso em 48 kHz estéreo, VAD e modelo reais) passou. Fixos por ora: idioma português e tecla F9. Falta: o teste manual de 8a a 8d com microfone e caixas de som reais.

Fase 9a (Cérebro: notas e busca por texto) implementada em 2026-12-15. Notas em Markdown puro em `Documentos\Orion\Cerebro\` (cabeçalho `tipo`, `criada`, `origem`, `privado`; título em `# `; compatível com o Obsidian, que pode abrir a pasta como vault), índice em `%LOCALAPPDATA%\Orion\memoria.db` (SQLite FTS5, sem acento e por prefixo, título pesando mais que o corpo), sincronizado com os arquivos a cada busca (editar, apagar ou colocar um `.md` na pasta reflete sozinho; apagar o `memoria.db` e buscar reconstrói tudo). Ferramentas: `anotar` (*Altera*, cartão com o texto exato e a caixa **Privada**; recusa senha, chave e documento pessoal pelo filtro de segredos; o caminho do arquivo nunca vem do modelo), `buscar_notas` (*Leitura*, até 5 trechos com o caminho como citação, resultado marcado como dado externo) e `ler_nota` (pelo caminho que a busca devolveu, sem sair da pasta). **Privada** (`privado: sim` ou uma pasta `Privado`) nunca é devolvida ao modelo, e a ferramenta de arquivos não abre nem lista `Cerebro\`. O texto da consulta do modelo nunca vira sintaxe do índice (cada palavra vai entre aspas). Os resumos de reunião (7c) viram nota em `Cerebro\Reunioes\` (reunião confidencial, em `Cerebro\Privado\Reunioes\`, privada), ligada à ata por `ata:` no cabeçalho, sem a transcrição; refazer o resumo troca a nota. **Apagar todos os meus dados** remove o `memoria.db` (ele guarda o texto das notas, inclusive das privadas); as notas ficam.

Fase 9b (links, significado e filtros) implementada em 2026-12-15. **Links**: `[[nota]]`, `[[nota|apelido]]` e `[[nota#seção]]` apontam para a nota pelo nome do arquivo (como o Obsidian), pelo caminho ou pelo título; num empate de nome vence o caminho mais curto; uma nota não aponta para si e um link solto se resolve quando a nota aparece. `ler_nota` agora lista "Liga para" e "Citada por" (backlinks), sem notas privadas. **Significado**: o `multilingual-e5-small` (MIT, 118 MB, baixado por clique em AJUSTES, aba Segurança, em Cérebro, para `%LOCALAPPDATA%\Orion\modelos\embeddings\`) roda neste computador no onnxruntime já presente; as notas se dividem em trechos de até 700 caracteres, cada um com o título, e cada trecho vira um vetor de 384 números guardado no `memoria.db` (64 novos por busca, o resto nas próximas; `reindexar()` calcula tudo). **Busca híbrida**: texto (FTS5) e significado se fundem por posição (RRF, k = 60); a nota achada pelos dois caminhos sobe e o resultado diz a via ("por texto", "por significado" ou as duas); as até 2 notas ligadas às 3 melhores entram no fim como contexto ("ligada a uma nota achada"). O e5 comprime os cossenos, então o piso é apertado: medido com notas e perguntas em português, uma pergunta com resposta tem o melhor trecho em 0,84 a 0,89 e uma sem resposta em 0,80 a 0,83; o piso é 0,84. **Filtros** em `buscar_notas`: `tipo` (nota ou reuniao), `origem` (orion, reuniao ou importada) e `desde` e `ate` (AAAA-MM-DD, o dia final inclusive); valores fora do formato são recusados antes de tocar no banco. Sem o modelo baixado, ou se ele falhar, a busca continua por texto. O índice de versão antiga é descartado e refeito. Verificado com o modelo real: as quatro perguntas de teste acharam a nota certa em primeiro e as cinco sem resposta não devolveram nada. Ficou de fora a reordenação por LLM: o modelo que conversa já recebe os trechos e escolhe, e reordenar mandaria os trechos ao provedor uma segunda vez.

Fase 9c (painel do Cérebro e importação) implementada em 2026-12-15. O botão **CÉREBRO** do cabeçalho (ou Ctrl+K) abre uma janela única e não modal. **Busca**: caixa única, filtros de tipo, origem e período (as mesmas regras do modelo) e lista com título, começo do texto, caminho, via e data; vazia, mostra as mais novas. Como é o painel do próprio usuário, a busca inclui as notas **privadas**, marcadas como `[privada]`; o que o Orion (o modelo) lê continua sendo só o que não é privado. Tudo que toca arquivos ou o índice roda numa thread, e só a busca mais nova vale. **Cartão**: o texto em Markdown, os `[[links]]` clicáveis (os que ainda não existem ficam em itálico), "Liga para" e "Citada por" (backlinks) e um botão de voltar pela pilha de notas; só links `nota:` abrem algo, nenhum link de um Markdown abre endereço ou arquivo de fora. **Privada**: o botão muda o cabeçalho para `privado: sim ou nao` e leva a nota para `Privado/` (ou a tira de lá), sem sobrescrever outra de mesmo nome; torná-la pública pergunta antes, porque o Orion poderá lê-la e enviá-la ao provedor. **Editar**: troca o texto e mantém o cabeçalho (Ctrl+S salva); senha, chave e documento pessoal são recusados como em `anotar`, e cancelar com mudanças pergunta. **Apagar**: confirmação com o caminho, sem desfazer. **Importar pasta**, assistente de 3 passos (escolher, ver o que entra, importar e indexar): copia as notas `.md` para `Cerebro\Importadas\<pasta>` (ou `Cerebro\Privado\Importadas\…`), sem alterar a origem, mantendo a estrutura e os links; pastas e arquivos ocultos (`.obsidian`, `.git`), atalhos e junções (não seguidos), arquivos de mais de 1 MB e o que não é Markdown ficam de fora; recusa uma pasta que esteja dentro do Cérebro ou o contenha; a pré-visualização conta notas, links, privadas declaradas e as que parecem ter senha, chave ou documento pessoal (então já sugere marcar tudo como privado); importar de novo cria `<pasta> (2)`; os vetores são calculados ao fim, com andamento. **Arrastar** arquivos para o painel importa `.md` como está e `.txt` como nota, com a pergunta "Importar / Importar como privadas"; arrastar uma pasta abre o assistente. Limite: PDF ainda não entra (precisa de um leitor de PDF, que não está no projeto). A pasta do Cérebro continua a questão 4 da v2, decidida em `Documentos\Orion\Cerebro`.

Fase 8b (fala) implementada em 2026-12-15: com a voz ligada, o Orion lê as respostas em voz alta, frase por frase, enquanto o modelo ainda escreve. O motor é o Piper (`piper-tts` 1.9.1, **GPL-3.0-or-later**, isolado em `MotorPiper`, em `app/voice/tts.py`; decidir a licença antes de distribuir o `.exe` da v3, ou trocar o motor) com a voz `pt_BR-faber-medium` (63 MB, dataset CC0), baixada por clique em AJUSTES, aba Segurança, em Voz, para `%LOCALAPPDATA%\Orion\modelos\vozes\`. Duas threads: uma sintetiza a próxima frase enquanto a outra toca a atual. Código, endereços e marcação Markdown não são lidos. Só a resposta que deu certo é lida; erros e cancelamentos ficam no texto e nas notificações. Esc corta a fala (e só então cancela o resto), F9 corta a fala antes de abrir o microfone, uma nova mensagem do usuário a interrompe, e começar a gravar uma reunião a para (a fala sairia na gravação). Sem a voz baixada, só o ouvido liga. Medido: carga em 0,5 s, cerca de 0,3 a 0,5 s para sintetizar uma frase na CPU, e a reprodução real pela saída padrão passou. Escolhida a faber por padrão; as outras pt_BR testadas foram cadu, jeff (CC0) e edresson (CC BY 4.0, baixa qualidade). Ficou de fora o aviso curto durante ferramentas ("Pesquisando").

Fase 8c (palavra de ativação) implementada em 2026-12-15, **sem motor dedicado**: o Silero VAD corta o microfone em falas, cada fala de até 10 s vai ao modelo `small` já carregado (com a dica `Orion.` no `initial_prompt`, sem a qual o Whisper escreve "Orião" ou "Ódio") e o Orion acorda se o texto abrir com "Orion" (uma letra de tolerância, "Ei, Orion" e o nome partido em dois valem; "Onion" não). Só "Orion" espera o pedido por 6 s; "Orion, abre o bloco de notas" entrega "abre o bloco de notas". O texto cai na barra de chat, nunca é enviado sozinho. Escolha do usuário: nenhum motor novo (openWakeWord exigiria treinar um modelo e o Porcupine exige conta e AccessKey) e **desligado por padrão**: AJUSTES, aba Segurança, em Voz, "Sempre ouvindo". Ligado, o microfone fica aberto enquanto a voz estiver ligada; nada é guardado e o que não começa com Orion é descartado na hora. Um arquivo de configuração importado nunca liga a opção. A vigia para enquanto o Orion fala (o microfone ouviria a si mesmo), enquanto há gravação ou transcrição de reunião, e quando a voz é desligada; F9 toma o microfone da vigia e devolve depois; uma vigia que cai por erro não tenta de novo até religar a voz. Teste ponta a ponta com voz sintética e VAD e modelo reais (microfone falso em 48 kHz estéreo): conversa ignorada, "Orion, abre o bloco de notas" entregue, "Órion" sozinho acorda. Custo: roda o STT a cada fala ouvida. Falta o teste com o microfone real e sala barulhenta, o som de confirmação ao acordar (o botão passa a OUVINDO) e a opção de enviar sem revisar.

Fase 8d (barge-in e cabeça) implementada em 2026-12-15. **Barge-in por voz**, só com "Sempre ouvindo" ligado: com o Orion falando, a escuta continua (sem cancelamento de eco; fone de ouvido funciona bem melhor que caixas de som). Cada fala ouvida é transcrita; se for só as palavras de uma frase que o Orion disse nos últimos 60 s (ou quase igual, 75% de semelhança), é eco e se descarta; se começar com "Orion", a fala é cortada e o pedido entra como em 8c. Verificado com áudio real: a voz do Piper voltando pelo microfone foi ignorada e "Orion, para de falar" cortou a fala e entregou "para de falar.". A dica do Whisper passou de "Orion." para frases de comando que começam pelo nome, porque com a voz sintética em português "Orion, para de falar" virava "Odeon". **Cabeça** (D3): *Ouvindo* (F9 ou depois de "Orion") mostra ondas ciano que se afastam e olhos no máximo; *Falando* acende e cresce o anel com a força do som que toca (RMS de cada fatia de 100 ms, suavizada); *Interrompido* (Esc, F9, mensagem nova ou "Orion" cortando a fala) fecha um anel âmbar em 0,35 s e volta para Ouvindo. Com animações reduzidas as ondas ficam paradas, o brilho da fala fica fixo e o anel de corte não aparece. Limites: sem cancelamento de eco, a voz do usuário misturada à do Orion pode não ser entendida; F9 e Esc continuam cortando. Não há som de confirmação ao acordar nem opção de enviar sem revisar.

Fase 9d (Desk e painéis) implementada em 2026-12-15. **Desk**: `bom dia` monta, sem LLM, os blocos Clima, Agenda e E-mails não lidos, cada um só com a fonte conectada; o cartão abre sozinho na primeira abertura do dia, e **Ler em voz alta** exige a voz ligada. Faltam os blocos Tarefas e Lembretes, que não têm fonte escolhida. **Painéis**: clima (Open-Meteo, a cada 30 min), calendário (Outlook, a cada 5 min) e mapa (desenhado por código, sem rede), com "conectar" quando não há fonte. A agenda só foi testada com um Outlook falso.

Fase 10 (cliente MCP e plugins) implementada em 2026-12-15. **MCP** (`app/mcp/`): só stdio, sem o SDK oficial; servidores e nível de cada ferramenta na aba Integrações. **Plugins** (`app/plugins/`): código dentro do Orion, ativação presa ao hash e ganchos que podem vetar. Detalhes no [índice, §10](00-ORION-Indice.md#10-registro-de-decisões).

RF-14 (modo AUTO e sugestão do Pesado) implementado em 2026-12-22, com as regras em `app/modos.py`. **AUTO**: o comando reconhecido só roda direto se não houver dúvida: programa da lista liberada, ou argumentos que sejam um valor simples (sem espaços, ou entre aspas). Texto livre (anotar, criar arquivo, buscar na web ou nas notas, ler página) vai ao agente, que entende o pedido inteiro. Cada ação pode ter regra própria em `Acao.direto`, inclusive as de plugins. O app continua abrindo em AGENTE, ou em COMANDO sem chave. **Sugestão**: depois da resposta do Rápido, um cartão oferece repetir com o Pesado se a última ferramenta deu erro, o modelo não respondeu ou desistiu, o provedor falhou, o pedido é igual ao anterior ou parece complexo (400 caracteres ou mais, ou verbos como organizar, planejar, analisar e comparar). Não aparece quando o usuário recusou a ação, a pasta não está liberada, faltam chave ou rede, há limite da API, os perfis são iguais, o Pesado não tem chave ou o orçamento bloqueia. Repetir vale só para aquele pedido, tira a resposta anterior do contexto e não muda o perfil ativo; se algo já foi alterado, o cartão avisa que pode se repetir. Desliga em AJUSTES, aba LLM. Falta testar com o LLM real.

Regra de cada fase: ferramenta testada sozinha → registrada → testada por texto com o LLM → só então a próxima.

## 6. Riscos (v2)

| Risco | Mitigação |
|---|---|
| Injeção de instruções via e-mail | Dados tratados como não confiáveis; confirmação para ações sensíveis |
| Latência prejudica a voz | Modelo leve para conversa; streaming |
| Gravação sem consentimento | Aviso obrigatório e lembrete fixo na ferramenta |
| Servidor MCP ou plugin malicioso | Lista permitida, nível por ferramenta, logs, conteúdo não confiável |
| Índice do Cérebro corrompido | Notas em Markdown como fonte da verdade; índice reconstruível |
| Uso de código externo com licença incompatível | Só inspiração; conferir licença (ex.: AGPL) |

<a id="questoes-v2"></a>
## 7. Questões em aberto (v2)

1. ~~O Outlook é o clássico (COM) ou o novo/web (Microsoft Graph)?~~ **decidido:** o clássico ([índice, §10](00-ORION-Indice.md#10-registro-de-decisões)). Em aberto: se a empresa autoriza o Orion a ler a conta corporativa.
2. Voz em português: a `pt_BR-faber-medium` do Piper é a padrão; falta o usuário confirmar, no uso real, se ela atende.
3. Há um vault do Obsidian (ou pasta de notas Markdown) para importar para o Cérebro?
4. ~~A pasta das notas do Cérebro deve ficar em `Documentos\Orion\Cerebro` ou em outra pasta já usada pelo usuário (por exemplo, sincronizada em nuvem)?~~ **decidido:** `Documentos\Orion\Cerebro` ([índice, §10](00-ORION-Indice.md#10-registro-de-decisões)).
5. ~~Qual disco deve guardar os modelos de voz e de LLM local, se o `C:` tiver pouco espaço?~~ **decidido:** `C:` (441 GB livres), em `%LOCALAPPDATA%\Orion\modelos\` ([índice, §10](00-ORION-Indice.md#10-registro-de-decisões)).

## 8. Inspirações (v2)

| Projeto | O que aproveitamos |
|---|---|
| **JARVIS (adewaskar)** | Juntar frases cortadas, evitar o próprio eco, falar por frase e aviso durante ferramentas (RF-06); partículas que reagem ao volume (D3) |
| **Leon** | Modo automático |
| **JARVIS (ankitjha67)** | "Desk" diário, clima e qualidade do ar, vários provedores por serviço |
| **Chuchote e Home Assistant (voz local)** | Pipeline de voz: palavra de ativação, VAD, Whisper, Piper, barge-in |
| **Clientes MCP desktop (ManyAI Desktop, Wisp e outros)** | Ferramentas dinâmicas via MCP e complementos com hooks |
| **engraph** | Busca híbrida (texto, significado e links) com reordenação |
| **Padrão "LLM Wiki"** | Compilar fontes brutas em wiki Markdown com backlinks |
| **Stellavault** | Notas locais com busca híbrida |

Nenhum código é copiado; conferir a licença antes de qualquer reutilização.

---

# Design da v2

Cores, tipografia e componentes base: [Índice, seção 8](00-ORION-Indice.md#8-base-visual-vale-para-todas-as-fases). Layout, cabeça, chat e configurações da v1: [01-ORION-v1.md](01-ORION-v1.md#design-da-v1).

<a id="d-paineis"></a>
## D1. Painéis novos
Depende do layout de 3 colunas da v1. Entram na coluna direita, acima das notificações:

| Painel | Conteúdo |
|---|---|
| Clima | Temperatura, condição e mínima/máxima (Open-Meteo) |
| Calendário | Próximos compromissos do dia |
| Mapa | Localização atual, em estilo escuro com linhas ciano |

Se a fonte não estiver conectada, o painel mostra "conectar" em vez de dados.

## D2. Seletor de modo
O seletor do cabeçalho passa de `COMANDO · AGENTE` para `COMANDO · AGENTE · AUTO` (RF-14).

<a id="d-voz"></a>
## D3. Interação por voz
- Botão de microfone ativo no cabeçalho; alternância *sempre ouvindo* / *apertar para falar*.
- Novos estados da cabeça:

| Estado | Visual |
|---|---|
| Ouvindo | Ondas ciano pulsando ao redor, brilho mais forte nos olhos |
| Falando | Brilho acompanha a voz (amplitude do áudio); ideia a avaliar: partículas ao redor da cabeça se afastam com o volume (vista no adewaskar/jarvis) |
| Interrompido | Corte rápido da animação e volta para *Ouvindo* |

- Transcrição aparece em tempo real na barra de chat, com opção de corrigir antes de enviar.

<a id="d-gravacao"></a>
## D4. Indicador de gravação
- Selo `● GRAVANDO` com cronômetro no cabeçalho e **contorno vermelho** (`danger`) pulsando na cabeça.
- Ao iniciar, aparece o **lembrete de aviso aos participantes** (LGPD), com botão de confirmação.
- Ao parar, mostra o progresso: *transcrevendo → resumindo → pronto*, e o resumo abre em cartão.

## D5. Desk diário
Cartão central na primeira abertura do dia ou por "bom dia":
- Blocos: **Agenda**, **E-mails importantes**, **Clima**, **Tarefas**, **Lembretes**.
- Cada bloco só aparece se a fonte estiver conectada; botão **Ler em voz alta**; botão **Fechar**.

<a id="d-integracoes"></a>
## D6. Configurações — novas abas
- **Voz:** palavra de ativação, modelo de STT, voz do TTS, som de confirmação, apertar para falar, microfone e saída.
- **Integrações:** servidores MCP (adicionar, aprovar, desativar ferramentas e definir nível de permissão), plugins (ativar e desativar), conexão com o Outlook e o calendário.
- A aba **Segurança** ganha: retenção do áudio de reuniões e uso de modelo local em reuniões confidenciais.

## D7. Painel Cérebro
- Aba ou painel lateral com **busca** (caixa única), filtros (tipo, origem, período) e lista de resultados com **citação da origem**.
- Cartão do item: texto em Markdown, links `[[ ]]`, backlinks, marcar como **privado** (ícone de cadeado), editar e apagar.
- **Importar vault** (assistente de 3 passos: escolher pasta, pré-visualizar, indexar) e arrastar arquivos para adicionar.
- Itens privados com cadeado e fora de qualquer envio ao LLM.

## D8. Checklist visual da v2

- [x] Painéis de clima, calendário e mapa, com estado "conectar" (o mapa é desenhado por código: grade ciano e marca da cidade, sem ruas)
- [x] Seletor com modo AUTO
- [x] Botão de microfone e estados Ouvindo, Falando, Interrompido
- [x] Selo de gravação, contorno vermelho e lembrete aos participantes
- [x] Cartão do Desk diário (blocos Clima, Agenda e E-mails; Tarefas e Lembretes quando houver fonte)
- [ ] Abas Voz e Integrações nas configurações (Integrações feita, com servidores MCP e plugins; faltam a aba Voz e a conexão com Outlook e calendário)
- [x] Painel Cérebro com busca, citação, privado e importar vault

---

**Anterior:** [‹ v1 — MVP](01-ORION-v1.md) · **Próxima:** [v3 — acesso remoto, mapa de projetos e `.exe` ›](03-ORION-v3.md)
