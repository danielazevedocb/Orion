# Headers de segurança — evidência no deploy

Ausência de `headers()` em `next.config` não prova ausência de proteção: CDN, reverse proxy, Proxy/Middleware e handlers podem fornecer headers. Se só houver acesso ao código, registre essa limitação.

## Coleta

1. Detecte versão instalada do Next e integrações presentes.
2. Inspecione configuração do projeto e de deploy, incluindo CDN/proxy quando disponível no escopo.
3. Se houver URL autorizada para inspeção, examine respostas reais das rotas relevantes, redirects e diferenças entre dev e produção. Não execute exploração ativa fora do escopo.
4. Compare headers efetivos com comportamento esperado e risco da rota; não presuma defaults do host.

## Avaliação por contexto

| Evidência | Como tratar |
|---|---|
| Sem CSP/HSTS apenas no `next.config` | Informação/limitação; proteção na borda não foi verificada |
| Falta efetiva de proteção contra framing em ação sensível | Avaliar clickjacking e impacto concreto; não fixar LOW universal |
| CSP permissiva | Hardening contextual; não comprova XSS nem deve duplicar severidade de um XSS confirmado |
| `Access-Control-Allow-Origin: *` com credenciais | Browser bloqueia leitura CORS com credenciais; não é prova automática de vazamento ou HIGH |
| Origin atacante refletido/permitido com credenciais | Investigar leitura de resposta privada e controles de autenticação; pode ser explorável |

CORS controla acesso à resposta no browser; não autentica request nem substitui proteção CSRF. Verifique cookies/SameSite, origem aceita, preflight e respostas reais antes de concluir.

## CSP e Next.js

- Preserve modo de renderização, integrações e configuração existentes; confirme APIs na versão instalada.
- Nonces precisam ser gerados por resposta/requisição com fonte segura e encaminhados corretamente ao framework. Não use nonce constante/cacheado. Confira compatibilidade com renderização estática, cache e a versão instalada.
- Inventarie scripts, estilos, fontes, imagens, frames e conexões necessários. Stripe.js, analytics, componentes e scripts de hidratação podem precisar de regras próprias.
- Prefira rollout com `Content-Security-Policy-Report-Only`, análise de violações e teste antes de enforcement. Não imponha domínios de tutorial que não existem no projeto.
- CSP de meta tag tem limitações; resource hints do React não são headers de segurança.
- Valide build e execução de produção com scripts reais do projeto. Não presuma que dev reproduza o comportamento final.

## HSTS e framing

- Confira HTTPS e header efetivo no host; ausência no código não confirma ausência no deploy.
- `includeSubDomains`/preload exigem compatibilidade de todos os hosts envolvidos e plano de rollout. Não aplique HSTS agressivo em localhost por padrão.
- `frame-ancestors`/X-Frame-Options dependem do embedding permitido pelo produto. Não force DENY onde integrações legítimas precisam de frames.

## Correções e relatório

Proponha configuração proporcional à evidência e à tarefa, evitando headers duplicados/conflitantes em várias camadas. Falha confirmada deve ter rota, header observado, condição de exploração e impacto. Falta de acesso ao deploy fica como limitação, não como vulnerabilidade confirmada.

Se apenas analisar, diga que nenhuma alteração foi aplicada. Se remediação também foi autorizada, relate alterações, validação e limites reais.

## Fontes

- [Next.js CSP](https://nextjs.org/docs/app/guides/content-security-policy)
- [Next.js headers](https://nextjs.org/docs/app/api-reference/config/next-config-js/headers)
- [MDN — CORS e credenciais](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS)
- [MDN — Access-Control-Allow-Origin](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Access-Control-Allow-Origin)