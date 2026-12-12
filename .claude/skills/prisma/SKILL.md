---
name: prisma
description: >-
  Trabalha com Prisma ORM de forma compatível com a versão do projeto: schema,
  migrations, client, consultas, transações, raw SQL, seeds, erros, conexões,
  performance e upgrades. Use quando o projeto já usar Prisma ou o usuário pedir
  Prisma. Não use para SQL com outro ORM nem adote Prisma sem solicitação.
---

# Prisma ORM

## Antes de agir

1. Detecte package manager e versão instalada de `prisma` e do runtime/client correspondente pelo manifesto e lockfile. Não presuma versão mais recente nem permita download implícito de CLI ausente.
2. Localize `schema.prisma`, `prisma.config.*`, migrations, scripts, generator, `output`, provider, adapter e ponto único de instanciação do client.
3. Identifique ambiente e banco-alvo sem imprimir connection string ou segredo. Diferencie desenvolvimento local, teste, staging e produção.
4. Consulte Context7 e documentação oficial específica da versão antes de usar CLI ou API. Não misture receitas de majors diferentes; upgrade é tarefa separada e explícita.

## Escolha de referência

- Configuração, versão, generator, adapters, imports, ambiente ou upgrade: leia [versão e configuração](references/version-and-setup.md).
- Models, relações, índices, migrations, introspecção ou seed: leia [schema e migrations](references/schema-and-migrations.md).
- Consultas, writes, raw SQL, transações ou erros: leia [client e transações](references/client-and-transactions.md).
- Conexões, segurança, multitenancy, performance, deploy ou testes: leia [runtime, segurança e performance](references/runtime-security-performance.md).

Carregue somente referências pertinentes. Em mudança de schema com impacto no runtime, leia também client e runtime.

## Limites de segurança

- Alterar arquivo local não autoriza aplicar migration, seed ou comando contra banco remoto.
- Antes de `migrate reset`, `db push --force-reset`, `db push --accept-data-loss`, seed em banco compartilhado ou recuperação com `migrate resolve`, obtenha autorização explícita para alvo e impacto exatos.
- Nunca execute `migrate dev` em produção. Use fluxo de deploy compatível com versão e projeto, com migrations revisadas e comprometidas.
- Não exponha URLs, credenciais, SQL sensível, dados pessoais ou detalhes internos de erro. Não commite `.env`.

## Fluxo comum

1. Entenda mudança de negócio, contrato de dados, compatibilidade e risco para dados existentes.
2. Faça menor alteração coerente com schema, migrations e arquitetura atuais.
3. Revise SQL gerado e plano de migração quando houver mudança estrutural ou de dados.
4. Execute validação, geração, build e testes relevantes usando ferramentas já instaladas e versão detectada.
5. Relate arquivos alterados, comandos executados, banco atingido, verificações concluídas e qualquer etapa não executada.
