# Direção visual

Use quando pedido exigir identidade, conceito, tema, redesign ou revisão de hierarquia visual.

1. Entenda produto, público, tarefa principal, tom, conteúdo real, referências e restrições. Se houver design system, comece por seus tokens e componentes.
2. Resuma direção em frase curta ligada ao objetivo da interface. Escolha densidade e ritmo adequados ao domínio e frequência de uso.
3. Defina hierarquia por importância e sequência da tarefa. Use tamanho, peso, contraste, posição e espaço como conjunto; não dependa apenas de cor.
4. Defina papéis semânticos para cor, tipografia, espaçamento, forma, elevação e movimento. Prefira tokens a valores isolados.
5. Planeje estados de interação, contraste, legibilidade, responsividade, conteúdo longo e movimento reduzido desde o conceito.
6. Destaque uma ação principal quando fluxo tiver decisão dominante. Agrupe ações secundárias sem competir com ela.
7. Proponha novo token ou componente somente quando sistema atual não expressar necessidade recorrente.

## Plano de design, revisão e crítica

Em interface nova ou redesign sem design system que dite a aparência, trabalhe em duas passagens antes de codar:

1. **Plano compacto:** cor (4 a 6 valores nomeados), tipografia (famílias e papéis), layout (conceito em uma frase, com wireframe ASCII quando comparar opções; alinhamento do conteúdo) e princípios que tornam a tela específica deste produto.
2. **Revisão contra o pedido:** pergunte se alguma parte seria a mesma para qualquer produto parecido. Se sim, troque por escolha ligada ao domínio, conteúdo ou tarefa e diga o que mudou e por quê. Só então implemente.

Depois de implementar, critique o resultado (com captura de tela quando houver ambiente) e remova um acessório: corte o que não serve ao objetivo. Gaste a ousadia em um único ponto memorável e mantenha o entorno discreto e disciplinado.

Quando o pedido ou o design system já definirem a direção, siga-os à risca; este plano vale só para o que ficou livre.

## Âncora no assunto

- Se produto, público ou tarefa principal não estiverem claros, proponha uma hipótese concreta e confirme antes de desenhar.
- Busque escolhas distintivas no vocabulário do domínio: materiais, objetos, jargão, referências reais. Uma tela para crianças e um painel para analistas financeiros não compartilham estética.
- Abra páginas de marketing com o elemento mais característico do assunto (título, imagem, demonstração, interação), não com o tratamento padrão de número grande, rótulo pequeno e gradiente de destaque.
- Use conteúdo real ou plausível; texto genérico faz o design parecer genérico.

## Tipografia

- A tipografia carrega a personalidade. Use uma família ou duas; se duas, claramente distintas, cada uma com papel definido.
- Escolha famílias de forma deliberada, não a fonte que usaria em qualquer projeto. Em produto existente, mantenha a fonte adotada.
- Defina escala com pesos, larguras e espaçamento intencionais. Mantenha linhas abaixo de 80 caracteres; serifas aceitam linha um pouco mais longa e pedem entrelinha maior que fontes sem serifa.
- Quando o texto é elemento visual (título de destaque), trate o tratamento tipográfico como parte do design.
- Evite marcas de página gerada: destacar uma única palavra do título (itálico, negrito ou cor), rótulos em caixa-alta, rótulos pequenos acima de todo bloco.

## Estrutura e movimento

- Estrutura visual é informação. Bordas, divisores, numeração, eyebrows e rótulos devem codificar algo do conteúdo. Numere (01 / 02 / 03) somente sequência real, como passos ou linha do tempo.
- Movimento sem ação do usuário: pouco e com propósito, para atrair atenção. Uma sequência orquestrada (carregamento ou revelação) vale mais que efeitos espalhados. Entrada com fade e deslocamento em toda seção e hover animado em todo card são o padrão genérico.
- Movimento em resposta à ação (abrir, expandir, confirmar) é bem-vindo quando mostra o que mudou. Respeite `prefers-reduced-motion`. Para curva, duração e implementação, use [movimento e animação](motion.md).
- Ao escrever CSS, cuide da especificidade: seletores de classe e de elemento (`.section` e `.cta`) podem anular o espaçamento um do outro.

## Tema claro e escuro

- Use tokens semânticos (superfície, texto, borda, destaque, estados) em vez de cores fixas nos componentes. O tema troca valores, não componentes.
- Confira contraste nos dois temas; cor de destaque e estados de erro costumam falhar no escuro.
- Em modo escuro, prefira superfícies em tons de cinza escuros a preto puro em áreas grandes e reduza elevação por sombra, usando diferença de superfície.
- Respeite a preferência do sistema quando o produto não definir outra regra, e preserve a escolha do usuário.
- Em SSR, evite flash do tema errado conforme a solução já adotada; em React/Next.js veja `rendering-hydration-no-flicker` em `vercel-react-best-practices`.

## Evitar aparência genérica

- Não use cards como estrutura padrão de toda página. Use seções, listas, tabelas, painéis ou composições coerentes com conteúdo.
- Não adote automaticamente hero centralizado, gradiente roxo, glow, glassmorphism, pill em todo controle, sombra em toda superfície, tipografia gigante ou raio exagerado.
- Não use espaço vazio, assimetria, animação ou ilustração apenas para parecer sofisticado.
- Não invente métricas, depoimentos, gráficos ou conteúdo visual para preencher layout.
- Evite misturar estilos de ícones, escalas tipográficas, densidades e tratamentos de superfície.
- Desconfie de combinações que aparecem em qualquer produto: fundo creme com serifa de alto contraste e acento terracota; fundo quase preto com um único acento verde-ácido ou vermelhão; layout de jornal com filetes finos, raio zero e colunas densas; conteúdo fatiado em cards idênticos com o mesmo raio, a mesma sombra cinza e gradientes decorativos; rótulo em caixa-alta acima de todo título, metadados separados por ponto médio, travessão espaçado em rótulos, "→" em todo link e botão, e fonte monoespaçada em rótulos pequenos.
- Escolha cor e forma pelo domínio, não por tendência. Cada item acima é legítimo quando o pedido o fixa ou o conteúdo o justifica; o problema é adotá-lo como padrão.

Esses itens não são proibições absolutas. Use quando identidade, conteúdo ou tarefa justificarem e resultado permanecer legível e consistente.

## Formato de entrega

Entregue direção, decisões aplicáveis e trade-offs relevantes:

1. **Direção:** frase curta e o objetivo que ela atende.
2. **Tokens:** tabela com papel, valor (claro/escuro quando houver) e uso. Exemplo de linhas: `surface`, `text-muted`, `accent`, `danger`, `radius-md`, `space-4`.
3. **Hierarquia da tela:** lista ordenada do que o usuário vê e decide primeiro.
4. **Antes/depois:** em redesign, o que muda e por quê, por área da tela.
5. **Riscos:** contraste, densidade, migração de componentes ou impacto em telas vizinhas.

Mostre alternativas somente quando mudarem resultado ou custo de forma significativa.
