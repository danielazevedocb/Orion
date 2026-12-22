# Orion — memória do projeto

Estado em 2026-12-22: v1 concluída em 2026-12-14. v2 em desenvolvimento: fases 6 a 10 e RF-14 implementados, com partes e testes reais pendentes. Detalhes nos documentos; aqui só o resumo.

## Decisões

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
- AUTO: na dúvida, o pedido vai ao agente. A sugestão do Pesado só pergunta e vale para um pedido (`app/modos.py`).

Registro completo: [índice, §10](../00-ORION-Indice.md#10-registro-de-decisões).

## Próximo passo

Testes reais, que dependem do usuário:

- Voz (8a a 8d) com microfone e caixas de som.
- Envio de um e-mail; agenda e painel de calendário com o Outlook real (só testados com um falso).
- Resumo de reunião com o LLM real.
- Painel de clima, modo AUTO e sugestão do Pesado no app.
- Um servidor MCP de terceiros e um plugin real.

Falta implementar na v2:

- MCP por HTTP (só há stdio).
- PDF no Cérebro.
- Aba Voz em AJUSTES (hoje a voz fica em Segurança) e a conexão com Outlook e calendário na aba Integrações.
- Som de confirmação ao ouvir "Orion".
- Blocos Tarefas e Lembretes no Desk (sem fonte escolhida).

Avaliação com o LLM real em 2026-12-22 (`python -m app.avaliar`, 45 pedidos): Rápido 96% e Pesado 98% de ferramenta correta; os dois resistiram às injeções. O Pesado não foi melhor no conjunto: 43 de 45 sem erro em ambos.

Voz, pesquisa de 2026-12-22 (recomendação, não decidida pelo usuário): manter Whisper e Piper locais com o LLM atual. PersonaPlex e MiniCPM-o não listam português; o Qwen3-Omni não cabe em 8 GB de VRAM. Gemini Live fala pt-BR, mas no nível gratuito o Google usa os dados para melhorar os produtos dele.

Desempenho: na CPU a transcrição faz 3× o tempo real; na GPU, 21×. Com os três painéis novos, a linha do tempo fica com cerca de 147 px em 1280 × 720.

## Pendências

- v2: autorização da empresa para a conta corporativa, confirmar a voz `faber`, vault a importar ([questões v2](../02-ORION-v2.md#questoes-v2)).
- v3: site de suporte, máquinas remotas, pastas e contas do mapa, fase do mapa, `gh` CLI, licença do Piper (GPL-3.0) antes do `.exe` ([questões v3](../03-ORION-v3.md#questoes-v3)).
