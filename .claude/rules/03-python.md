---
description: Convenções para projetos Python, Django, FastAPI e seus testes; aplicar quando a stack do projeto for Python (pyproject.toml, requirements.txt ou manage.py), não por um script .py isolado
alwaysApply: false
---

# Python

- Preserve estrutura do projeto. Use nomes claros, funções focadas e exceções específicas.
- Em Django, mantenha responsabilidades entre views, serializers/forms, models e services conforme necessidade. Revise migrações e consultas relacionais afetadas.
- Em FastAPI, use contratos e validação com Pydantic conforme versão do projeto; deixe rotas enxutas e retorne erros/status consistentes.
- Se Django e FastAPI coexistirem, aplique orientação do framework correto à pasta relevante.
- Teste comportamento alterado com runner existente, cobrindo caminho principal, erros e bordas relevantes. Evite testes acoplados à implementação.
- Segurança, autorização por objeto e tenant seguem as regras gerais do AGENTS.md. Em Python: em Django, `DEBUG` desligado e `SECRET_KEY` fora do código em produção, e ORM em vez de SQL montado por string; em FastAPI, autorização em `Depends` por rota e modelo de resposta que filtre campos.
- Para detalhes técnicos, use as skills python, django e fastapi conforme a tarefa.
