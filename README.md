# Credits & Generations

Мини-сервис: баланс кредитов и задачи генерации. FastAPI + PostgreSQL (SQLAlchemy 2).

## Запуск

```bash
docker compose up --build        # API на http://localhost:8000, документация: /docs
```

![Swagger](docs/Swagger.png)

## Тесты

Тесты идут против настоящего PostgreSQL (база `app_test`, создаётся автоматически):

```bash
docker compose --profile test run --rm tests
```

![Тесты](docs/tests.png)

Без Docker: поднять свой PostgreSQL и выполнить
`DATABASE_URL=postgresql+psycopg2://user:pass@localhost/app_test pytest -q`
(на SQLite тесты не стартуют намеренно).

## API

| Метод | Путь | Тело / параметры | Ответы |
|---|---|---|---|
| POST | `/topup` | `user_id`, `payment_id`, `amount` (>0) | 200, 409 (payment_id с другими данными), 422 |
| POST | `/generations` | `user_id` | 201, 402 |
| POST | `/generations/{id}/complete` | `ok: true/false` | 200, 404, 409 |
| GET | `/balance?user_id=...` | | 200: баланс и список операций |

```bash
curl -X POST localhost:8000/topup -H 'content-type: application/json' \
  -d '{"user_id":"u1","payment_id":"p1","amount":100}'
curl -X POST localhost:8000/generations -H 'content-type: application/json' -d '{"user_id":"u1"}'
curl -X POST localhost:8000/generations/1/complete -H 'content-type: application/json' -d '{"ok":false}'
curl 'localhost:8000/balance?user_id=u1'
```

Пример баланса после пополнения, списания и возврата при ошибке провайдера:

![Баланс](docs/balance.png)

## Как устроено

- Баланс хранится в `accounts`, история — в `operations` (`topup`, `charge`, `refund`, суммы со знаком).
- Списание: один атомарный `UPDATE ... WHERE balance >= 10 RETURNING`. Строку блокирует БД, баланс не уходит в минус; дополнительно стоит `CHECK (balance >= 0)`.
- Идемпотентность пополнения: `UNIQUE(payment_id)` + `INSERT ... ON CONFLICT DO NOTHING`.
- `complete`: строка задачи читается `SELECT ... FOR UPDATE`, статус меняется один раз; возврат один раз гарантирует и `UNIQUE(generation_id, kind)`.
- Таблицы создаются при старте (`create_all`); для продакшена вместо этого нужны миграции (Alembic).
