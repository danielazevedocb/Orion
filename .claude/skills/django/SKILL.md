---
name: django
description: >-
  Orienta Django e Django REST Framework: apps, models, ORM e consultas,
  migrações seguras, views, forms/serializers, permissões, settings por
  ambiente, segurança, tasks e testes. Use quando o projeto tiver manage.py ou
  usar django, ou o usuário pedir model, view, migração, admin ou API em
  Django. Para Python geral use python; para FastAPI use fastapi.
---

# Django

Confira a versão instalada de Django (e de DRF, se houver) e o banco em uso. A LTS vigente é a 5.2 (suporte estendido até abr/2028); a 4.2 saiu de suporte em abr/2026 e não recebe mais correção de segurança, então sinalize como risco em projeto que ainda a use. Siga a série instalada (5.2, 6.0, 6.1). Consulte Context7 pela versão do projeto; não presuma recursos de uma major mais nova nem faça upgrade sem pedido. Em upgrade, leia as release notes e rode a suíte com avisos ativados (`python -Wa manage.py test`) para achar depreciações.

## Estrutura

- Um app por domínio coeso: `models.py`, `views.py`, `urls.py`, `admin.py`, `tests/`. Preserve a organização existente.
- Regra de negócio fora da view: em métodos de model/manager/queryset ou em módulo de serviço (`services.py`) quando o projeto o adotar. View, serializer e form fazem entrada, validação e resposta.
- Custom `User` model definido **no início** do projeto (`AUTH_USER_MODEL`); trocar depois é migração difícil.

## Models e ORM

- Defina `__str__`, `Meta.ordering` só se necessário, `db_index`, `unique`, `UniqueConstraint` e `CheckConstraint` para garantir integridade no banco, não só na aplicação.
- Evite N+1: `select_related` para FK/OneToOne e `prefetch_related` para M2M e relações reversas. Use `only()`/`values()` quando não precisar do objeto inteiro.
- Não itere `Model.objects.all()` para somar, filtrar ou contar: use `filter`, `annotate`, `aggregate`, `exists()`, `count()` no banco.
- Atualização concorrente: `F()` para incrementos no banco; `select_for_update()` **dentro de** `transaction.atomic()` para ler-e-alterar (só em bancos que suportam; no SQLite não tem efeito). Limites estritos precisam de constraint ou lock, não só `count()` seguido de `create()`.
- `transaction.atomic()` em operações com várias escritas. Efeitos externos (e-mail, fila) em `transaction.on_commit()`, para não disparar se a transação der rollback.
- Evite `signals` para fluxo de negócio principal: escondem dependência. Prefira chamada explícita.
- `bulk_create`/`bulk_update` não chamam `save()` nem signals; conheça a diferença.

## Migrações

- Gere com `makemigrations`, revise o arquivo e commite. Nunca edite migração já aplicada em outro ambiente; crie nova.
- Campo não nulo ou único em tabela com dados: faça em etapas (adicionar nulável, popular com `RunPython`, depois `AlterField`), conforme a documentação de migrações.
- Em tabela com tráfego, escritas concorrentes durante o `RunPython` podem criar linhas sem valor ou duplicadas. Faça o código novo gravar o campo antes de popular os dados e valide ausência de NULL e duplicata antes do `AlterField` final, que trava a tabela.
- `RunPython` usa `apps.get_model()`, não import direto do model, e declara `reverse_code` (ou `noop`). Dependa da migração mais recente de outro app quando usar o model dele.
- Em tabelas grandes e produção, avalie lock e tempo (índices `CONCURRENTLY` no PostgreSQL via `AddIndexConcurrently`) e a janela de deploy. `squashmigrations` só depois que todos os ambientes aplicaram as originais.

## Views, forms e DRF

- Valide entrada com `Form`/`ModelForm` ou serializer; não confie em `request.POST`/`request.data` cru. Em `ModelForm`/serializer, liste campos explicitamente (`fields = [...]`); evite `__all__` em dados de usuário (mass assignment).
- Autorização **por objeto**, não só login: filtre o queryset pelo dono/tenant (`get_queryset`) e use `get_object_or_404` sobre esse queryset. ID válido não prova permissão.
- DRF: defina `permission_classes` e `authentication_classes` explícitos (não deixe só o default permissivo), `pagination_class`, `throttle_classes` em endpoints públicos. Serializer de leitura e de escrita separados quando os campos diferirem; nunca exponha `password`, tokens ou campos internos.
- Prefira class-based views ou ViewSets conforme o padrão do projeto; mantenha consistência de status HTTP e formato de erro.

## Settings e segurança

- Settings por ambiente (base/dev/prod ou variáveis). Em produção: `DEBUG = False`, `SECRET_KEY` vinda do ambiente, `ALLOWED_HOSTS` explícito, `CSRF_TRUSTED_ORIGINS` quando necessário, cookies `SECURE`/`HTTPONLY`/`SameSite`, `SECURE_SSL_REDIRECT`/HSTS atrás de HTTPS.
- Rode `python manage.py check --deploy` com as settings de produção e trate os avisos.
- Não use `mark_safe`, `|safe`, `format_html` com entrada do usuário sem escapar; mantenha o autoescape. Não desative CSRF (`csrf_exempt`) sem motivo e outra proteção.
- SQL cru só com parâmetros (`raw(sql, params)`, `cursor.execute(sql, params)`), nunca formatação de string.
- Upload: valide tipo e tamanho, armazene fora do webroot executável, gere nomes próprios. Arquivos estáticos e de mídia servidos pelo servidor web/CDN, não pelo Django em produção.
- Admin restrito (URL, permissões, 2FA se aplicável).

## Tasks e performance

- Trabalho demorado sai do request: Celery, RQ ou o framework de tasks do projeto, com tasks idempotentes, retry e argumentos serializáveis (passe IDs, não objetos).
- Cache (`django.core.cache`) com chave que inclua usuário/tenant quando o dado for personalizado. Use `django-debug-toolbar` ou `assertNumQueries` para achar consultas redundantes.
- Em produção sirva com gunicorn/uvicorn atrás de proxy; conexões persistentes (`CONN_MAX_AGE`) conforme o banco.

## Testes

- Use o runner do projeto (`manage.py test` ou `pytest-django`). `TestCase` envolve cada teste em transação; `TransactionTestCase` só quando testar comportamento transacional ou `on_commit`.
- Dados com factories (factory_boy) ou fixtures pequenas; evite fixtures JSON gigantes.
- Teste views com `Client`/`APIClient`: status, autorização (usuário comum não acessa recurso alheio), validação e efeito no banco. Use `assertNumQueries` em listagens críticas.
- Rode `makemigrations --check --dry-run` no CI para detectar model alterado sem migração.

## Anti-padrões

- Lógica de negócio pesada na view ou no template.
- Loop com query dentro (N+1).
- Editar migração já aplicada; `RunPython` que importa o model real.
- `DEBUG = True` ou `ALLOWED_HOSTS = ["*"]` em produção.
- Filtrar por `request.user` só na UI e deixar o queryset exposto por ID.
