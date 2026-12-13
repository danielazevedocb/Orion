# Orion — memória do projeto

Estado em 2026-12-12: v1 em desenvolvimento; fases 1 a 5 do roadmap concluídas. Detalhes nos documentos; aqui só o resumo.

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

Falta implementar na v1: partículas no fundo do palco, gradiente nas pontas do halo e janela mínima de 1280 × 720 com a coluna direita em abas abaixo disso ([v1, roadmap](../01-ORION-v1.md#5-roadmap-da-v1)).

Faltam também testes manuais ([v1](../01-ORION-v1.md#3-critérios-de-aceitação-v1)):

- Instalar e configurar a chave em menos de 5 minutos.
- Exportar e importar em outro computador (até aqui só simulado, com dois perfis temporários).
- Aviso de offline em até 5 s com a rede desligada de verdade (com IP inacessível saiu em cerca de 4 s).
- Comparar CPU, RAM e VRAM com o Gerenciador de Tarefas (RAM e VRAM conferidas contra `psutil` e `nvidia-smi`).
- Olhar as transições de 250 ms e 300 ms (D9).
- CPU da interface abaixo de 10% em um PC comum: após a otimização, de 7,7% a 9,0% calculado para 4 núcleos, não medido em um.

## Pendências

- v2: Outlook clássico ou novo, voz em português, vault a importar, pasta do Cérebro, disco dos modelos ([questões v2](../02-ORION-v2.md#questoes-v2)).
- v3: site de suporte, máquinas remotas, pastas e contas do mapa, fase do mapa, `gh` CLI ([questões v3](../03-ORION-v3.md#questoes-v3)).
