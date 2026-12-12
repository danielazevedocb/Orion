---
name: supabase
description: >-
  Integra Supabase Auth, Postgres com RLS, Storage e Realtime, separando cliente
  de usuário e cliente administrativo. Use quando o projeto já usar Supabase ou
  o usuário pedir integração com Supabase.
---

# supabase

Confira APIs e versão do SDK via Context7. Separe cliente por usuário de cliente administrativo; mantenha secret/service role no servidor. Valide sessão, RLS e autorização; filtro Realtime e path de Storage não são barreiras de isolamento.

Para isolamento por tenant (membership, cache, jobs, limites de plano), use também a skill `multitenant`; esta skill cobre a mecânica do Supabase (RLS, Storage, Realtime, Auth).

## Seções do guia

Leia em [references/guide.md](references/guide.md) somente a seção pertinente:

- Chaves publishable/secret, cliente administrativo ou variáveis de ambiente: **Clientes e chaves**.
- SSR/Next.js, `getSession`/`getClaims`/`getUser`, signup ou Expo: **Auth por ambiente**.
- Policies, grants, views, funções ou conexão SQL direta: **Banco e RLS**.
- Buckets, URLs assinadas, upload ou policies de `storage.objects`: **Storage**.
- Postgres Changes, Broadcast ou Presence: **Realtime**.

## Fluxo

1. Detecte versões de `@supabase/supabase-js`/`@supabase/ssr`, framework e formato de chaves já usados.
2. Leia as seções pertinentes acima.
3. Implemente com o cliente de menor privilégio que atenda à operação.
4. Teste policies como usuário A, usuário B e visitante; SQL Editor e cliente administrativo não comprovam isolamento.
5. Feche com a seção **Validação** do guia e relate o que não foi verificado.
