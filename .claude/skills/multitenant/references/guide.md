# Multitenancy — isolamento por tenant

Este guia cobre schema compartilhado com identificador de tenant. Preserve a arquitetura existente; schema/banco separado são decisões de operação, risco e requisitos do produto, não consequências automáticas de volume ou legislação.

## Contexto confiável e autorização

1. Autentique o usuário e valide sessão/token conforme biblioteca instalada.
2. Resolva tenant ativo e verifique membership/permissões para a operação. Tenant selecionado por URL, header ou body é entrada não confiável até essa verificação.
3. Passe contexto autorizado à camada de dados. Negue acesso quando faltar; não caia em consulta sem escopo.
4. Aplique escopo em todas as operações sobre dados privados daquele tenant.

Um usuário pode pertencer a vários tenants. Não imponha um único `tenantId`/`role` fixo no JWT. Claims assinadas podem representar contexto autorizado, mas ficar obsoletas; verifique revogação/membership atual onde isso importe.

Tabelas globais, onboarding, tarefas administrativas e rotas públicas podem ter políticas distintas. Modele exceções explicitamente; não imponha tenant em toda tabela nem permita bypass implícito.

## HTTP, NestJS e jobs

- Preserve contexto do projeto: parâmetros explícitos, guard, request scope ou armazenamento assíncrono por requisição. Não use variável global mutável para tenant/usuário.
- Em NestJS, middleware roda antes dos guards. Middleware não pode depender de `request.user` que um AuthGuard ainda vai criar. Resolva tenant após autenticação no estágio apropriado.
- Registre guards na ordem necessária e respeite rotas públicas declaradas. Guard HTTP não protege automaticamente jobs, WebSockets ou consumidores de fila.
- Jobs/webhooks recuperam tenant de relação interna confiável e validam origem da mensagem. Inclua contexto na fila e faça validação adequada no consumidor.
- Consulte Context7 e skills correspondentes para NestJS/ORM. Não introduza ORM, decorators ou middleware apenas por este guia.

## Consultas e integridade

- Leituras, alterações, exclusões, agregações, exports e buscas restringem dados privados ao tenant autorizado, inclusive SQL cru e relações aninhadas.
- Ao criar, selecione campos permitidos do DTO e atribua tenant autorizado. Não aceite `tenantId`, owner, role ou status privilegiado por spread indiscriminado.
- Ao atualizar, impeça trocar tenant/owner ou conectar relação de outro tenant. Checar apenas linha principal não protege operações nested.
- Prefira mutation com predicado de tenant ou garantia equivalente no banco. Não dependa somente de SELECT prévio seguido por UPDATE sem escopo.
- `findUnique` não é inseguro pelo nome: pode usar chave composta, filtros suportados pelo ORM ou RLS. Confira versão/schema; `findFirst` isolado não garante integridade.
- Modele unicidade por tenant quando for regra real. Considere chaves estrangeiras compostas que impeçam referências cruzadas.
- Com RLS, teste roles reais. Conexões administrativas/BYPASSRLS exigem isolamento na aplicação. Com pools, impeça vazamento de contexto entre requisições; contexto transacional exige configuração compatível com banco/pool.

Exemplo conceitual em SQL parametrizado (schema e marcadores variam pelo driver):

```sql
SELECT id, name FROM resources WHERE tenant_id = $1 AND id = $2;
UPDATE resources SET name = $3 WHERE tenant_id = $1 AND id = $2;
DELETE FROM resources WHERE tenant_id = $1 AND id = $2;
```

Ausência/erro segue contrato da API, sem confirmar desnecessariamente a existência de recurso de outro tenant.

## Isolamento além do banco

- Chaves de cache incluem tenant e dimensões relevantes de autorização; invalidação respeita o mesmo contexto.
- Storage, downloads, URLs assinadas, eventos, canais Realtime, filas, índices de busca e logs também precisam de isolamento.
- Troca de tenant/logout invalida cache privado do cliente; esconder UI não é autorização.
- Slug/subdomínio não comprova acesso privado. Rotas públicas resolvem tenant e retornam apenas campos publicados pela regra do produto.

## Limites de plano e concorrência

Roles, planos, status e grace period vêm do produto; não presuma enum ou ciclo de assinatura.

`count < limite` em guard melhora UX, mas duas requisições podem passar simultaneamente. Para limite estrito, cheque e reserve/crie atomicamente com bloqueio, contador condicional ou transação no isolamento adequado. Transação sem proteção contra a corrida não basta. Trate conflito, rollback e retries limitados.

## Validação

- [ ] Usuário A não lê/altera/exclui recurso privado do tenant B, mesmo conhecendo IDs.
- [ ] Tenant sem membership, contexto ausente e sessão revogada rejeitados conforme política.
- [ ] DTOs não permitem alterar tenant/owner nem relações entre tenants.
- [ ] Queries nested, exports, jobs, caches, Storage e Realtime preservam escopo.
- [ ] Criações simultâneas não ultrapassam limites estritos.
- [ ] Exceções públicas/administrativas documentadas e verificadas.

## Fontes

- [OWASP API1 — autorização por objeto](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/)
- [NestJS request lifecycle](https://docs.nestjs.com/faq/request-lifecycle)
- [PostgreSQL Row Security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)