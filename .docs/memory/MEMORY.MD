# Orion — memória do projeto

Estado em 2026-12-12: v1 em desenvolvimento; fases 1 a 5 do roadmap concluídas. Detalhes nos documentos; aqui só o resumo.

## Decisões (2026-12-12)

- Nome: Orion (antes "Jarvis").
- Interface em Python + PySide6, com cabeça animada desenhada por código.
- LLM inicial: NVIDIA (API compatível com OpenAI). Rápido = Nemotron 3.5 Lightning; Pesado = `nvidia/nemotron-3-ultra-550b-a55b` (o Nemotron 3 Super foi descontinuado). Copiar o nome exato de build.nvidia.com e testar o tool calling.
- Só modelos gratuitos por ora; o painel de custos (RF-12) fica desligado até haver modelo pago.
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

Conferir os critérios ainda não medidos da v1: CPU da interface abaixo de 10% em ociosidade, exportar e importar em outro computador e o aviso de offline em até 5 s com a rede desligada ([v1](../01-ORION-v1.md#3-critérios-de-aceitação-v1)). RF-12 (custos e uso) espera um modelo pago.

## Pendências

- v2: Outlook clássico ou novo, voz em português, vault a importar, pasta do Cérebro, disco dos modelos ([questões v2](../02-ORION-v2.md#questoes-v2)).
- v3: site de suporte, máquinas remotas, pastas e contas do mapa, fase do mapa, `gh` CLI ([questões v3](../03-ORION-v3.md#questoes-v3)).
