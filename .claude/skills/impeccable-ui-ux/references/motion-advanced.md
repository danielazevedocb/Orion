# Movimento avançado

Adaptado de emilkowalski/skills (MIT); ver [aviso de terceiros](../NOTICE.md). Complementa [movimento e animação](motion.md), que define se algo anima, curva e duração. Tokens e bibliotecas do projeto têm prioridade. Leia somente a seção pertinente.

## Sumário

- Desempenho: queda de frames
- Gestos: arraste e soltura
- Coreografia: vários elementos
- Verificação

## Desempenho: queda de frames

Use quando a animação engasga. O orçamento é cerca de 16,7 ms por frame a 60 Hz e 8 ms a 120 Hz. Máquina rápida esconde o problema; nomeie a causa antes de mudar código.

| Sintoma | Causa provável e correção |
| --- | --- |
| Engasga sempre | Anima layout (`width`, `height`, `top`, `margin`); troque por `transform` ou `opacity` |
| Sombra engasga | `box-shadow` repinta a cada frame; avalie `filter: drop-shadow()` e meça no navegador alvo |
| Só engasga em navegação ou carregamento | Thread principal ocupada; mova para CSS ou WAAPI |
| `x` ou `y` do Motion engasga | Versão anterior à 14.2; atualize ou anime a string `transform` |
| React re-renderiza por frame | `setState` em `requestAnimationFrame`, `pointermove` ou rolagem; use ref, motion value ou shared value |
| Piora quando o conteúdo cresce | Variável CSS herdada alterada no pai; aplique `transform` no elemento |
| Blur lento, sobretudo no Safari | Mantenha o `blur()` animado abaixo de 20px |
| Anima o que não devia | `transition: all`; liste as propriedades |
| Salto de 1px no início ou fim | `will-change: transform` no elemento |

Diagnostique nesta ordem: propriedades animadas, coincidência com página ocupada, re-render por frame, relação com volume de conteúdo, variáveis CSS e versão da biblioteca, blur e só então `will-change`. `will-change` consome memória de GPU: use depois de observar o problema.

CSS, WAAPI e Motion podem ser acelerados, mas o navegador decide; animação por `requestAnimationFrame` e animação de `layout` rodam na thread principal. Animar por JavaScript é válido quando precisa de spring, saída, layout compartilhado ou gesto.

Reporte por achado: `arquivo:linha`, causa, antes, depois e se foi comprovado pelo código ou depende de gravação em aparelho. Em pedido de diagnóstico, corrija só depois de pedido.

## Gestos: arraste e soltura

Antes de construir, verifique se o componente adotado pelo projeto já resolve: um drawer ou sheet precisa também de foco preso, tecla Escape e fechamento por velocidade.

| Fase | Regra |
| --- | --- |
| Arraste, ponteiro pressionado | A posição segue o ponteiro 1:1, sem curva, duração ou spring; sem estado do React por evento |
| Soltura | A física completa o movimento: spring iniciada com a velocidade do gesto, ou transição em componente só CSS; nunca keyframes |

- Dispense por distância (referência: 40 a 50% do percurso) ou por velocidade. Calibre o limiar no aparelho e confira a unidade da biblioteca (px/ms ou px/s).
- Fora do limite, volte rápido. Nas bordas, aplique resistência.
- A pessoa pode agarrar o elemento no meio do movimento e reverter.
- Overlay, escala do fundo e opacidade derivam do progresso do arraste, de uma só fonte, em vez de animações separadas.
- Bounce só quando houve impulso; fechar por botão não tem bounce.
- Dispense na direção em que o elemento entrou.
- Segurar para confirmar usa `linear` enquanto pressionado e retorno rápido ao soltar.
- Defina `touch-action` para o eixo, alvos de pelo menos 44×44px e conteúdo interativo que não inicie arraste.
- Ofereça botão ou teclado como alternativa ao gesto.
- Com movimento reduzido, o arraste direto permanece; reduza inércia, bounce e enfeites.

## Coreografia: vários elementos

Boa coreografia corta partes móveis e roda o restante em paralelo.

1. Liste o que se move no evento, com `arquivo:linha`.
2. Dê um papel a cada um: **principal** (um só; se houver dois, o problema é de hierarquia), **apoio** (movimento menor e mais curto), **decoração** (só opacidade ou nada) e **estático**.
3. Escolha a relação de cada par:

| Relação | Quando |
| --- | --- |
| Juntos (padrão) | Mesmo objeto ou momento, ou ordem sem significado |
| Sobrepostos | Ordem tem significado: o segundo começa com o primeiro em movimento |
| Sequência | Mostrar juntos pareceria quebrado, como dois conteúdos densos trocando de tamanho |
| Carregado pelo pai | O filho não pode ser controlado: anime o contêiner |

- Uma entrada por contêiner: se o painel desliza, o conteúdo já está nele.
- Sem escalonamento em menu, lista muito usada, command palette ou ação por teclado.
- Em produto, 30 a 80 ms entre itens e total perto de 300 ms; em lista longa, escalone só os primeiros. Marketing pode ter passos maiores.
- Prefira intervalos e deslocamentos não uniformes, em ordem de importância.
- Item removido libera o espaço imediatamente para os vizinhos se moverem enquanto ele some; troca de conteúdo no mesmo contêiner é crossfade.
- Saídas são simultâneas, mais curtas e simples, pelo caminho da entrada. Avançar e voltar têm direções opostas.
- Nada visível fica sem resposta ao clique, e a sequência sobrevive a ser disparada de novo no meio.
- Com movimento reduzido, remova atrasos e deslocamentos e mostre o grupo junto.

Ao planejar, apresente tabela `Elemento | Papel | Início | Duração | Movimento | Relação` e diga o que deixou parado e por quê.

## Verificação

Grave a interação e avance frame a frame; use os painéis de desempenho e de animações do navegador e depuração remota em celular intermediário. Throttling no desktop não substitui o aparelho. Declare o que não foi observado.
