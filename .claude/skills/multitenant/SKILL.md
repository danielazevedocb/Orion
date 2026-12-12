---
name: multitenant
description: >-
  Garante isolamento de dados em SaaS multitenant com schema compartilhado:
  contexto de tenant, membership, consultas, cache, jobs e Storage. Use quando
  implementar ou revisar acesso por tenant, tenantId, organizações/workspaces ou
  limites de plano por tenant.
---

# multitenant

Resolva contexto de tenant a partir de identidade autenticada e membership autorizado. Seleção por URL/header/body exige validação. Preserve isolamento no banco, cache, jobs e Storage; adapte ao ORM e arquitetura existentes.

Com Supabase, a mecânica de RLS, Storage e Realtime fica na skill `supabase`; esta skill define o modelo de tenant (membership, escopo em cache, jobs e limites) que essas policies devem refletir. Use as duas quando ambas se aplicarem.

## Seções do guia

Leia em [references/guide.md](references/guide.md) somente a seção pertinente:

- Resolver tenant, membership, claims do JWT ou exceções públicas/administrativas: **Contexto confiável e autorização**.
- Guards, middleware, request scope, WebSockets, filas ou webhooks: **HTTP, NestJS e jobs**.
- Queries, DTOs, writes nested, `findUnique`, unicidade ou RLS: **Consultas e integridade**.
- Cache, Storage, URLs assinadas, Realtime, busca ou logs: **Isolamento além do banco**.
- Limite de plano ou criação concorrente: **Limites de plano e concorrência**.

## Fluxo

1. Identifique onde o tenant é resolvido hoje e quais pontos de entrada a mudança toca (HTTP, jobs, Realtime).
2. Leia as seções pertinentes acima.
3. Aplique escopo de tenant na camada de dados, com garantia no banco quando houver limite estrito.
4. Teste com usuários de tenants diferentes, inclusive com IDs conhecidos de outro tenant.
5. Feche com a seção **Validação** do guia e relate o que não foi verificado.
