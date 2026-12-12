# Segurança JS/TS, React e Next.js

Leia após `project-stack.md`. Confira APIs na versão instalada via Context7; major sozinho não comprova disponibilidade ou estabilidade. Aplique só seções correspondentes à stack real.

## Sinks e fluxo de entrada

Rastreie entrada → validação → autenticação → autorização → acesso/efeito. Ordem de checks pode variar; a proteção deve ocorrer antes do efeito sensível.

- HTML/raw markup: `dangerouslySetInnerHTML`, `innerHTML`, `document.write`; confirme origem, sanitização adequada e contexto.
- Execução: `eval`, `new Function`, `child_process`; diferencie argumentos de processo de interpolação em shell.
- Arquivos: paths em leitura/escrita/upload; verifique normalização e confinamento ao diretório autorizado.
- Rede: `fetch(url)` com entrada não confiável; considere protocolo, redirects, endereços internos, DNS e limites de resposta. `new URL()` sozinho não previne SSRF.
- SQL: identifique concatenação/interpolação insegura. Queries tipadas e parâmetros não são SQLi pelo nome. Métodos raw/Unsafe exigem inspeção de parâmetros; validação de UUID não substitui autorização do objeto.

## React e cliente

- JSX escapa texto por padrão. HTML de CMS/usuário precisa de sanitização apropriada antes do sink, mesmo que já armazenado.
- URL não confiável exige validação de esquema/destino conforme uso. Bibliotecas/frameworks podem bloquear esquemas perigosos; confirme caminho real antes de reportar.
- Variáveis públicas e props RSC ficam acessíveis ao cliente: selecione campos necessários e nunca serialize segredos.
- Cookies HttpOnly podem reduzir exposição a JavaScript, mas storage/sessão depende do SDK e da arquitetura; não exija migração indiscriminada de auth. Confirme autenticação e autorização no servidor.

## Next.js — Actions, handlers e páginas

- Server Actions estáveis desde Next 14 são entradas públicas: valide inputs, sessão e autorização na action/DAL chamada antes da mutação. Layout/Proxy/rota de página não protegem automaticamente a action.
- Route Handlers e Pages API precisam dos mesmos controles nos dados privados. Wrapper de auth é válido quando efetivamente executado; siga imports.
- IDs de recurso podem vir da URL/body se ownership/membership for verificado. Tenant ID não é necessariamente user ID; não troque um pelo outro em patches.
- Regras públicas devem ser avaliadas pelo dado divulgado, não pela ausência de login.
- Next compara origem/host em Server Actions; com proxy/CDN confira `allowedOrigins` na configuração documentada para a versão instalada. Não adicione wildcard nem marque ausência de configuração como falha automática.
- Route Handlers/Pages API com auth por cookies precisam de proteção CSRF adequada ao método/fluxo; não presuma que tenham as mesmas proteções de Server Actions.

### APIs experimentais de autenticação

`unauthorized()`/`forbidden()` de `next/navigation` foram introduzidas experimentalmente no Next 15.1. A documentação consultada ainda exige `experimental.authInterrupts` e não recomenda uso em produção. Não imponha essas APIs por usar Next 16, nem habilite experimental automaticamente.

Preserve resposta de erro, redirect ou status 401/403 compatível com contrato/framework instalado. Ausência de `unauthorized()` não é achado de segurança.

### Proxy, RSC e cache

- Desde Next 16, `proxy.ts` é convenção preferida; confira runtime e legado em `proxy-middleware.md`.
- Proxy serve para checks otimistas/redirect; autorização efetiva ocorre junto ao dado/ação.
- Cache privado deve considerar tenant/usuário e invalidação. Deduplicação por render não equivale a cache entre requisições. Não presuma defaults de fetch de outra major.
- Examine respostas/payloads RSC e Client Components quanto a campos privados. `server-only` é proteção de boundary de build, não substituto de autorização.

## Auth.js, Supabase e ORMs

- Detecte pacote/versão e mecanismo real de sessão. Auth.js v4/v5 têm APIs diferentes; siga wrappers e configuração do projeto.
- Supabase: `getSession()` em servidor não verifica por si só dados de cookies. Verifique JWT com API suportada e aplique RLS/membership. Cliente administrativo pode contornar RLS.
- Raw SQL parametrizado pode ser seguro; falta de escopo por tenant/owner é autorização, não SQLi.
- Código gerado de ORM não é alvo de revisão manual de lógica, mas versão do pacote e cadeia de build continuam no inventário.

## Pagamentos e configuração

- Webhook Stripe precisa de assinatura sobre body cru, idempotência e vínculo validado. Siga helpers importados antes de concluir que falta verificação.
- Outros gateways têm mecanismos próprios; Asaas usa token dedicado de webhook, não assinatura Stripe.
- Não confunda existência de `constructEvent` com fluxo seguro completo, nem ausência da chamada no controller com falha se helper já verifica.
- Segredos/headers/dependências: use `secrets.md`, `security-headers.md` e `false-positives.md`.

## Fontes

- [Next.js data security](https://nextjs.org/docs/app/guides/data-security)
- [unauthorized — status experimental](https://nextjs.org/docs/app/api-reference/functions/unauthorized)
- [React — renderização HTML](https://react.dev/reference/react-dom/components/common#dangerously-setting-the-inner-html)