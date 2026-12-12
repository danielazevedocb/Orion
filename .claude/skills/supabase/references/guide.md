# Supabase — Auth, dados, Storage e Realtime

Confira SDK, framework, ambiente e chaves usados pelo projeto via Context7. Leia apenas a seção necessária. Os exemplos não definem uma arquitetura obrigatória.

## Clientes e chaves

- Para integrações novas, prefira `sb_publishable_...` no browser/mobile e `sb_secret_...` somente em operações administrativas no servidor. `anon` e `service_role` são formatos legados; migre conforme suporte do projeto, sem substituição automática.
- Chaves públicas identificam o projeto, não autorizam acesso a qualquer dado. Configure grants e RLS nas tabelas expostas.
- Chaves secretas e `service_role` permitem acesso privilegiado que pode contornar RLS. Não use cliente administrativo como cliente padrão de requisições de usuários.
- Valide configuração no startup. `DATABASE_URL` só é necessária se houver conexão SQL direta.
- Não compartilhe sessão mutável entre requisições. Separe cliente administrativo de clientes associados ao JWT/cookies de um usuário.

Cliente administrativo, quando necessário:

```typescript
import { createClient } from '@supabase/supabase-js';

const url = process.env.SUPABASE_URL;
const secret = process.env.SUPABASE_SECRET_KEY;
if (!url || !secret) throw new Error('Configuração Supabase ausente');

const admin = createClient(url, secret, {
  auth: { persistSession: false, autoRefreshToken: false },
});
```

Esse cliente exige autorização explícita na aplicação antes de cada operação privilegiada. Não execute login de usuários nele.

## Auth por ambiente

- **SSR/Next.js:** siga a integração atual de `@supabase/ssr` com `createBrowserClient`/`createServerClient` e leitura/escrita de cookies. Preserve cookies renovados na resposta; adapte Proxy/Middleware à versão instalada do Next.
- **Servidor:** `getSession()` recupera estado de sessão e não valida, por si só, autenticidade de dados vindos de cookies. Use `getClaims()` para verificar assinatura/expiração do JWT conforme SDK e signing keys. Use `getUser()` quando precisar consultar estado atual no Auth server, inclusive onde revogação de sessão importe.
- Validação do JWT não substitui autorização do recurso ou membership atual do tenant. Não use `user_metadata` editável pelo usuário para conceder roles/permissões.
- **Registro público:** preserve fluxo de signup e confirmação. `auth.admin.createUser` e `email_confirm: true` são operações administrativas; não confirme automaticamente email sem prova apropriada.
- **Browser:** estado de sessão orienta UX; proteja os dados no servidor/RLS. Faça cleanup de subscriptions de auth.
- **Expo:** AsyncStorage não é armazenamento criptografado. Preserve o adapter existente e, conforme modelo de segurança, use adapter seguro compatível com SDK, tamanho da sessão e plataforma. Trate refresh conforme lifecycle e limpe credenciais no logout.

## Banco e RLS

- Habilite RLS nas tabelas expostas pela Data API e crie policies mínimas por operação. `USING` controla linhas acessíveis; `WITH CHECK` controla linhas inseridas/alteradas.
- Para dados privados por tenant, cheque membership de `auth.uid()` no tenant da linha. Nome/path/filtro do cliente não é controle de acesso.
- Teste policies como usuário A, usuário B e visitante. SQL Editor e clientes administrativos podem contornar RLS e não comprovam isolamento.
- Conexões diretas SQL/ORM usam a role e o contexto da conexão; não presuma que recebam `auth.uid()` ou as policies do SDK. Confira privilégios e comportamento real.
- Restrinja schemas expostos e grants. Revise views, funções e `SECURITY DEFINER` antes de expô-las; configure contexto de execução e `search_path` intencionalmente.

## Storage

- Escolha visibilidade pelo conteúdo. Buckets privados usam download autenticado ou URL assinada com expiração; público somente para conteúdo realmente público.
- `getPublicUrl()` monta uma URL, não torna um bucket privado público nem autoriza acesso.
- Policies em `storage.objects` restringem bucket, proprietário/tenant e operações. Prefixar path com `tenantId` evita colisões, mas não impede acesso indevido.
- Valide tamanho, conteúdo/tipo permitido e nome/path. Não confie apenas no MIME enviado pelo cliente.
- Use `upsert` somente quando sobrescrever for permitido e autorizado. Não exponha mensagens internas do SDK diretamente ao cliente.
- Upload e escrita no banco não formam transação única: trate falhas parciais, objetos órfãos e retries idempotentes.

## Realtime

- Publique somente tabelas necessárias. Para Postgres Changes, RLS/SELECT controla INSERT/UPDATE; filtros reduzem tráfego e não substituem policies.
- DELETE tem restrições próprias: não conte com filtros de colunas nem com a mesma proteção RLS de INSERT/UPDATE sobre a linha removida. Para exclusões sensíveis por tenant, avalie Broadcast em canais privados com autorização ou outro fluxo compatível.
- Para Broadcast/Presence, configure autorização de canais privados; policies das tabelas de domínio não protegem automaticamente o canal.
- Faça cleanup de canais, trate reconexão/falhas e reconcilie eventos com o estado consultado. Evite linhas duplicadas e dados do tenant anterior ao trocar contexto.
- Não registre payloads completos com dados pessoais/tokens.

## Validação

- [ ] Clientes público, por usuário e administrativo têm escopos claros.
- [ ] Sessão verificada no servidor; autorização do recurso e tenant também.
- [ ] RLS e Storage testados com usuários de tenants diferentes.
- [ ] Visibilidade/expiração de URLs correspondem ao conteúdo.
- [ ] Realtime não usa filtros como única barreira de isolamento.
- [ ] Refresh, logout, cleanup e falhas parciais considerados.

## Fontes oficiais

- [API keys](https://supabase.com/docs/guides/api/api-keys)
- [SSR e Auth](https://supabase.com/docs/guides/auth/server-side/advanced-guide)
- [Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security)
- [Storage access control](https://supabase.com/docs/guides/storage/security/access-control)
- [Postgres Changes](https://supabase.com/docs/guides/realtime/postgres-changes)