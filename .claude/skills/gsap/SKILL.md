---
name: gsap
description: >-
  Orienta animação com GSAP: tweens, timelines, ScrollTrigger, plugins, gsap.utils, integração com React, Vue e Svelte, limpeza e desempenho. Use quando o projeto já usar gsap ou o usuário pedir GSAP. Não adote GSAP só porque há animação; para decidir se e como animar a interface, use impeccable-ui-ux.
---

# GSAP

## Antes de usar

- Confirme no package.json se o projeto já usa `gsap` ou outra biblioteca de animação. Não troque nem adicione biblioteca sem pedido; fade e transição simples ficam em CSS.
- Confira a versão instalada e consulte Context7 antes de depender de API, plugin ou licença descritos nas referências.
- Respeite movimento reduzido (`gsap.matchMedia()`) e reverta animações e ScrollTriggers ao desmontar.
- Em shadcn/ui e Magic UI, preserve a animação padrão salvo pedido ou problema observado.

## Referências

Leia somente as pertinentes à tarefa:

| Tarefa | Referência |
| --- | --- |
| Tweens, easing, stagger, defaults, matchMedia | [core](references/core.md) |
| Sequências e timelines | [timeline](references/timeline.md) |
| Animação ligada à rolagem, pin, scrub | [scrolltrigger](references/scrolltrigger.md) |
| Flip, Draggable, SplitText, SVG, easings extras | [plugins](references/plugins.md) |
| `gsap.utils` | [utils](references/utils.md) |
| React e Next.js, `useGSAP`, SSR | [react](references/react.md) |
| Vue, Nuxt, Svelte | [frameworks](references/frameworks.md) |
| Queda de frames | [performance](references/performance.md) |

## Verificação

Teste no navegador: interrupção, desmontagem e remontagem, redimensionamento e movimento reduzido. Remova `markers` do ScrollTrigger antes de entregar. Declare o que não foi observado.

Origem: greensock/gsap-skills (MIT); ver [aviso de terceiros](NOTICE.md).
