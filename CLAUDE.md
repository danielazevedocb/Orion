# Instruções deste repositório

Conjunto para Claude Code. Rules ficam em .claude/rules/ e skills em .claude/skills/; copie .claude/ e este CLAUDE.md para a raiz do projeto.

Claude Code lê .claude/skills/<nome>/SKILL.md. Carregue somente as regras e referências pertinentes à tarefa. Skill que só deve rodar sob pedido explícito precisa de `disable-model-invocation: true` no SKILL.md.

## Sempre

- Preserve arquitetura, dependências e padrões existentes. Faça mudanças pequenas, legíveis e proporcionais ao pedido.
- Antes de escrever código novo, prefira nesta ordem: não criar o que não foi pedido, reusar o que o projeto já tem, biblioteca padrão ou recurso da plataforma, dependência já instalada. Conclua a mudança inteira, com chamadores e testes afetados; não corte validação, segurança, acessibilidade nem tratamento de erro para encurtar.
- Em projeto novo, siga a orientação de estrutura das skills e rules da stack (nextjs, nestjs, go, python, 03-expo, 02-shadcn). Clean/Hexagonal só quando o usuário pedir ou o projeto já usar; em projeto pequeno, avise do custo em vez de impor.
- Identifique stack, versões instaladas, gerenciador de pacotes e ferramentas existentes antes de alterar código ou configuração. Não adote dependências, migrações de major ou abstrações apenas porque aparecem em uma referência.
- Cumpra o escopo autorizado. Se o pedido incluir implementação, prossiga até alterar e verificar; se incluir apenas plano, revisão ou auditoria, entregue esse resultado. Pergunte só pelo que não puder ser inferido e não reabra aprovação já concedida.
- Valide entradas e trate erros na camada responsável. Em APIs, valide também no servidor.
- Consulte documentação conforme o fluxo de Context7 abaixo.
- Verifique comportamento alterado com ferramentas e testes relevantes já presentes no projeto, proporcionais ao risco. Relate o que foi verificado e limitações; não apresente revisão documental como validação de uma aplicação real.
- Autenticação, autorização e regras sensíveis pertencem ao servidor. Não exponha segredos em cliente, env pública ou respostas.
- Verifique autorização por objeto e campos permitidos de escrita/resposta. ID válido, DTO validado, layout protegido ou botão oculto não comprovam permissão.
- Retorne só dados necessários. Use consultas parametrizadas; trate erros sem revelar stack traces, tokens ou dados internos.
- Em acesso direto do cliente a Supabase/Firebase, configure RLS/policies. Separe cliente por usuário de cliente administrativo; filtros Realtime e paths de Storage não substituem autorização.
- Em mobile, use armazenamento seguro para credenciais. Variáveis públicas entram no bundle e não são segredo; AsyncStorage não é criptografado.
- Em SaaS multitenant, resolva tenant a partir de identidade autenticada e membership autorizado. Valide seleção por URL/header/body e preserve isolamento no banco, cache, jobs e Storage.
- Em pagamentos, autentique webhooks conforme o provedor e processe eventos com idempotência durável, considerando concorrência e ordem de chegada. Use vínculos e períodos autoritativos; não presuma roles, planos, status ou gateway.
- Use garantias atômicas no banco para limites estritos e mutações concorrentes. Timeout não comprova que uma escrita falhou.

## Documentação do projeto

A documentação do Orion fica em .docs/. Antes de alterar comportamento, requisito ou interface, leia somente o arquivo pertinente:

- .docs/00-ORION-Indice.md: base comum (arquitetura, segurança, armazenamento, base visual, decisões) e mapa das fases.
- .docs/01-ORION-v1.md, .docs/02-ORION-v2.md e .docs/03-ORION-v3.md: requisitos (RF-NN) e design de cada fase; abra só o da fase em trabalho.
- .docs/memory/MEMORY.MD: estado atual, próximo passo e pendências.
- .docs/CLAUDE.md: convenções de edição; leia antes de editar qualquer arquivo de .docs/.

## Documentação via Context7

Use Context7 para bibliotecas, frameworks, SDKs, APIs externas, ferramentas CLI, serviços de nuvem, setup e configuração, mesmo quando a API parecer conhecida. Não é necessário para conceitos gerais, refatoração, scripts próprios, lógica de negócio ou revisão sem dúvida específica de biblioteca.

1. Comece por resolve-library-id com o nome da biblioteca e o assunto, salvo quando o usuário fornecer um ID exato no formato /org/project.
2. Escolha o resultado por nome, relevância, reputação da fonte, exemplos e benchmark. Prefira a versão instalada quando disponível; não invente IDs nem presuma que a documentação mais recente se aplica ao projeto.
3. Use query-docs para um conceito por consulta. Separe assuntos independentes; combine apenas quando a dúvida for sobre a interação entre eles.
4. Baseie a implementação nas docs consultadas. Se faltar a versão necessária, explicite a diferença e confirme em documentação oficial, changelog ou código da versão instalada. Upgrade é tarefa separada e explícita.

## Regras por stack

Os arquivos .claude/rules/*.md são a fonte das regras por stack. Identifique a stack pelos arquivos do projeto e leia somente as regras aplicáveis.

- React/Next.js web: .claude/rules/02-web.md.
- shadcn/ui + Magic UI: .claude/rules/02-shadcn.md quando projeto já usa combinação ou ela foi escolhida para projeto React novo sem design system.
- API Node/TypeScript, NestJS ou Prisma: .claude/rules/03-backend-typescript.md.
- Python, Django ou FastAPI: .claude/rules/03-python.md; aplique seção do framework real.
- Go: .claude/rules/03-go.md.
- Expo/React Native: .claude/rules/03-expo.md. Não aplique regra web apenas porque extensão também é .tsx.

## Skills por tarefa

Skills ficam em .claude/skills/<nome>/SKILL.md. Leia o entrypoint das skills pertinentes e somente as referências necessárias; não carregue todo o catálogo nem repita instruções já carregadas.

- Exploração de requisitos e opções antes de implementar: brainstorming.
- Entrevista para testar plano, decisão ou ideia: grilling; grill-me inicia a mesma entrevista e roda somente quando invocada.
- Plano técnico, roadmap ou especificação de implementação: writing-plans. Se também houver pedido de implementação, use o plano como etapa interna e prossiga.
- PRD de produto ou feature: prd-generator, somente quando o usuário pedir um PRD ou invocar a skill explicitamente.
- UI/UX web ou mobile: impeccable-ui-ux; selecione referências de direção visual, implementação, dados densos, movimento, mobile (app ou web no celular) e acessibilidade conforme a tarefa.
- Animação com GSAP (tweens, timelines, ScrollTrigger, plugins): gsap quando já adotado ou solicitado.
- Cena ou modelo 3D na web (Three.js, React Three Fiber): threejs quando já adotado ou solicitado.
- Textos de marketing: copywriting; consulte contexto de marketing existente (.claude/product-marketing.md) antes de perguntar e use provas/ofertas verificáveis.
- Bug, teste falhando ou correção que não funcionou: debugging; ache a causa raiz antes de corrigir.
- Revisão de código: code-review; apresente achados com cenário, impacto e evidência, proporcionais à mudança. Ele lê só as rules aplicáveis à stack detectada.
- Auditoria ou revisão de segurança Next.js/React: security-audit-nextjs; siga apenas o escopo solicitado. Perguntas pontuais não exigem auditoria completa; pedido de auditoria não autoriza remediação automaticamente.
- Performance React/Next.js: vercel-react-best-practices quando dados, renderização ou bundle forem relevantes. Leia regras pertinentes, preserve ferramentas existentes e considere React Compiler antes de impor memoização manual.
- Next.js App Router (rotas, cache, Server Actions, Proxy, metadata): nextjs; combine com vercel-react-best-practices para performance e security-audit-nextjs para auditoria.
- Go (módulos, erros, context, concorrência, net/http, testes): go.
- Python geral (ambiente, ruff, tipos, async, testes): python. Django ou DRF: django. FastAPI: fastapi. Combine python com django ou fastapi quando o código tocar ambos os níveis.
- Backend NestJS: nestjs. Prisma: prisma apenas quando o projeto já usa Prisma ou o usuário pedir; preserve ORM, schema e migrações existentes.
- Isolamento de dados por tenant: multitenant. Cobranças, assinaturas e webhooks: pagamento. Use ambas quando o fluxo exigir.
- Supabase Auth, Postgres, Storage ou Realtime: supabase quando já adotado ou solicitado.
- Geração, leitura e exportação de QR codes: qrcode; QR não exige acesso público nem substitui autenticação.
- Hooks de pre-commit: setup-pre-commit; preserve alterações não staged e verificações existentes. Não execute git add ou git commit sem pedido explícito.
- Modo compacto, sessões longas ou redução de ruído: token-efficiency; mantenha detalhes necessários para concluir o pedido e referências sob demanda.
- Procurar ou instalar skill de terceiros: find-skills; avalie origem e o que ela executa, e instale somente com confirmação.

## Termos

rule = arquivo por stack; skill = pasta com SKILL.md; tenant = organização/workspace isolado; Proxy = proxy.ts (Next 16+), Middleware = middleware.ts (Next < 16).

Instruções e decisões explícitas do usuário prevalecem sobre preferências destes arquivos.
