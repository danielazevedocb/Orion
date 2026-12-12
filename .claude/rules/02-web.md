---
description: Convenções de UI web para React e Next.js; aplicar apenas em projetos web
alwaysApply: false
---

# Frontend web

- Reuse componentes, tokens, tema e padrões do projeto. Para direção visual, implementação de tela ou auditoria de acessibilidade, use skill impeccable-ui-ux.
- Organize conteúdo com hierarquia clara e ações específicas. Trate estados aplicáveis de carregamento, vazio, erro, envio e desabilitado.
- Preserve foco visível, semântica, teclado, responsividade e preferência por movimento reduzido. Efeitos visuais precisam servir à UX.
- Para detalhes de Next.js App Router (cache, Server Actions, Proxy, metadata), use skill nextjs.
- Em Next.js App Router, prefira Server Components quando úteis para dados/renderização. Use Client Components quando interação ou API de browser exigir.
- Trate Server Actions e Route Handlers sensíveis como pontos de entrada independentes, com validação e autorização junto ao acesso ao dado.
- Cache e dados serializados para o cliente devem respeitar usuário/tenant e expor só campos necessários. Confira política de cache na versão instalada do Next; não presuma defaults de outra major.
- Antes de otimizar renders, identifique o custo real e se React Compiler já está ativo. Preserve dependências corretas de hooks e não adote memoização manual como regra universal.
- Preserve organização de rotas. Se projeto usa _components, _actions e _data-access, mantenha convenção; não a introduza automaticamente em outro projeto.
- Use biblioteca de formulário, validação, autenticação e runner de testes existentes.
- Se projeto usa shadcn/ui + Magic UI, aplique 02-shadcn.mdc. Em projeto web novo sem design system, essa combinação é preferência quando usuário permite escolher stack.
