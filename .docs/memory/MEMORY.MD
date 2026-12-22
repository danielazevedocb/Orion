# Orion — memória do projeto

Estado em 2026-12-14: v1 concluída; fases 1 a 5 do roadmap, o Design e os testes manuais passaram. v2 em desenvolvimento (fase 6). Detalhes nos documentos; aqui só o resumo.

## Decisões (2026-12-12)

- Nome: Orion (antes "Jarvis").
- Interface em Python + PySide6, com cabeça animada desenhada por código.
- LLM inicial: NVIDIA (API compatível com OpenAI). Rápido = Nemotron 3.5 Lightning (padrão do código; na máquina do usuário está `nvidia/nemotron-3.5-super-vl-120b-a12b`); Pesado = `nvidia/nemotron-3-ultra-550b-a55b` (o Nemotron 3 Super foi descontinuado). Copiar o nome exato de build.nvidia.com e testar o tool calling.
- Só modelos gratuitos por ora. O RF-12 está implementado, com orçamento mensal em tokens desligado por padrão.
- LLM local é perfil opcional (por exemplo, Ollama).
- Hardware: RTX 3060 com 8 GB de VRAM e 16 GB de RAM; evitar LLM local e Whisper ao mesmo tempo.
- Chaves no `keyring` (por perfil e provedor). O `.env` é só reserva de desenvolvimento.
- Uma ferramenta por vez, com teste isolado.
- Arquivos em `Documentos\Orion` (principal) e nas pastas que o usuário liberar; busca na web com `ddgs`, sem chave.
- Pasta não liberada gera cartão; só o usuário escolhe a pasta, nunca o caminho pedido pelo modelo.
- Confirmação em três modos; só *Altera* é lembrada, por ação, até o app fechar.
- Troca automática de perfil (RF-11): opcional, só no pedido em que o provedor falhou, nunca depois de uma ferramenta.
- Programas: cinco padrão fixos mais os `.exe` que o usuário liberar; terminais e interpretadores bloqueados.
- Apagar todos os dados remove também o `config.json` e fecha o app; arquivos do usuário ficam.

Registro completo: [índice, §10](../00-ORION-Indice.md#10-registro-de-decisões).

## Próximo passo

v2, fase 6 (e-mails): leitura, rascunhos e envio implementados em 2026-12-15; falta o teste manual de um envio real. Fase 7 (reuniões): 7a (captura) e 7b (transcrição) implementadas em 2026-12-15; 7c (resumo) implementada em 2026-12-15 (`resumir_reuniao`); falta medir com o LLM real. Fase 8 (voz): 8a (apertar para falar, VAD e STT com o `small`) implementada em 2026-12-15; 8b (TTS Piper, voz `pt_BR-faber-medium`, fala por frase) implementada em 2026-12-15; 8c (palavra de ativação "Orion" por Whisper + VAD, desligada por padrão) implementada em 2026-12-15; 8d (barge-in por voz com filtro de eco, estados da cabeça) implementada em 2026-12-15: a fase 8 está completa, falta o teste manual com microfone e caixas reais. Fase 9: 9a (Cérebro, notas e busca por texto, `Documentos\Orion\Cerebro`, resumos de reunião viram nota) implementada em 2026-12-15; 9b (links e backlinks, busca por significado com e5 local, fusão RRF, filtros) implementada em 2026-12-15; 9c (painel do Cérebro, privada, editar, apagar, importar pasta, arrastar) implementada em 2026-12-15; 9d (Desk, `bom dia` sem LLM, blocos Agenda e E-mails não lidos pelo Outlook, `app/skills/desk.py`) implementada em 2026-12-15, com o cartão na janela (`app/desk.py`: abre sozinho na primeira abertura do dia com conta liberada, `desk_ultimo_dia` no `config.json`, ou por "bom dia"; Ler em voz alta exige a voz ligada): faltam os blocos Tarefas e Lembretes (sem fonte escolhida), o teste da agenda com o Outlook real (só testada com Outlook falso) (o painel de mapa, `app/painel_mapa.py`, foi implementado em 2026-12-15: desenhado por código, sem rede; com os três painéis a Linha do Tempo fica com ~147 px em 1280×720; o painel de clima, `app/painel_clima.py` e `app/tools/clima.py`, foi implementado em 2026-12-15: Open-Meteo, cidade digitada em AJUSTES > Aparência, bloco Clima no Desk; falta ver no app real; o painel de calendário, `app/painel_calendario.py`, foi implementado em 2026-12-15: coluna direita, lê o Outlook a cada 5 min, mostra "conectar" sem conta liberada; falta testar com o Outlook real); PDF no Cérebro ainda não. Fase 10: cliente MCP (RF-16) implementado em 2026-12-15 (`app/mcp/`, stdio, sem o SDK oficial, aba Integrações em AJUSTES, regras por ferramenta presas à definição); faltam o transporte HTTP e o teste com um servidor MCP real de terceiros e com o LLM. Plugins (RF-15) implementados em 2026-12-15 (`app/plugins/`, código dentro do Orion, ativação presa ao hash, ganchos que podem vetar, grupo Plugins na aba Integrações); faltam testar com um plugin real e as ações de bandeja (v3). Modo AUTO e sugestão do Pesado (RF-14) implementados em 2026-12-22 (`app/modos.py`); falta testar com o LLM real. `app.avaliar` rodou com o LLM real em 2026-12-22 e os dois perfis passaram da meta: Rápido 96% e Pesado 98% de ferramenta correta. O Piper é GPL-3.0: decidir antes do `.exe` da v3. Na CPU a transcrição é lenta (3× o tempo real); na GPU, 21×. Confidencial por padrão e modelos em `C:`.

## Pendências

- v2: autorização da empresa para a conta corporativa, voz em português, vault a importar, pasta do Cérebro ([questões v2](../02-ORION-v2.md#questoes-v2)).
- v3: site de suporte, máquinas remotas, pastas e contas do mapa, fase do mapa, `gh` CLI ([questões v3](../03-ORION-v3.md#questoes-v3)).
