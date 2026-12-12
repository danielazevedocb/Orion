# Web em celular

Adaptado de emilkowalski/skills (MIT); ver [aviso de terceiros](../NOTICE.md). Vale para site ou PWA no navegador do celular. App Expo ou nativo usa [interfaces mobile](mobile.md). Aplique cada correção onde o motivo existe, conforme a matriz de navegadores do projeto.

## Sintoma e correção

| Sintoma | Correção |
| --- | --- |
| Hover preso após o toque | `@media (hover: hover) and (pointer: fine)`; Tailwind 4 já restringe `hover:` a `(hover: hover)` |
| Flash no toque | `-webkit-tap-highlight-color: transparent`, com estado `:active` próprio |
| Altura errada com a barra do navegador | `100dvh` na casca do app; `100svh` em hero |
| Página dá zoom no campo | fonte de pelo menos 16px em `input`, `textarea` e `select` |
| Toque parece lento | feedback em `:active` ou `pointerdown`; `touch-action: manipulation` |
| Rolagem aciona recarregar ou arrasta a página | `overscroll-behavior: contain` no contêiner interno; `none` na raiz só em tela tipo app |
| Conteúdo sob o notch ou barra inferior | `viewport-fit=cover` e `env(safe-area-inset-*, 0px)` |
| Toque longo seleciona rótulo de botão | `user-select: none` somente em controles |
| Carrossel disputa rolagem | `scroll-snap`; gesto próprio horizontal usa `touch-action: pan-y` |
| Cor da barra de status não combina | `theme-color` por `prefers-color-scheme` (no Next.js, export `viewport`) |
| Teclado cobre campo fixo no Android | `interactive-widget=resizes-content` no viewport; confira suporte |

## Limites

- Não desative zoom: `user-scalable=no` e `maximum-scale=1` quebram acessibilidade.
- Não aplique `user-select: none` ao `body`.
- `touch-action: none` somente em superfície que trata todos os eixos.
- Não bloqueie rolagem com `touchmove` e `preventDefault` quando CSS resolve.
- Detecte capacidade por media query, não por user agent. Toque e mouse podem coexistir.
- Defina `inputmode`, `type`, `autocomplete` e `enterkeyhint` conforme o campo.

## Verificação

Emulação no desktop não reproduz hover preso, teclado, áreas seguras nem rolagem elástica. Teste em aparelho real, com teclado aberto e em paisagem. Sem aparelho, diga quais itens foram conferidos só no código.
