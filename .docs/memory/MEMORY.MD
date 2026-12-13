# Orion — memória do projeto

Estado em 2026-12-12: v1 em desenvolvimento; fases 1 a 4 do roadmap concluídas. Detalhes nos documentos; aqui só o resumo.

## Decisões (2026-12-12)

- Nome: Orion (antes "Jarvis").
- Interface em Python + PySide6, com cabeça animada desenhada por código.
- LLM inicial: NVIDIA (API compatível com OpenAI). Rápido = Nemotron 3.5 Lightning; Pesado = `nvidia/nemotron-3-ultra-550b-a55b` (o Nemotron 3 Super foi descontinuado). Copiar o nome exato de build.nvidia.com e testar o tool calling.
- Só modelos gratuitos por ora; o painel de custos (RF-12) fica desligado até haver modelo pago.
- LLM local é perfil opcional (por exemplo, Ollama).
- Hardware: RTX 3060 com 8 GB de VRAM e 16 GB de RAM; evitar LLM local e Whisper ao mesmo tempo.
- Chaves no `keyring` (por perfil e provedor). O `.env` é só reserva de desenvolvimento.
- Uma ferramenta por vez, com teste isolado.
- Arquivos só em `Documentos\Orion`; busca na web com `ddgs`, sem chave.

Registro completo: [índice, §10](../00-ORION-Indice.md#10-registro-de-decisões).

## Próximo passo

Fase 5: modos de confirmação, filtro de segredos, logs em arquivo e linha do tempo do agente ([v1, Roadmap](../01-ORION-v1.md#5-roadmap-da-v1)).

## Pendências

- v1: confirmações que podem ser lembradas por sessão ([questões v1](../01-ORION-v1.md#questoes-v1)).
- v2: Outlook clássico ou novo, voz em português, vault a importar, pasta do Cérebro, disco dos modelos ([questões v2](../02-ORION-v2.md#questoes-v2)).
- v3: site de suporte, máquinas remotas, pastas e contas do mapa, fase do mapa, `gh` CLI ([questões v3](../03-ORION-v3.md#questoes-v3)).
