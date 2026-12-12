---
description: Convenções para apps Expo e React Native, incluindo navegação, dados e qualidade
alwaysApply: false
---

# Expo / React Native

- Preserve SDK, navegação, componentes, estado e bibliotecas já adotadas. Verifique compatibilidade com Expo Go, Development Build e EAS antes de adicionar dependência nativa.
- Use `npx expo install` para dependências com versão vinculada ao SDK; não escolha arbitrariamente a versão mais nova de módulos nativos. Valide compatibilidade com as ferramentas já adotadas.
- Se projeto usa Expo Router, siga estrutura de rotas existente; valide parâmetros e trate deep links, cold start e navegação inválida quando relevantes.
- Projeto novo com Expo Router: o template padrão (SDK 55+) traz `src/` com `app/`, `components/`, `constants/` e `hooks/`. `src/app` contém só rotas e layouts; tudo que não é rota (componentes, hooks, utilitários, acesso a dados) fica fora dela, porque qualquer arquivo em `app/` vira rota. Em projeto existente sem `src/`, preserve o layout e ajuste o alias do `tsconfig.json` só se migrar.
- Cresça por funcionalidade: agrupe tela, componentes e hooks de uma feature (por exemplo `src/features/<nome>/`) e deixe em `components/`, `hooks/` e `lib/` só o que é compartilhado. Evite pastas por camada técnica para todo o app e `utils` como depósito. Testes ao lado do código (`__tests__`) ou em pasta própria, conforme o projeto. Não imponha Clean Architecture; só se o usuário pedir ou o projeto já usar.
- Centralize chamadas de API conforme arquitetura do projeto. Trate rede indisponível, timeout, carregamento, vazio, erro e retry quando aplicáveis.
- Use React Query, Zustand, React Hook Form e Zod somente se projeto já os adota ou tarefa justificar escolha. Mantenha cache e persistência intencionais.
- Considere teclado, safe areas, densidades de tela, listas grandes, foco e acessibilidade nativa. Memoize só diante de ganho real. Para tela ou componente, use skill impeccable-ui-ux com a referência mobile.
- Variáveis `EXPO_PUBLIC_*` entram no bundle e não são segredo. AsyncStorage não é criptografado; trate refresh, logout e falhas do armazenamento seguro conforme o SDK de auth.
- Use testes, lint e observabilidade existentes. Não imponha Detox, Jest ou plataforma de analytics.
- Para APIs do Expo e bibliotecas móveis, consulte Context7 conforme regra geral.
