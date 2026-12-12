# Movimento e animação

Adaptado de emilkowalski/skills (MIT); ver [aviso de terceiros](../NOTICE.md). Os valores abaixo são ponto de partida: tokens, bibliotecas e identidade do projeto têm prioridade. Não crie uma segunda escala de curvas ou durações ao lado da existente.

Para queda de frames, gestos detalhados ou vários elementos coordenados, leia também [movimento avançado](motion-advanced.md). Para marca, emoção, narrativa ou ilustração, leia [movimento de marca](motion-brand.md).

## Sumário

- Decidir se anima
- Ferramenta e propriedades
- Curva, duração e spring
- Interrupção, saída e movimento reduzido
- Gestos
- Expo e React Native
- Revisão de movimento
- Verificação

## Decidir se anima

| Frequência de uso | Padrão |
| --- | --- |
| Centenas por dia, ação por teclado, command palette | Sem animação |
| Dezenas por dia (hover, navegação em lista, press) | Quase imperceptível ou nenhuma |
| Ocasional (modal, drawer, toast) | Animação padrão |
| Rara ou primeira vez (onboarding, sucesso) | Pode haver encantamento |

Nomeie o propósito antes de implementar: feedback, continuidade espacial, indicação de estado, evitar salto brusco, explicação ou encantamento (só no nível raro). Sem propósito, não anime e diga o motivo. Dado que a pessoa está lendo ou usando não se move por estética.

## Ferramenta e propriedades

Use a opção mais barata que resolva, nesta ordem: transição CSS; `@starting-style` para entrada; animação CSS para movimento predeterminado; WAAPI (`element.animate`) para controle por código; biblioteca (como Motion) para spring, saída, layout e gesto. Não instale biblioteca para um fade. Para componente inteiro (toast, drawer, menu), use o que o projeto já adota.

- Componentes shadcn/ui e Magic UI já trazem animação: mantenha o padrão e ajuste só a pedido, com problema observado ou quando a ação for muito frequente ou por teclado. Preserve a API e siga `.claude/rules/02-shadcn.md`.
- Se o projeto já usa GSAP ou o usuário o pedir, siga a skill `gsap` para a API e a limpeza.
- Prefira `transform` e `opacity`. `width`, `height`, `margin`, `padding`, `top` e `left` recalculam layout; exceções medidas: `clip-path` e altura de accordion.
- Nomeie as propriedades; evite `transition: all`.
- Não entre de `scale(0)`: comece em `scale(0.95)` com `opacity: 0`.
- Popover, dropdown e tooltip escalam a partir do gatilho (`transform-origin`; em Base UI, `var(--transform-origin)`). Modal fica centralizado.
- Não mova filhos alterando variável CSS no pai; aplique `transform` no próprio elemento.
- Em Motion, `x`, `y` e `scale` só são acelerados por hardware a partir da 14.2; em versão anterior use a string `transform` completa. Confira a versão instalada. Animações de `layout` continuam na thread principal.

## Curva, duração e spring

| Situação | Curva |
| --- | --- |
| Entrada ou saída | `ease-out` |
| Movimento ou mudança de forma na tela | `ease-in-out` |
| Hover ou cor | `ease` |
| Movimento constante | `linear` |

Evite `ease-in` em interface: atrasa o instante que a pessoa observa. Sem tokens no projeto:

```css
:root {
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  --ease-in-out: cubic-bezier(0.77, 0, 0.175, 1);
  --ease-drawer: cubic-bezier(0.32, 0.72, 0, 1);
}
```

| Elemento | Duração |
| --- | --- |
| Feedback de press (`scale(0.97)`) | 100 a 160 ms |
| Tooltip e popover pequeno | 125 a 200 ms |
| Dropdown e select | 150 a 250 ms |
| Modal e drawer | 200 a 500 ms |
| Marketing ou explicação | pode ser maior |

Interface comum fica abaixo de 300 ms; modal, drawer, sheet e toast são exceções. Grupo que entra junto: intervalo de 30 a 80 ms entre itens, uma entrada orquestrada por contêiner, sem bloquear interação.

Use spring em arraste com inércia e gesto reversível, por exemplo `{ type: "spring", duration: 0.5, bounce: 0.2 }`. Bounce entre 0,1 e 0,3, apenas quando o gesto tem impulso.

## Interrupção, saída e movimento reduzido

- Elemento disparado repetidas vezes (toast, toggle) usa transição, que retoma do valor atual; keyframes reiniciam do zero.
- Saia pelo caminho de entrada.
- Quando a pessoa está decidindo (segurar para confirmar), a fase deliberada é lenta e a resposta do sistema é rápida.
- Movimento reduzido significa menos e mais suave: mantenha opacidade e cor que explicam o estado, remova deslocamento, escala e parallax.
- Hover com movimento só em ponteiro preciso.

```css
@media (prefers-reduced-motion: reduce) {
  .panel { transition: opacity 200ms ease; transform: none; }
}

@media (hover: hover) and (pointer: fine) {
  .card:hover { transform: scale(1.02); }
}
```

## Gestos

- Dispense por velocidade ou distância; um movimento rápido basta (referência: acima de 0,11 px/ms; calibre no aparelho).
- Além do limite, aplique resistência crescente em vez de parada seca.
- Capture o ponteiro ao iniciar o arraste e ignore toques extras.
- Passe a velocidade do gesto para a spring de retorno.
- Ofereça alternativa por botão ou teclado.

## Expo e React Native

Confira versões de Expo, Reanimated e Gesture Handler e consulte Context7. Instale com `npx expo install`.

- Use a navegação e os sheets nativos já adotados; não recrie transição de tela em JavaScript. Troca de aba não desliza.
- Estado simples: transição CSS do Reanimated. Valor contínuo ou interrompível: shared value, `Gesture` e `useAnimatedStyle`.
- Não chame `setState` por frame em gesto ou rolagem.
- No Reanimated 4 (exige New Architecture), `runOnJS` foi substituído por `scheduleOnRN` de `react-native-worklets`; chame no fim do gesto ou ao cruzar um limiar, não a cada frame.
- Com React Compiler, use `.get()` e `.set()` em shared values e não leia nem escreva durante o render.
- Spring por duração: `{ duration: 400, dampingRatio: 1 }`; não combine com `stiffness` ou `damping`. Use `reduceMotion: ReduceMotion.System`.
- Feedback no press-in, ação no press-out. Haptics apenas em evento significativo, no mesmo instante do visual e nunca como único feedback.
- Avalie a sensação em build de release no aparelho mais lento suportado; Expo Go e simulador não bastam.

## Revisão de movimento

Em auditoria, não modifique código. Reporte tabela `Antes | Depois | Motivo` com `arquivo:linha`, do mais grave ao menor, e prefira a correção nesta ordem: remover, reduzir, corrigir curva, corrigir origem, tornar interrompível, mover para `transform`, ajustar assimetria, polir.

Sinais a conferir: animação em ação de teclado ou muito frequente; `transition: all`; `scale(0)`; `ease-in`; duração acima de 300 ms sem motivo; origem central em popover; keyframes em toast ou toggle; propriedade de layout animada; hover sem restrição de ponteiro; falta de movimento reduzido.

Separe defeito observado de preferência. Aprove quando não houver regressão de uso.

## Verificação

Reproduza em 2 a 5 vezes a duração ou no painel de animações do navegador, interrompa no meio, ative movimento reduzido e teste gestos em aparelho real. O que depende de sensação e não foi observado vai como pendência.
