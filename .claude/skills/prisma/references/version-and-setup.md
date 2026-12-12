# Versão e configuração

Use para setup, troubleshooting, upgrade, generator, adapter, imports ou conexão inicial.

## Inventário obrigatório

- Leia `package.json` e lockfile para obter versões reais de `prisma`, client/runtime, adapters e driver do banco.
- Use binário já instalado para consultar versão quando necessário. Não use comando que possa instalar pacote silenciosamente.
- Localize `schema.prisma`, `prisma.config.*`, generator, caminho de `output`, provider e imports do client gerado.
- Identifique ESM/CJS, runtime Node/edge, framework, estratégia de deploy e banco real.
- Verifique migrations existentes antes de tratar projeto como setup novo.

Versões principais podem mudar generator, config, carregamento de ambiente, imports, driver adapters, pool, comandos e APIs de transação. Preserve major existente. Não faça upgrade incidental para corrigir outra tarefa.

## Prisma 7 (referência de compatibilidade)

Se o projeto estiver na major 7 (confirme no lockfile e no guia oficial de upgrade): o client exige driver adapter para todos os bancos; o generator padrão é `prisma-client` com `output` explícito (em vez de `prisma-client-js` em `node_modules`); a URL de conexão sai do `schema.prisma` e vai para `prisma.config.ts`; `.env` não é mais carregado automaticamente (carregue com `dotenv` ou equivalente); o pacote é ESM-first (CommonJS via `moduleFormat = "cjs"`); `$use()` foi substituído por client extensions; Node 20.19+ e TypeScript 5.4+. MongoDB não era suportado na 7: projeto com MongoDB permanece na 6. Projeto na 6 ou anterior mantém suas convenções (`prisma-client-js`, `@prisma/client`). Não aplique receita de uma major à outra.

## Setup e upgrade

- Em projeto existente, siga convenções e versão atuais. Corrija configuração mínima necessária.
- Em projeto novo, confirme provider, ambiente de execução e versão escolhida antes de instalar dependências ou provisionar banco.
- Trate upgrade de major como mudança própria: leia guia oficial, inventarie breaking changes, atualize geração/imports/adapters, regenere client e rode testes de integração.
- Não copie configuração de PostgreSQL para MySQL, SQLite, SQL Server, CockroachDB ou MongoDB. Recursos, tipos, relações e transações variam por provider.

## Ambiente e geração

- Carregue variáveis conforme versão e `prisma.config.*`; não suponha carregamento automático de `.env`.
- Valide presença de env sem registrar valor. Falhe com mensagem clara quando ausente.
- Respeite `output` do generator e imports já usados. Não suponha `@prisma/client`.
- Rode geração com CLI correspondente à dependência do projeto. Confirme política do repositório antes de versionar artefatos gerados.
- Separe URL usada por CLI/migrations daquela usada pelo runtime quando arquitetura exigir conexão direta, pooled ou proxy.

## Instância e ciclo de vida

- Reuse uma instância do client em processos longos; evite instância por request.
- Em desenvolvimento com hot reload, siga singleton já adotado para evitar pools duplicados.
- Conexão costuma ser lazy; use conexão explícita apenas quando startup exigir. Desconecte no encerramento, não após cada query.
- Em serverless/edge, confirme suporte do runtime, adapter e limites de pool/concurrency. Não copie tuning entre adapters.

Fontes: [Prisma ORM docs](https://www.prisma.io/docs/orm) e [skills oficiais Prisma](https://github.com/prisma/skills). Consulte versão atual via Context7 antes de aplicar sintaxe.
