# Schema e migrations

Use para models, tipos, relações, constraints, índices, migrations, introspecção e seed.

## Schema

- Modele invariantes no banco quando possível: nullability, FKs, unicidade, defaults e constraints suportadas.
- Escolha IDs, tipos nativos, precisão, enums e relações conforme provider e domínio. Considere serialização de `BigInt`, `Decimal`, `DateTime` e bytes na borda da API.
- Defina `onDelete` e `onUpdate` explicitamente quando comportamento tiver impacto de negócio. Revise efeitos em cascata.
- Use `@map` e `@@map` para preservar nomes existentes quando necessário; não renomeie coluna implicitamente como drop/create.
- Crie `@unique`, `@@unique` e `@@index` a partir de constraints e consultas reais. Considere ordem de colunas, seletividade, custo de escrita e recursos específicos do banco.
- Em multitenancy, inclua tenant em constraints e índices quando modelo exigir isolamento ou unicidade por tenant.

## Escolha de comando

- Desenvolvimento com histórico de migrations: crie migration nomeada pelo fluxo do projeto, normalmente `migrate dev`.
- Staging/produção: aplique somente migrations comprometidas pelo comando de deploy da versão, normalmente `migrate deploy`.
- Prototipação descartável: `db push` pode sincronizar schema sem histórico; não use como atalho de produção.
- Banco existente: introspecção com `db pull` exige revisar diff e preservar customizações do schema.
- Recuperação/baseline: `migrate resolve` altera estado de migrations; use apenas com diagnóstico, plano e autorização explícitos.

Nunca use `migrate dev` em produção. `migrate deploy` aplica arquivos existentes; não cria migration, não resolve drift automaticamente e pode não gerar client.

## Mudança segura

1. Leia histórico e estado atual antes de editar schema.
2. Avalie linhas existentes, nullability, defaults, locks, duração, compatibilidade com versões antigas do app e espaço adicional.
3. Gere migration em desenvolvimento e revise SQL completo. Edite migration ainda não aplicada quando necessário para preservar dados.
4. Não reescreva migration aplicada em ambiente compartilhado. Crie correção nova.
5. Para mudança incompatível, use expand-and-contract: adicionar estrutura compatível, migrar/backfill em lotes, mudar aplicação, validar e remover legado depois.
6. Teste migration desde estado anterior em banco compatível com produção. Defina backup, observabilidade e plano de recuperação; não suponha rollback automático.

Separe DDL e backfill pesado quando isso reduzir lock ou risco. Backfill deve ser retomável, observável e idempotente quando possível.

## Seeds

- Configure seed segundo versão detectada, inclusive `prisma.config.*` quando aplicável.
- Mantenha seed determinístico e idempotente quando possível. Não inclua segredo ou dado real.
- Não execute seed automaticamente em banco compartilhado ou produção sem pedido explícito.
- Teste repetição e falha parcial. Diferencie fixtures de teste, dados locais e dados essenciais de bootstrap.

## Operações destrutivas

`migrate reset`, `db push --force-reset` e `db push --accept-data-loss` podem apagar dados. Confirme banco-alvo, explique perda esperada e obtenha consentimento explícito imediatamente antes da execução. Nunca trate `--force` como consentimento.
