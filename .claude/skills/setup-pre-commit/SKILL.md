---
name: setup-pre-commit
description: >-
  Configura ou revisa hooks de pre-commit aproveitando gerenciador de pacotes,
  formatter, lint e testes existentes. Use quando o usuário pedir hooks de git,
  Husky, lint-staged, pre-commit ou pre-push.
---

# Hooks de pre-commit

1. Inspecione o gerenciador de pacotes, scripts, formatter, linter, hooks e CI existentes. Preserve a configuração adotada pelo projeto.
2. Defina verificações rápidas e proporcionais para pre-commit. Formatação e lint dos arquivos staged costumam caber no hook; testes completos e typecheck global podem ficar em CI ou pre-push, conforme custo e preferência do projeto.
3. Se o projeto JavaScript ainda não tiver solução de hooks, Husky + lint-staged é uma opção, não obrigação. Instale só dependências necessárias e confira comandos na documentação da versão usada. No Husky 9: `npx husky init`, script `"prepare": "husky"` (sem `install`) e hooks em `.husky/` como comandos simples, sem shebang nem `. "$(dirname -- "$0")/_/husky.sh"`, que o Husky 10 deixará de aceitar; em projeto ainda no Husky 8, mantenha a sintaxe dele. Em projeto Python, a opção usual é o framework `pre-commit` (`.pre-commit-config.yaml`, ex.: hooks do `ruff`), instalado com `pre-commit install`.
4. Configure ferramentas apenas para tipos de arquivo que suportam. Não crie configuração Prettier que substitua convenções existentes ou que formate todo arquivo sem necessidade.
5. Execute verificação pequena e representativa. Se algum script não existir, não invente um comando vazio; explique o ajuste necessário.
   Verifique o comportamento com arquivos staged e preserve alterações não staged. Hooks locais podem ser ignorados; verificações obrigatórias também precisam existir no CI. Não desabilite hooks existentes para contornar falhas.
6. Entregue arquivos alterados, comandos de verificação e eventuais limites. Não faça git add ou git commit sem pedido explícito.
