# Movimento de marca, narrativa e ilustração

Adaptado de lottiefiles/motion-design-skill (MIT); ver [aviso de terceiros](../NOTICE.md). Use em marketing, onboarding, sucesso, ilustração, Lottie ou identidade de movimento. [Movimento e animação](motion.md) continua decidindo se algo anima, e prevalece em interface de uso frequente. Tokens e identidade do projeto têm prioridade.

## Antes de animar

1. Que sensação a pessoa deve ter?
2. Qual elemento é o principal?
3. Que mudança a animação conta?

Camadas secundária e ambiente são opcionais: acrescente só quando servirem à resposta acima.

## Personalidade

Escolha uma por produto; um momento específico pode tomar emprestada outra.

| Perfil | Rápida / padrão / lenta | Curva | Overshoot | Entrada típica |
| --- | --- | --- | --- | --- |
| Corporativo | 200 / 300 / 450 ms | `cubic-bezier(0.2, 0, 0, 1)` | 0 a 3% | deslocamento curto com opacidade |
| Premium | 350 / 500 / 800 ms | `cubic-bezier(0.4, 0, 0.2, 1)` | 0% | fade lento, escala de 98% a 100% |
| Lúdico | 150 / 250 / 400 ms | ease-out com retorno, ou spring | 10 a 20% | sobe com bounce |
| Enérgico | 100 / 180 / 300 ms | ease-out expo | 15 a 30% | entra rápido pela borda |

As durações são para marketing e momentos raros; em interface comum valem os limites de [movimento e animação](motion.md). Identidade de movimento: uma curva principal, três durações e um padrão de entrada, registrados no `DESIGN.md`.

## Emoção

| Intenção | Caráter | Duração |
| --- | --- | --- |
| Alegria | arcos, leve overshoot | 200 a 400 ms |
| Calma | suave, curvas amplas | 500 a 1000 ms |
| Urgência | direto, sem overshoot | 100 a 200 ms |
| Surpresa | expansão rápida | 150 a 300 ms |
| Elegância | lento e controlado | 400 a 700 ms |

Cor e movimento reforçam o estado, nunca são o único sinal.

## Narrativa

| Ato | Parte do tempo | Conteúdo |
| --- | --- | --- |
| Antecipação | 10 a 20% | pequeno recuo antes da ação; omita abaixo de 200 ms |
| Ação | 30 a 50% | o movimento principal |
| Reação | 10 a 20% | sombra ou vizinhos respondem 50 a 150 ms depois |
| Resolução | 20 a 30% | assenta no estado final |

Princípios de animação úteis: squash and stretch preservando volume (não em premium), arcos leves em trajetórias, ação secundária com 30 a 50% da amplitude e destaque do principal reduzindo o entorno.

## Ambiente e movimento contínuo

Só em área decorativa; nunca atrás de texto que a pessoa lê ou usa.

| Efeito | Referência |
| --- | --- |
| Respiração | escala 0,98 a 1,02, ciclo de 2 a 4 s |
| Flutuação | 5 a 15px, ciclo de 3 a 5 s, durações diferentes entre elementos |
| Gradiente | ciclo de 8 a 20 s, quase imperceptível |
| Parallax | menos de 100px no total; nunca em texto; evite no celular |
| Partículas | menos de 20, só `transform` e `opacity` |

- Movimento automático com mais de 5 s precisa de controle para pausar.
- Com `prefers-reduced-motion`, loops ficam estáticos e não iniciam sozinhos.
- Pause fora da área visível e evite zoom grande, giro de elemento grande e várias camadas de parallax.

## Arquivo renderizado

Pedido de MP4, GIF, Lottie JSON ou dotLottie exige ferramenta de exportação: use a que o projeto ou o usuário já tiver e diga quando não houver. Não instale nem conecte serviço externo sem pedido.

## Verificação

Assista ao ciclo completo e repetido, com movimento reduzido ativo e em aparelho intermediário. Declare o que não foi observado.
