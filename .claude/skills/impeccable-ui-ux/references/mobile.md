# Interfaces mobile

Use em app Expo/React Native ou nativo iOS/Android. Combine com `.claude/rules/03-expo.md` quando o projeto for Expo. Confira APIs de acessibilidade e componentes na versão instalada via Context7.

## Plataforma

- Preserve navegação, componentes e tema do app. Sem design system, siga convenções da plataforma: Human Interface Guidelines no iOS e Material 3 no Android. As diretrizes evoluem: o iOS 26 introduziu o visual "Liquid Glass" e o Material 3 ganhou a variante Expressive. Adote essas novidades só quando o app já mirar a versão da plataforma que as suporta e o design system permitir; não redesenhe um app existente por causa delas. Um app multiplataforma pode compartilhar estrutura e ajustar controles nativos por plataforma (voltar, seletores, alertas, abas).
- Respeite safe areas (notch, barra de status, indicador de home) com a solução já adotada, como `react-native-safe-area-context`.
- Planeje teclado virtual: campo focado visível, ação de envio no teclado, formulário rolável e tipo de teclado adequado (`keyboardType`, `autoComplete`, `textContentType`).
- Gestos têm alternativa por toque visível. Não esconda ação essencial apenas em swipe ou long press.

## Toque e legibilidade

- Alvo de toque mínimo: 44×44 pt no iOS e 48×48 dp no Android. Use `hitSlop` quando o visual precisar ser menor.
- Espace alvos adjacentes para evitar toque errado.
- Suporte escala de fonte do sistema (Dynamic Type no iOS, tamanho de fonte no Android). Layout cresce sem cortar texto; limite `maxFontSizeMultiplier` apenas onde o espaço for fixo e justificado.
- Contraste segue os mesmos mínimos da web (4.5:1 texto, 3:1 componentes), também em modo escuro.

## Acessibilidade nativa

- Exponha função, nome e estado: `accessibilityRole`, `accessibilityLabel`, `accessibilityHint` quando necessário e `accessibilityState` (selected, disabled, checked, expanded). Versões recentes do React Native também aceitam `role` e props `aria-*`; siga o padrão já usado no projeto.
- Agrupe elementos que formam uma unidade (`accessible` no contêiner) e esconda decoração do leitor de tela.
- Anuncie mudanças importantes (erro, envio concluído) com o mecanismo da plataforma, como `AccessibilityInfo.announceForAccessibility`, sem anúncios excessivos.
- Ordem de leitura acompanha a ordem visual. Foco retorna ao ponto correto após modal ou navegação.
- Respeite `reduceMotion` do sistema (`AccessibilityInfo.isReduceMotionEnabled` ou API equivalente da biblioteca de animação).

## Estados e rede

- Trate carregamento, vazio, erro, offline e retry. Preserve layout com skeleton ou placeholder.
- Listas grandes usam a lista virtualizada já adotada (`FlatList`, `FlashList`), com `keyExtractor` estável e itens de altura previsível quando possível.
- Pull-to-refresh e paginação infinita mostram estado de carregamento e fim da lista.

## Animação

Para animação, gesto, spring ou haptics, leia [movimento e animação](motion.md). Para site no navegador do celular, use [web em celular](mobile-web.md).

## Verificação

- Teste com VoiceOver (iOS) e TalkBack (Android) no fluxo principal quando a mudança for interativa.
- Teste tela pequena, tela grande, escala de fonte máxima suportada, modo escuro e teclado aberto.
- Expo Go pode não representar módulos nativos; confira em Development Build quando a tela depender deles.
- Sem dispositivo ou emulador disponível, declare a limitação e liste o que ficou para conferência manual.
