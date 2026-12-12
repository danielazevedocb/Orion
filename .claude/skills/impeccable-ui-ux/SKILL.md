---
name: impeccable-ui-ux
description: >-
  Projeta, implementa, revisa e refina interfaces web e mobile: direção visual,
  componentes, fluxos, animação, responsividade, acessibilidade e
  consistência. Use quando
  o pedido envolver tela, componente, layout ou UX. Não use em tarefa
  exclusivamente backend sem interface.
---

# UI/UX

Escolha somente os caminhos necessários:

- Conceito visual, identidade, tipografia, movimento, hierarquia, tema ou redesign, inclusive interface nova sem design system: leia [direção visual](references/visual-direction.md).
- Criação ou mudança de tela, fluxo, componente ou microcopy: leia [implementação de tela](references/screen-implementation.md).
- Criação ou mudança de frontend, em projeto novo ou existente: leia [documento do design system](references/design-system-doc.md) e crie ou atualize o `DESIGN.md`.
- Criar, ajustar, remover ou revisar animação, transição ou gesto: leia [movimento e animação](references/motion.md).
- Movimento de marca, onboarding, sucesso, ilustração, loop de ambiente ou Lottie: leia também [movimento de marca](references/motion-brand.md).
- Animação que engasga ou perde frames, arraste, swipe ou sheet, ou vários elementos animando juntos: leia também [movimento avançado](references/motion-advanced.md).
- Site ou PWA com problema ou ajuste no navegador do celular (hover preso, zoom em campo, altura de viewport, safe area, rolagem): leia [web em celular](references/mobile-web.md).
- Tabelas, listas grandes, filtros, busca, paginação ou ações em lote: leia [interfaces com muitos dados](references/data-dense.md).
- App Expo/React Native, iOS ou Android: leia [interfaces mobile](references/mobile.md).
- Auditoria de usabilidade, interação, teclado, foco, semântica, contraste ou responsividade: leia [revisão de acessibilidade e interação](references/accessibility-review.md).
- Material Design solicitado, já usado no projeto ou app mobile/Android novo sem design system: leia [uso de Material Design 3](references/material-design-3.md). Em projeto web novo sem design system, siga `.claude/rules/02-shadcn.md`.

Em implementação interativa, leia implementação de tela e revisão de acessibilidade. Em mobile, leia também a referência mobile. Em tarefa mista, carregue apenas referências aplicáveis.

## Princípios compartilhados

- Inspecione produto, público, tarefa principal, telas vizinhas, componentes, tokens e convenções antes de decidir.
- Preserve identidade, arquitetura, densidade, tema e preferências do usuário. Sistema existente tem prioridade sobre referência externa.
- Baseie cada escolha em conteúdo, domínio ou fluxo. Não aplique estética genérica de interfaces geradas; a lista do que evitar está em [direção visual](references/visual-direction.md).
- Use componentes conhecidos por seu comportamento e acessibilidade; adapte aparência ao produto. Não transforme Material Design ou outra referência em skin obrigatória.
- Reuse antes de criar. Adicione token, variante, dependência ou abstração somente quando resolver necessidade real e recorrente.
- Escreva textos de interface no idioma do produto. Em português, considere textos de 20% a 30% mais longos que o equivalente em inglês.

## Fonte da verdade visual

Antes de decidir aparência, procure o design system do projeto:

- Web: `tailwind.config.*` ou `@theme` (Tailwind 4), variáveis CSS em `globals.css`/`app.css`, `components.json` (shadcn/ui), theme provider (MUI, Chakra, Mantine) e pasta de componentes compartilhados.
- Mobile: arquivo de tema/tokens, provider de UI (React Native Paper, Tamagui, NativeWind) e componentes base do app.

Se houver design system, reuse tokens e componentes. Se não houver: web segue `.claude/rules/02-shadcn.md`; mobile segue convenções da plataforma (HIG no iOS, Material 3 no Android) conforme [interfaces mobile](references/mobile.md). Registre a decisão no `DESIGN.md` quando criar a base.

## Fluxo comum

1. Identifique escopo, restrições, plataforma e fonte da verdade visual.
2. Defina hierarquia, estados e comportamento responsivo antes do acabamento.
3. Implemente menor mudança coerente com projeto. Em frontend, crie ou atualize o `DESIGN.md` conforme [documento do design system](references/design-system-doc.md).
4. Verifique conforme a seção abaixo.
5. Execute compilação, lint e testes disponíveis proporcionais ao risco; relate o que foi verificado e qualquer limitação.

Se pedido incluir implementação, altere código e valide. Se pedir apenas conceito ou auditoria, entregue decisões ou achados sem modificar código. Para APIs, componentes ou bibliotecas externas, consulte Context7 e documentação oficial atual, específica da plataforma e versão.

## Verificação

Quando houver ferramenta de navegador, preview ou emulador, renderize e confira:

- Web: larguras 360, 768 e 1280 px; zoom de 200%; reflow sem scroll horizontal em 320 px.
- Mobile: tela pequena e grande, orientação suportada, teclado aberto, escala de fonte aumentada.
- Tema claro e escuro, se o projeto tiver ambos; `prefers-reduced-motion` ativo.
- Estados de carregamento, vazio, erro, sucesso e sem permissão; texto longo e dados reais ou plausíveis.
- Fluxo principal por teclado (web) ou leitor de tela (mobile) quando a mudança for interativa.

Sem renderização disponível, diga isso no relato e liste o que ficou para conferência manual. Não declare resultado visual que não foi observado.
