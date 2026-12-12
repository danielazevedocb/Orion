---
name: security-audit-nextjs
description: >-
  Audita segurança de projetos Next.js ou React: dependências, autorização,
  injeção, segredos e integrações, com evidências e versões instaladas. Use
  quando o usuário pedir auditoria ou revisão de segurança. Para revisão de
  código geral sem foco em segurança, use code-review.
---

# Security Audit (React / Next.js / TypeScript)

## Quando usar

Use em pedido explícito de auditoria ou revisão de segurança de projeto Next.js/React, com ou sem nome da skill. Aceite path informado pelo usuário. Se pedido for estreito, como verificar um XSS ou advisory, analise apenas essa questão; não execute fluxo completo sem necessidade. Não invoque em revisão de código geral sem foco de segurança.

Scanner orientado a **pesquisador de segurança**: contexto, fluxo de dados e mitigações do **framework na versão que o projeto realmente usa** — não uma versão fixa global.

**Idioma do relatório:** português (termos OWASP/CVE podem ficar em inglês).

**Multi-repo:** cada execução começa lendo o `package.json` e lockfile **do repositório (ou subpath) auditado**. Funciona em Next 14–16+, React 18–19+, com ou sem Prisma/Stripe/Auth.js.

## Princípios

1. **Versão instalada > última lançada** — auditar CVEs e APIs na versão do lockfile; “há versão mais nova” é só **INFO** sem advisory
2. **Evidência > padrão** — não reportar só por `dangerouslySetInnerHTML`, ausência de `middleware.ts` **em Next 16+** (usar `proxy.ts` — `refs/proxy-middleware.md`), ou CSP/HSTS ausente em `next.config`
3. **Rastrear imports** — auth em helpers (`auth()`, wrappers, `canPermission`)
4. **Auto-verificação** — `refs/false-positives.md` em todo achado
5. **Auditoria é leitura** — apresente propostas de correção; se usuário também pedir remediação, implemente depois da análise no escopo autorizado

## Fluxo de execução (ordem fixa)

### Step 1 — Escopo, stack e versões

1. Path informado → só esse escopo; senão → raiz do projeto (respeitar monorepo)
2. **Obrigatório:** `refs/project-stack.md` — versões instaladas, router, deps presentes
3. Confira lockfile e gerenciador de pacotes. Comando abaixo vale apenas para npm:
   ```bash
   npm ls next react react-dom --depth=0
   ```
   Lockfile: `package-lock.json` | `pnpm-lock.yaml` | `yarn.lock`
4. Opcional (INFO no relatório):
   ```bash
   npm view next version && npm view react version
   ```
5. Aplicar gates de major (Next 14/15/16, React 18/19) de `project-stack.md` §4–5; se Next ≥ 16 → `refs/proxy-middleware.md`
6. Carregar `refs/language.md` + mapear superfície em `refs/nextjs-checklist.md` §1

### Step 2 — Dependências do projeto atual

- Use auditoria compatível com lockfile e gerenciador detectados (`npm audit`, `pnpm audit`, `yarn npm audit` ou equivalente). Não instale pacotes nem rode `audit fix` para auditar.
- Analise árvore completa. Separe dependências de runtime, build, CI e desenvolvimento; devDependency também pode ter impacto no artefato ou na cadeia de build.
- CVE/GHSA apenas para pacotes **deste** lockfile
- Versão citada = **instalada**, não range do `package.json`
- Versão antiga sem advisory de dependência → no máximo **INFO** (upgrade opcional)
- Classifique severidade pelo caminho de exploração real, não apenas pela classificação `dependencies`/`devDependencies`

### Step 3 — Segredos e exposição

- `refs/secrets.md`
- `git ls-files` para arquivos sensíveis **tracked**
- CI/CD, `next.config`, Docker
- Nunca imprimir valores completos de segredos em comandos ou no relatório; mostre apenas nome, arquivo, linha e valor mascarado

### Step 4 — Scan profundo (código)

`refs/nextjs-checklist.md` — marcar itens conforme deps detectadas (ex.: sem Stripe → pular webhook).

| Categoria   | Foco                                                                                  |
| ----------- | ------------------------------------------------------------------------------------- |
| Injeção     | Prisma/Drizzle raw, XSS real, SSRF                                                    |
| AuthZ/AuthN | Server Actions, `route.ts`, BOLA/IDOR, sessão                                         |
| Dados       | PII em logs/API, rotas públicas                                                       |
| Crypto      | tokens fracos, hash obsoleto                                                          |
| Lógica      | webhooks, race, rate limit                                                            |
| Config      | `NEXT_PUBLIC_*`, `allowedOrigins` (proxy); CSP/HSTS só via `refs/security-headers.md` |

**Não** auditar Python/Java/Go salvo pedido explícito.

### Step 5 — Fluxo entre arquivos

Entrada → validação → auth → autorização → sink (DB, fetch, HTML, fs, pagamentos).

Em toda versão com Server Actions: página protegida **não** substitui auth na action/DAL chamada.

### Step 6 — Anti-falso-positivo

`refs/false-positives.md` — descartar ou rebaixar; listar descartes no relatório.

### Step 7 — Relatório

`refs/report.md` — incluir bloco **Stack detectado** de `project-stack.md` §8.

### Step 8 — Patches (CRITICAL e HIGH)

Proponha before/after somente quando útil. Se o pedido for apenas auditoria, informe que nada foi alterado. Se remediação já estiver autorizada, aplique as correções no escopo e relate validação; não exija uma nova aprovação nem diga que nada foi alterado.

**Não** incluir patches de CSP/HSTS genéricos em `next.config` (hardening opcional → texto INFO em `refs/security-headers.md`, não Patch Proposals). Mascare segredos também em snippets de antes/depois.

## Guia de severidade

| Nível    | Significado                                                         |
| -------- | ------------------------------------------------------------------- |
| CRITICAL | Exploração imediata (SQLi, RCE, bypass auth, secret live no Git)    |
| HIGH     | Exploit claro (IDOR, XSS stored, webhook sem assinatura)            |
| MEDIUM   | Condições ou encadeamento (CSRF em proxy mal configurado)           |
| LOW      | Boas práticas pontuais                                              |
| INFO     | Versão antiga sem advisory; ausência de headers apenas no código, sem deploy verificado |

## Regras de saída

- Tabela resumo primeiro
- Achados por **categoria**
- Path + linha + snippet
- **Stack detectado (instalado)** sempre no cabeçalho
- Comparar com latest só em INFO
- Falsos positivos descartados quando houver

## Referências

| Arquivo                    | Uso                                                  |
| -------------------------- | ---------------------------------------------------- |
| `refs/project-stack.md`    | Step 1 — versões e gates (obrigatório)               |
| `refs/language.md`         | Padrões JS/TS/React/Next por major                   |
| `refs/nextjs-checklist.md` | Steps 4–5                                            |
| `refs/secrets.md`          | Step 3                                               |
| `refs/false-positives.md`  | Step 6                                               |
| `refs/security-headers.md` | CSP/HSTS — não patch genérico cross-version          |
| `refs/proxy-middleware.md` | Next ≥ 16: `proxy.ts`; Next &lt; 16: `middleware.ts` |
| `refs/report.md`           | Step 7                                               |

Este SKILL.md decide quais refs carregar e em que ordem. Menções entre refs (por exemplo, "ver `proxy-middleware.md`") apontam para arquivos desta mesma tabela: leia o arquivo completo pela tabela, não abra cadeias de refs a partir de outra ref.

## Documentação externa (por versão instalada)

Para confirmar APIs/comportamento de segurança, resolva Next.js no Context7 e selecione a versão instalada quando disponível. Não invente IDs de versão. Se só houver docs de outra versão, registre a diferença e confirme no código/changelog da versão instalada antes de recomendar alteração.

## Atalhos grep (pistas, não achados)

```
dangerouslySetInnerHTML
$queryRawUnsafe
Prisma.sql
'use server'
export const GET = auth
proxy.ts
middleware.ts
constructEvent
sk_live_
```

Confirmar contexto antes de reportar.
