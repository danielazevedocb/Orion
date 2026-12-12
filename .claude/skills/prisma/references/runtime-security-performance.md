# Runtime, segurança e performance

Use para lifecycle, pool, serverless, deploy, multitenancy, observabilidade, performance e testes.

## Segurança e isolamento

- Prisma parametriza consultas normais, mas não implementa autorização. Toda operação sensível precisa de AuthN/AuthZ e regra de negócio no servidor.
- Em multitenancy, derive tenant da identidade confiável e aplique filtro/constraint em toda leitura e escrita. Teste vazamento entre tenants.
- Client extensions ou middleware podem reduzir repetição, mas não substituem constraints, autorização ou RLS quando banco permite acesso direto ou exige defesa adicional.
- Use usuário de banco com menor privilégio necessário. Separe permissões de runtime e migrations quando infraestrutura permitir.
- Retorne DTO/projeção, não model completo. Trate campos secretos, tokens, hashes e dados pessoais como deny-by-default.

## Conexões e deploy

- Reuse client e pool. Dimensione pool, timeouts e concorrência conforme adapter, banco e número de réplicas/processos.
- Em serverless, limite explosão de conexões; confirme pooling/proxy suportado. Em processos longos, não desconecte por request.
- Produção usa migrations comprometidas e comando não interativo de deploy. Execute em etapa controlada, com apenas um responsável quando pipeline exigir.
- Gere client na etapa correta do build; não suponha que deploy de migration também gera artefatos.
- Confirme compatibilidade entre schema, client gerado e versão implantada antes de trocar tráfego.

## Performance e observabilidade

- Meça antes de otimizar: duração, frequência, volume retornado, plano `EXPLAIN`, locks e uso de índices.
- Corrija payload excessivo, query em loop, paginação profunda e filtro não indexado conforme evidência.
- Use logging de queries com cuidado: parâmetros podem conter dados sensíveis. Prefira métricas e tracing com redação.
- Monitore pool, timeouts, queries lentas, deadlocks e erros transitórios. Não aumente pool cegamente; banco tem limite global.
- Avalie `relationLoadStrategy`, batching, cache ou raw SQL apenas quando versão suportar e medição justificar.

## Testes

- Unitários podem mockar fronteira de repositório/data access; não reproduza comportamento interno do Prisma em mocks frágeis.
- Integração deve usar mesmo provider de produção quando tipos, constraints ou SQL específico importarem.
- Cubra constraints, relações, autorização/tenant, transações, rollback, concorrência, paginação, raw SQL e mapeamento de erros conforme risco.
- Aplique migrations desde estado conhecido antes da suíte. Teste caminho de upgrade do estado anterior, seed repetido e falha parcial quando houver mudança de dados.
- Isole banco de teste. Nunca aponte reset, truncate ou seed de teste para ambiente compartilhado.

## Verificação final

- `schema` e config validam na versão instalada.
- Client foi gerado no caminho esperado e imports compilam.
- Migration SQL foi revisado e testado quando aplicável.
- Testes relevantes passam sem atingir banco indevido.
- Nenhum segredo, dado sensível ou artefato gerado fora da política entrou no diff.
