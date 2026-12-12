---
name: python
description: >-
  Orienta Python moderno independente de framework: ambiente e dependências
  (uv, poetry, pip), pyproject.toml, ruff, tipagem, estrutura de código,
  async, logging, configuração, segurança e testes com pytest. Use quando o
  projeto for Python (pyproject.toml, requirements.txt) ou o usuário pedir
  código, script, pacote ou testes em Python. Para Django use django; para
  FastAPI use fastapi; para revisão geral de diff ou PR use code-review
  (revisão de segurança de código Python fica aqui).
---

# Python

Identifique antes de alterar: versão do Python (`requires-python`, `.python-version`), gerenciador de dependências, lockfile e ferramentas de lint, formatação, tipos e teste já configuradas. Preserve o que existe; não troque de gerenciador nem adote ferramenta nova sem pedido.

## Ambiente e dependências

- Use o gerenciador do projeto: `uv` (`uv add`, `uv sync`, `uv run`), Poetry ou pip com venv. Não instale em Python global.
- Dependências e metadados em `pyproject.toml`; grupos de desenvolvimento separados das de runtime. Commite o lockfile e use-o no CI (`uv sync --locked`).
- Fixe `requires-python` e não use sintaxe acima da versão suportada (`X | None` exige 3.10+, `match` 3.10+, `tomllib` 3.11+).
- Versões do Python com suporte (nov/2026): 3.11 a 3.14. A 3.10 saiu de suporte em out/2026 e a 3.9 já antes; em projeto que ainda as use, sinalize o risco sem subir a versão por conta própria. Confira a tabela em devguide.python.org/versions.
- Adicione dependência só quando a stdlib não resolver; confira licença, manutenção e versão via Context7.

## Estrutura de projeto

Vale para projeto novo ou a pedido; em projeto existente, preserve o layout adotado. Em Django e FastAPI, a convenção do framework prevalece (skills `django` e `fastapi`).

- Pacote ou biblioteca: `src/` layout (`src/<pacote>/`, `tests/` e `pyproject.toml` na raiz). Ele evita importar a cópia em desenvolvimento por acidente e força testar o pacote instalado; exige instalação editável (`uv sync`, `pip install -e .`) para rodar. O layout plano (`<pacote>/` na raiz) é aceitável em app ou script simples, sem distribuição.
- Testes em `tests/` fora do pacote, espelhando a estrutura dele. `__init__.py` nos pacotes; `__main__.py` para permitir `python -m <pacote>` em CLIs.
- Aplicação: módulos por funcionalidade (`billing/`, `users/`) com modelos, regras e acesso a dados juntos enquanto forem pequenos, em vez de pastas por camada técnica em todo o projeto. Mantenha um ponto de entrada fino (`main.py`, `cli.py`) que lê configuração e monta dependências.
- Evite `utils.py`/`helpers.py` como depósito, imports circulares (extraia o contrato comum para outro módulo) e efeito colateral na importação.
- Clean/Hexagonal (domain, services, ports/adapters) só quando o usuário pedir ou o projeto já usar, e de preferência no núcleo de um domínio complexo. Em projeto pequeno, avise do custo (mais módulos, protocolos e mapeamentos) em vez de impor.
- Ferramentas e scripts auxiliares fora do pacote (`tools/`, `scripts/`); configuração de lint, tipos e testes no `pyproject.toml`.

## Estilo, lint e tipos

- Formatação e lint com a ferramenta do projeto (ex.: `ruff check` e `ruff format`). Se for configurar do zero, comece com `select = ["E", "F", "I", "B", "UP"]` e amplie por grupo; evite `ALL`, que liga regras novas a cada upgrade.
- Type hints em funções públicas e fronteiras (entrada/saída de módulo). Verifique com o checker do projeto (mypy ou pyright). Evite `Any` e `# type: ignore` sem motivo.
- Nomes: `snake_case` para funções e variáveis, `PascalCase` para classes, `UPPER_CASE` para constantes. Funções pequenas e com uma responsabilidade.

## Padrões de código

- Estruturas de dados: `dataclass` para dados internos simples; Pydantic na fronteira com entrada externa (ver `fastapi`); `TypedDict`/`NamedTuple` quando apropriado.
- Caminhos com `pathlib`, não concatenação de strings. Recursos com `with` (arquivos, conexões, locks).
- Exceções específicas; capture o mínimo e nunca `except:` nu nem `except Exception: pass`. Use `raise ... from err` para preservar a causa.
- Não use argumento default mutável (`def f(x=[])`); use `None` e crie dentro.
- Compreensões e geradores para transformar coleções; não construa listas grandes só para iterar.
- `logging` com logger por módulo (`logging.getLogger(__name__)`) em vez de `print`; não registre segredos nem dados pessoais.

## Async

- Use `async` só em I/O assíncrono real. Código bloqueante (CPU, `requests`, driver síncrono, `time.sleep`) dentro de `async def` trava o event loop: use `asyncio.to_thread`, executor ou biblioteca async.
- Mantenha referência às tasks criadas (`asyncio.create_task`) e trate cancelamento e timeouts. Use `asyncio.TaskGroup` (3.11+) para concorrência estruturada.
- Não misture `asyncio.run` dentro de código que já roda em um loop.

## Configuração e segredos

- Configuração por variáveis de ambiente, validada na inicialização (ex.: `pydantic-settings` se já houver Pydantic). Falhe cedo quando faltar valor obrigatório.
- Nada de segredo no código, no repositório, em log ou em mensagem de erro. Documente variáveis necessárias em um `.env.example`.

## Segurança

- Consultas SQL sempre parametrizadas; nunca `f-string` com entrada do usuário.
- Nunca `pickle.loads`, `eval`, `exec` ou `yaml.load` (use `yaml.safe_load`) em dado não confiável. `subprocess` com lista de argumentos e sem `shell=True` para entrada externa.
- Valide caminhos de arquivo vindos do usuário (path traversal) e limite tamanho de upload.
- Compare tokens com `hmac.compare_digest`; gere segredos com `secrets`, não `random`. Hash de senha com Argon2, bcrypt ou scrypt, nunca MD5 ou SHA simples.
- Audite dependências com a ferramenta do projeto (ex.: `pip-audit`, `uv`/Dependabot) quando relevante.

## Testes

- `pytest` (ou o runner existente): arquivos `test_*.py`, `assert` simples, `@pytest.mark.parametrize` para variações, fixtures para preparação e limpeza.
- Teste comportamento observável (entrada, saída, efeito), cobrindo caminho principal, erros e bordas. Não teste detalhes de implementação.
- Isole I/O externo com fakes ou `monkeypatch`/`unittest.mock`; tempo e aleatoriedade controlados. Testes não podem depender de ordem nem de rede real.
- Rode a suíte e o lint do projeto antes de concluir e relate o que não pôde ser verificado.

## Anti-padrões

- Tratar `requirements.txt` sem versões como reprodutível.
- Misturar código bloqueante em `async def`.
- `except Exception` que engole o erro; `print` como logging.
- Lógica de negócio no módulo de entrada (view, rota, CLI) em vez de função testável.
- Importação circular resolvida com import dentro de função sem refatorar a dependência.
