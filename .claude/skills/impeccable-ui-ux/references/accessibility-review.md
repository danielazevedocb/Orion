# Revisão de acessibilidade e interação

Use em auditoria de UI/UX e em implementação de fluxo interativo. Se projeto não definir critério próprio para web, use WCAG 2.2 nível AA como referência mínima, sem substituir teste humano por conformidade numérica. Em mobile, combine com [interfaces mobile](mobile.md).

## Critérios WCAG 2.2 AA mais cobrados

- **1.4.3 Contraste:** 4.5:1 para texto normal; 3:1 para texto grande (24 px, ou 18,66 px em negrito).
- **1.4.11 Contraste não textual:** 3:1 para bordas de campos, ícones informativos, estados e indicador de foco.
- **1.4.10 Reflow:** conteúdo utilizável em 320 px CSS de largura sem rolagem em duas direções, exceto tabelas, mapas e similares.
- **1.4.4 / 1.4.12:** texto redimensionado a 200% e espaçamento de texto aumentado não cortam nem sobrepõem conteúdo.
- **2.4.7 / 2.4.11:** foco visível e não encoberto por cabeçalho fixo, banner ou overlay.
- **2.5.7 Movimentos de arrastar:** toda ação de arrastar tem alternativa com clique ou toque simples.
- **2.5.8 Tamanho do alvo:** alvos de pelo menos 24×24 px CSS, ou espaçamento equivalente, salvo exceções do critério.
- **3.3.1 / 3.3.3:** erro identificado em texto e com sugestão de correção quando conhecida.
- **4.1.2 Nome, função e valor:** controles customizados expõem nome, função e estado à tecnologia assistiva.

Confira o texto oficial do critério quando houver dúvida sobre exceções.

## Verificar

- **Tarefa e feedback:** usuário entende estado atual, ação disponível, resultado, erro e recuperação.
- **Semântica:** landmarks, headings, rótulos e elementos nativos representam estrutura e comportamento. Use ARIA apenas quando semântica nativa não basta.
- **Nome e estado:** controles expõem nome, função, valor e estado acessíveis; ícones sem texto possuem nome quando necessário.
- **Teclado e foco:** ordem de Tab lógica; Enter, Espaço e Escape funcionam conforme padrão; foco permanece visível, não fica preso e retorna ao ponto correto após diálogos.
- **Formulários:** labels, instruções e erros ficam associados aos campos. Erro identifica problema e correção; foco ou resumo ajuda localizar falhas.
- **Percepção:** contraste, zoom, reflow, tamanho de toque e uso sem hover continuam adequados. Informação não depende apenas de cor, posição ou movimento.
- **Conteúdo dinâmico:** carregamento, sucesso e erro são perceptíveis. Mudanças assíncronas importantes usam mecanismo acessível apropriado sem anúncio excessivo.
- **Movimento:** respeite `prefers-reduced-motion`; nenhuma informação ou ação essencial depende de animação.
- **Responsividade:** ordem visual e DOM permanecem coerentes; texto ampliado, conteúdo longo e largura estreita não ocultam controles ou informação.

Automação ajuda a encontrar parte dos problemas; não substitui navegação por teclado, inspeção visual, leitor de tela quando relevante e teste do fluxo completo.

## Relato de auditoria

Para cada achado, informe:

1. Severidade baseada em impacto na conclusão da tarefa.
2. Localização e condição de reprodução.
3. Usuário ou fluxo afetado.
4. Impacto observado.
5. Correção concreta, proporcional ao problema.

Priorize bloqueios de tarefa, perda de informação e ausência de alternativa antes de inconsistências cosméticas. Separe fato observado, inferência e limitação de teste.
