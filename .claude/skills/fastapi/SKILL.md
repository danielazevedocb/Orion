---
name: fastapi
description: >-
  Orienta FastAPI: rotas, modelos Pydantic de entrada e saída, dependências
  (Depends), async vs def, lifespan, autenticação, acesso a banco, erros,
  tarefas em segundo plano e testes. Use quando o projeto usar fastapi ou o
  usuário pedir endpoint, schema, dependência ou API em FastAPI. Para Python
  geral use python; para Django use django.
---

# FastAPI

Confira as versões instaladas de `fastapi` e `pydantic` (v1 e v2 têm APIs diferentes: `model_dump`/`model_validate` na v2, `dict()`/`parse_obj` na v1) e o ORM em uso. Pydantic v1 é legado: o FastAPI o depreciou na 0.119 e, a partir da 0.128, modelos `pydantic.v1` geram erro; a v1 também não roda no Python 3.14+. Em projeto ainda na v1, não suba o FastAPI além da versão compatível nem migre para v2 sem pedido, mas avise que a migração será necessária. Consulte Context7 pela versão do projeto.

## Estrutura

- Rotas finas em `APIRouter` por domínio, agrupadas com `include_router(prefix=..., tags=[...])`. Regra de negócio em services/funções testáveis; acesso a dados em repositório ou camada própria. Preserve a organização existente.
- Dependências compartilhadas (sessão de banco, usuário atual, paginação) em módulo próprio.

## Modelos Pydantic

- Separe modelos de **entrada**, **saída** e **banco** (`UserCreate`, `UserRead`, `UserInDB`). Nunca devolva o modelo do banco/ORM cru: defina `response_model` (ou o tipo de retorno anotado) para filtrar campos como `password`/`hashed_password`.
- Valide com tipos e `Field(...)` (limites, regex, `EmailStr`), não com `if` na rota. Em atualização parcial, use modelo com campos opcionais e `model_dump(exclude_unset=True)`.
- Não use `dict` ou `Any` como contrato público; um contrato explícito gera OpenAPI correto.
- Retorne status explícito (`status_code=201` em criação, `204` sem corpo) e erros com `HTTPException` (status e `detail` sem dados internos).

## Dependências

- Use `Annotated[T, Depends(fn)]`. Dependência com `yield` abre e fecha recurso (sessão de banco) por request; o código após o `yield` roda no fim.
- Autenticação e autorização como dependência reutilizável (`get_current_user`, `Security` com scopes), aplicada por rota ou por router. Autorize por **objeto** (o recurso pertence ao usuário/tenant), não só "está logado".
- Em teste, substitua com `app.dependency_overrides[dep] = fake`; limpe ao final.

## async vs def

- `async def` só quando todo o I/O dentro é `await`-ável (driver async, `httpx.AsyncClient`). Com biblioteca síncrona (maioria dos drivers de banco, `requests`), declare a rota com `def`: o FastAPI a executa em threadpool.
- Nunca chame código bloqueante dentro de `async def`: trava o event loop para todos os requests. Use `def`, `run_in_threadpool`/`asyncio.to_thread` ou biblioteca async.
- Aumentar o número de workers não corrige bloqueio do event loop: corrija a chamada bloqueante.
- Mantenha uma estratégia só por camada de dados: sessão async com driver async, ou sessão síncrona com rotas `def`.

## Ciclo de vida e configuração

- Recursos globais (pool de conexões, clientes HTTP, modelo carregado) em `lifespan` (`@asynccontextmanager`) passado a `FastAPI(lifespan=...)`; `@app.on_event` é legado.
- Configuração por variáveis de ambiente com `pydantic-settings`, instanciada uma vez (e injetada via `Depends` com cache) em vez de lida em cada módulo. Sem segredo no código.
- `CORSMiddleware` com origens explícitas (não `"*"` junto com credenciais). Desative ou proteja `/docs` e `/openapi.json` em produção quando a API for privada.

## Banco de dados

- SQLAlchemy/SQLModel: sessão por request via dependência com `yield`, commit/rollback explícito e fechamento garantido. Migrações com Alembic; não use `create_all` como migração em produção.
- Consultas parametrizadas (ORM ou `text()` com bind), nunca f-string com entrada do usuário. Evite N+1 com `selectinload`/`joinedload`.
- Operações concorrentes e limites estritos exigem garantia no banco (constraint, lock, update atômico), não só checagem na rota.

## Tarefas em segundo plano

- `BackgroundTasks` serve a trabalho curto pós-resposta no mesmo processo; não sobrevive a restart nem tem retry. Para trabalho demorado ou que não pode se perder, use fila (Celery, ARQ, RQ) com tarefas idempotentes.

## Segurança

- JWT: valide assinatura e algoritmo (`algorithms=[...]` fixo), `exp` e `sub`; senha com hash forte (Argon2/bcrypt via `pwdlib`/`passlib`), comparação resistente a timing. Segredo vindo do ambiente.
- Limite tamanho de body/upload e aplique rate limit em login e endpoints públicos (middleware ou proxy).
- Não vaze stack trace nem detalhe de banco em resposta; registre no log e devolva mensagem genérica.
- Webhooks: autentique a assinatura do provedor e processe com idempotência.

## Execução e deploy

- Servidor ASGI (uvicorn, via `fastapi run` ou gunicorn com workers uvicorn) atrás de proxy; `--reload` só em desenvolvimento. Health check simples para o orquestrador.

## Testes

- `TestClient` (síncrono) ou `httpx.AsyncClient` com `ASGITransport` para rotas e fixtures async. `pytest` com fixtures para app, banco de teste e `dependency_overrides`.
- Cubra status, corpo, validação (422), autenticação/autorização (usuário comum não acessa recurso alheio) e que campos privados não aparecem na resposta.
- Banco de teste isolado (transação revertida por teste ou banco efêmero), nunca o de desenvolvimento.

## Anti-padrões

- `async def` com chamada bloqueante dentro.
- Devolver o modelo do ORM sem `response_model`.
- Uma sessão de banco global compartilhada entre requests.
- `allow_origins=["*"]` com `allow_credentials=True`.
- Lógica de negócio dentro da função de rota e validação manual repetida em vez de Pydantic.
