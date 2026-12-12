---
name: nestjs
description: >-
  Orienta arquitetura e padrões NestJS: módulos, controllers, services, DTOs,
  pipes, guards, interceptors, filters e testes. Use quando o projeto usar
  NestJS ou @nestjs/core, incluindo HTTP, WebSockets e microserviços Nest, ou
  quando o usuário pedir backend Node com estrutura Nest.
---

# NestJS

Confira versão instalada, adapter HTTP e APIs via Context7. Não aplique mudanças de uma major ao projeto automaticamente. Em migrações para Nest 11/Express 5, revise Node suportado, wildcards nomeados e query parser; preserve contratos e valide rotas afetadas.

Nest 12: pacotes ESM-only; exige Node 20.19+ (ou 22.12+) para rodar e TypeScript 6 na CLI; a CLI (`nest new`/`generate`/`upgrade`) pede Node 22.22.3+, 24.15+ ou 26+. `nest upgrade` automatiza parte da migração (webpack para rspack, `graphql-ws`, Jest 30, Joi 18) e avisa sobre mudanças de ordem de lifecycle hooks e de logging estruturado. Em projeto Nest 11 CommonJS, não migre para 12 nem para ESM sem pedido; em projeto 12, use imports com extensão `.js` e `"type": "module"` conforme o padrão gerado.

## Arquitetura

- **Módulo por domínio** quando fizer sentido: `*.module.ts`, `*.service.ts`, `*.controller.ts`, pasta `dto/`.
- **Controller fino**: roteamento, status HTTP, delegação ao service; sem regra de negócio pesada.
- **Service coeso**: uma responsabilidade clara; orquestra dependências e persistência (via repositório/ORM injetado).
- **Baixo acoplamento** entre módulos: exportar só o necessário; evitar imports circulares (refatorar ou usar `forwardRef` só quando inevitável).

## Estrutura de projeto

- Projeto existente: preserve a organização e a arquitetura adotadas. Estas diretrizes valem para projeto novo ou quando o usuário pedir.
- Projeto novo: um módulo por feature/domínio (`*.module.ts`, controller, service, `dto/`), importado pelo `AppModule`. Crie `common/` (filtros, guards, pipes, decorators) e `config/` só quando houver código compartilhado real, não de antemão.
- Módulo compartilhado (ex.: acesso a dados) exporta só o provider necessário em `exports`; quem precisa importa o módulo.
- Clean/Hexagonal (entities, use cases, ports/adapters) só quando o usuário pedir ou o projeto já usar, e de preferência no núcleo de um domínio complexo e duradouro, não no projeto inteiro. Em CRUD ou MVP, módulo + service basta; avise do custo (mais arquivos e mapeamentos) em vez de impor.
- Não crie repositório abstrato sobre um ORM só para "desacoplar" se não há motivo concreto de troca ou de teste que o justifique.

## DTOs e validação

- DTOs de entrada com `class-validator` / `class-transformer` quando o projeto já usar esse padrão.
- `ValidationPipe` global: considerar `whitelist` e `forbidNonWhitelisted` em APIs públicas.
- Não confie em coerção implícita para booleans/IDs. Confira transformação e validação real; whitelist não substitui autorização de campos ou do recurso.
- Separar DTOs de **criação**, **atualização** (parcial) e **resposta** se os shapes divergirem.

## HTTP e contrato

- Status e corpo consistentes com o restante da API; mensagens claras para o cliente.
- Nomes de rotas, métodos e serviços alinhados ao domínio (recursos, verbos, pluralização do projeto).

## Cross-cutting

- **Pipes**: transformação/validação reutilizável.
- **Guards**: autenticação e autorização; manter regras legíveis e testáveis.
- Middleware executa antes de guards; não dependa nele de usuário/tenant que será preenchido por AuthGuard. Adapte contexto e guards ao transporte real (HTTP, WebSocket, RPC) e preserve exceções públicas declaradas.
- **Interceptors**: logging, métricas, mapeamento de resposta, timeout quando aplicável.
- **Exception filters**: tratamento padronizado; mapear exceções de domínio/ORM para HTTP de forma centralizada quando possível.

## Serialização de resposta

- Para ocultar campos (`password`, tokens, flags internas), prefira DTO/classe de resposta com `@Exclude()`/`@Expose()` e `ClassSerializerInterceptor`, ou mapeie explicitamente no service.
- Prefira allowlist a denylist: `@Expose()` nos campos permitidos com `plainToInstance(Dto, obj, { excludeExtraneousValues: true })` e `select` explícito no ORM, para que um campo novo no model não vaze por padrão.
- O interceptor só serializa **instâncias de classe**. Objeto literal ou retorno cru do ORM passa sem transformação; retorne a classe ou use `@SerializeOptions`/mapeamento manual.
- Com `@Res()` o Nest deixa de serializar e de aplicar interceptors de resposta; evite sem necessidade.

## Escopos de injeção

- Use o escopo padrão (singleton). `REQUEST` e `TRANSIENT` criam instâncias por request/consumidor e **contaminam** quem depende deles, com custo de performance.
- Para contexto por request (usuário, tenant), prefira dados vindos do guard/`ExecutionContext` ou `AsyncLocalStorage` (ex.: `nestjs-cls`) a tornar a cadeia de providers request-scoped.
- Provider request-scoped não funciona em contexto sem request (cron, fila, bootstrap).

## OpenAPI (Swagger)

- Só quando o projeto expõe ou já usa `@nestjs/swagger`. Habilite o plugin da CLI em `nest-cli.json` para derivar `@ApiProperty()` dos DTOs (sufixos `.dto.ts`/`.entity.ts`); a validação em runtime continua via `class-validator`.
- Em DTOs derivados (`PartialType`, `PickType`, `OmitType`), importe de `@nestjs/swagger`, não de `@nestjs/mapped-types`, para o schema sair certo.
- Não exponha a UI do Swagger em produção sem decisão explícita.

## Resiliência e operação

- Chame `app.enableShutdownHooks()` no bootstrap para que `onModuleDestroy`/`onApplicationShutdown` fechem conexões (banco, filas) em `SIGTERM`.
- Health checks com `@nestjs/terminus` (liveness e readiness separados quando houver orquestrador). Não inclua checagens caras ou dependências opcionais que derrubem o readiness sem necessidade.
- Rate limit com `@nestjs/throttler` (`ThrottlerGuard`, global ou por rota) em endpoints públicos e de autenticação. Atrás de proxy, configure `trust proxy` para o IP correto.
- CORS, `helmet` e limite de body conforme a exposição da API.

## Jobs, filas e eventos

- Trabalho demorado ou repetível sai do request: fila (ex.: `@nestjs/bullmq` com `@Processor`/`WorkerHost`), com jobs idempotentes, retry/backoff e tratamento de falha definitivo.
- Em processor, despache por `job.name`. Processor "sandboxed" roda em processo separado, sem DI.
- Eventos internos (`@nestjs/event-emitter`) servem a desacoplar módulos no mesmo processo; não garantem entrega durável.
- Cron (`@nestjs/schedule`) roda em **cada** instância: proteja com lock ou fila quando houver mais de uma réplica.

## Versionamento de API

- Se a API é consumida por terceiros, use o versionamento nativo (`app.enableVersioning`, tipo URI/header/media type) em vez de copiar controllers. Preserve o esquema já adotado.

## Configuração

- `ConfigModule` / variáveis de ambiente validadas (ex.: Joi ou schema próprio) em projetos que já adotem isso.
- Não commitar segredos; documentar variáveis necessárias.

## Testes

- **Unit**: mockar dependências do service (persistência, clients HTTP, filas).
- **E2E**: `TestingModule` com app completo ou módulos parciais conforme o caso; banco/Redis reais ou testcontainers se o projeto usar.

## Persistência (ORM)

- Não acoplar controller ao client de banco; injetar service/repositório.
- Com **Prisma**, schema, índices, migrations e consultas ficam com a skill `prisma`; esta skill cobre só a integração no módulo Nest, via serviço dedicado no módulo de infraestrutura.

## Anti-padrões

- Lógica de negócio extensa no controller.
- Módulos "Deus" com dezenas de providers sem fronteira clara.
- Expor entidades internas/DB cruas em respostas públicas sem contrato explícito.

