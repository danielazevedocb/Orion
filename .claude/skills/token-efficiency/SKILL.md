---
name: token-efficiency
description: >-
  Aplica estratégias de uso econômico de contexto: respostas enxutas, sem dumps
  grandes, detalhes sob demanda e referência a skills em vez de repetir
  playbooks. Use quando o usuário pedir modo compacto, sessões longas ou redução
  de ruído no chat.
---

# Token efficiency

## Para o agente

1. **Contexto antes de saída**: foque em reduzir o que entra no contexto. O estilo de redação da resposta fica a cargo do modo de saída do agente, se houver.
2. **Sem repetir**: não recitar rules/skills já carregadas; não colar o mesmo bloco em todo turno.
3. **Busca**: preferir `rg`/leitura parcial a ler projetos inteiros; estreitar caminho antes.
4. **Múltiplas skills**: carregar só as pertinentes ao pedido e abrir referências sob demanda; não omitir uma skill necessária para economizar contexto.
5. **Saída bruta**: código com elisão (`...`), arquivo inteiro só se necessário; listas e logs como contagens e amostras, não mil linhas.
6. **Confirmação**: uma pergunta objetiva em vez de questionário longo quando faltar um dado.

## Para o usuário (sugestão de uso)

- Pedir "modo compacto" ou "bullet points apenas".
- Anexar arquivo em vez de colar conteúdo gigante.
- Quebrar tarefas grandes em threads ou mensagens com um objetivo por vez.

## Quando não economizar

- Segurança, contratos de API, ou debug onde o erro completo importa.
- Acessibilidade e requisitos legais — não omitir por brevidade.

