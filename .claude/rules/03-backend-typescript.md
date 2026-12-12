---
description: Convenções para APIs Node/TypeScript, NestJS e Prisma quando usados no projeto
alwaysApply: false
---

# Backend TypeScript

- Separe entrada HTTP, regra de negócio e acesso a dados conforme arquitetura já existente. Mantenha contratos e erros consistentes.
- Em NestJS, preserve módulos por domínio, controllers enxutos, services coesos e DTOs/pipes/guards quando apropriados.
- Segurança, tenant e idempotência seguem as regras gerais do AGENTS.md.
- Em Prisma, preserve schema e migrações existentes. Considere integridade, índices, unicidade, transações e impacto em queries e seeds.
- Não adote Prisma apenas por esta rule. Se projeto usa outro ORM ou acesso a dados, siga ferramenta existente.
- Para detalhes técnicos, use skills nestjs e prisma conforme tarefa.
