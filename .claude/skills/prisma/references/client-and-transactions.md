# Client e transações

Use para consultas, writes, paginação, raw SQL, transações e erros do runtime.

## Consultas e writes

- Valide entrada e autorização antes da query. Derive usuário e tenant de sessão confiável; não aceite escopo sensível do cliente sem verificação.
- Monte `data` com campos permitidos. Não espalhe DTO ou body não confiável diretamente em `create` ou `update`.
- Use `select`, `include` ou `omit` conforme contrato. Retorne somente campos necessários e filtre relações aninhadas.
- Toda paginação precisa de ordenação determinística. Use cursor para navegação profunda ou grandes conjuntos; `skip` pode custar caro em offsets altos.
- Evite query por item dentro de loop. `include` não é sinônimo de N+1; confirme queries geradas e estratégia de carregamento suportada pela versão.
- Use operações atômicas, nested writes, `upsert`, updates condicionais ou controle de concorrência quando evitarem read-modify-write inseguro.

## Raw SQL

- Prefira API tipada do ORM. Para SQL complexo suportado, considere TypedSQL da versão instalada.
- Em Prisma Client que exponha essas APIs, use `$queryRaw` e `$executeRaw` como tagged templates ou com objetos SQL parametrizados.
- Nunca concatene entrada não confiável em SQL. Valores podem ser parâmetros; nomes de tabela, coluna e direção de ordenação exigem allowlist.
- Evite `$queryRawUnsafe`, `$executeRawUnsafe` e `Prisma.raw` com entrada dinâmica. Uso inevitável exige query confiável, parâmetros separados, revisão de segurança e teste.
- Tipos de retorno raw não são garantia de validação runtime. Valide shape quando resultado cru atravessar camada de dados.

## Escolha de transação

- Use nested write para alteração relacional simples e atômica quando API suportar.
- Use lote/array transacional para operações independentes compatíveis com API da versão.
- Use transação interativa/callback somente quando houver dependência ou controle de fluxo entre queries. API e semântica variam por major; consulte documentação instalada.
- Mantenha transação curta. Não faça HTTP, fila, e-mail, storage ou outro I/O lento dentro dela.
- Escolha isolation level, timeout e espera conforme risco de concorrência e suporte do provider.
- Retry somente falhas transitórias documentadas, como conflito/deadlock, com limite e backoff. Corpo inteiro precisa ser idempotente; não repita erro permanente.

## Erros

- Faça narrowing pelo tipo de erro exportado pela versão antes de ler `code` ou `meta`.
- Centralize tradução para erros do domínio/API. Não transforme todo erro Prisma em 400 ou 404.
- Códigos como `P2002`, `P2003`, `P2025`, `P2024` e `P2034` podem orientar conflito, referência, ausência, pool e retry, mas confirme documentação da versão.
- Não exponha SQL, stack, constraint interna, connection string ou `meta` ao cliente. Registre contexto seguro e preserve causa para diagnóstico.
- Diferencie validação de entrada, conflito de negócio, falha transitória e indisponibilidade de infraestrutura.
