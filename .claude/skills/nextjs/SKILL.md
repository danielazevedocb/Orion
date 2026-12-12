---
name: nextjs
description: >-
  Orienta Next.js App Router: Server/Client Components, rotas, APIs assíncronas
  de request, cache e revalidação, Server Actions, Route Handlers, Proxy,
  metadata e tratamento de erro. Use quando o projeto usar next ou o usuário
  pedir página, rota, layout, action ou cache em Next.js. Para performance de
  React use vercel-react-best-practices; para auditoria de segurança, use
  security-audit-nextjs.
---

# Next.js (App Router)

Confira a versão instalada de `next` e se o projeto usa App Router, Pages Router ou ambos, antes de aplicar qualquer padrão. Consulte Context7 pela versão instalada. Não presuma defaults de outra major e não faça upgrade sem pedido explícito.

## Compatibilidade

| Tema | Next < 15 | Next 15 | Next 16+ |
| --- | --- | --- | --- |
| `params`, `searchParams`, `cookies()`, `headers()`, `draftMode()` | síncronos | async, com aviso em acesso síncrono | somente async (`await`) |
| Interceptação de request | `middleware.ts` | `middleware.ts` | `proxy.ts` |
| `fetch` sem opção de cache | cacheado | não cacheado | não cacheado |
| Cache explícito | `unstable_cache`, opções do `fetch` | idem, mais `'use cache'` experimental | `'use cache'` com `cacheComponents` habilitado |

Em upgrade de major, use o codemod oficial (`npx @next/codemod@latest`) e valide as rotas afetadas. Confirme versões e flags no changelog da versão instalada.

## Server e Client Components

- Padrão: Server Component. Use `'use client'` só onde houver estado, efeito, evento ou API de browser, e o mais baixo possível na árvore.
- Não passe segredos, objetos de banco crus nem campos desnecessários como props para Client Components: tudo é serializado para o browser.
- Componente client não importa módulo apenas de servidor. Marque módulos sensíveis com `server-only`.
- Dados: busque no Server Component mais próximo de quem usa. Busca independente em paralelo; ver `vercel-react-best-practices`.

## Rotas e arquivos especiais

- Preserve a organização de rotas e convenções existentes (`_components`, route groups, colocation).
- Use `layout.tsx` para estrutura compartilhada, `loading.tsx` ou `<Suspense>` para streaming, `error.tsx` (Client Component) para falhas da rota, `not-found.tsx` com `notFound()` para recurso ausente.
- Em rota dinâmica, `params` e `searchParams` são `Promise` nas versões atuais: `const { id } = await params`. Vale também em `generateMetadata`, `layout`, `route.ts` e demais entradas que os recebem.
- `redirect()` e `notFound()` lançam exceção de controle de fluxo; não os envolva em `try/catch` que engula o erro. O mesmo vale para `forbidden()` e `unauthorized()`, que ainda são experimentais e exigem `experimental.authInterrupts` no `next.config`: não os habilite sem pedido.
- Metadata: `metadata` estático ou `generateMetadata` assíncrono por rota; defina `title`, `description` e Open Graph relevantes. Não duplique fetch pesado entre página e metadata sem cache.

## Estrutura de projeto

- Projeto existente: preserve a organização adotada. Estas diretrizes valem para projeto novo ou quando o usuário pedir.
- Arquivos em `app/` só viram rota com `page.tsx` ou `route.ts`, então a colocação ao lado da rota é segura. Pastas privadas (`_components`, `_lib`) e `src/` são opcionais, para separar UI de roteamento e código de configuração; route groups `(grupo)` organizam seções e layouts sem alterar a URL.
- Projeto novo: organize por feature, com componentes e acesso a dados da feature junto da rota ou em uma pasta de feature, e código realmente compartilhado em um lugar comum (ex.: `lib/`, `components/`).
- Acesso a dados e regras de negócio ficam em uma camada fina no servidor (marcada com `server-only`), com validação por schema e autorização junto ao dado. Não use ports/adapters nem um caso de uso por Server Action: brigam com cache, serialização e fronteira client/server. Clean Architecture só se o usuário pedir ou o projeto já usar.

## Cache e revalidação

- Defina o que é estático, dinâmico por request e por usuário. Dado por usuário ou tenant nunca entra em cache compartilhado sem chave que inclua essa identidade.
- Invalide após mutação: `revalidateTag`, `revalidatePath` ou, quando a versão oferecer, `updateTag` para ler o próprio write na mesma resposta.
- Com `'use cache'`, use `cacheTag`/`cacheLife` e não leia `cookies()`/`headers()` dentro do escopo cacheado; passe valores como argumento.
- Não presuma que a rota é estática: uso de API de request a torna dinâmica.

## Server Actions e Route Handlers

- São endpoints públicos independentes. Revalide sessão e autorize por objeto dentro de cada um; checagem em layout, página, Proxy ou botão oculto não vale.
- Valide entrada no servidor (FormData, JSON, params) com o validador do projeto. Retorne só campos necessários e erros sem detalhes internos.
- Variáveis capturadas por closure em action inline são criptografadas, mas não substituem validação nem autorização.
- Depois da mutação, invalide cache e então `redirect()`.
- Route Handler (`route.ts`): defina método, status e corpo explícitos; trate CORS, webhook (assinatura e idempotência) e upload conforme o risco. Para formulário, prefira Server Action; para API consumida por terceiros, Route Handler.

## Proxy / Middleware

- Use para redirecionamento, reescrita, headers e verificação otimista (ex.: cookie de sessão presente). Matcher estreito, sem trabalho pesado nem consulta lenta a banco.
- Não é fronteira de autorização: a decisão final fica no servidor, junto ao acesso ao dado.
- Next 16+: `proxy.ts`, que exporta a função `proxy` (ou default) e usa `config.matcher`. Antes: `middleware.ts` exportando `middleware`. Confirme a assinatura via Context7.

## Assets e entrega

- `next/image` com dimensões ou `fill`, `sizes` correto e `priority` só em imagem acima da dobra. Domínios remotos em `images.remotePatterns`.
- `next/font` em vez de `<link>` externo, para evitar layout shift.
- Variáveis `NEXT_PUBLIC_*` vão para o bundle e não são segredo.

## Verificação

- Rode build e typecheck do projeto; erros de `params` síncrono, de import server/client e de rota dinâmica aparecem no build.
- Teste o fluxo alterado com a ferramenta de teste já presente; relate o que não foi coberto.

## Anti-padrões

- `'use client'` na raiz de uma página só para usar um hook num botão.
- `useEffect` + `fetch` para dado que um Server Component buscaria.
- Cache de resposta personalizada sem usuário/tenant na chave.
- Confiar em Proxy ou layout como única autorização.
- Passar o objeto inteiro do banco para Client Component.
