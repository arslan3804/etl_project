# ETL VK Project

Проект представляет собой ETL-конвейер для загрузки постов из VK-сообществ, обработки данных и сохранения результата в PostgreSQL. В состав проекта входят backend, frontend, Airflow, Kafka, Spark и PostgreSQL.

## Запуск проекта

Из корня проекта выполнить:

```bash
docker compose up -d --build
```

После запуска контейнеров выполнить миграции backend:

```bash
docker compose exec backend python manage.py makemigrations
docker compose exec backend python manage.py migrate
```

При необходимости создать администратора Django:

```bash
docker compose exec backend python manage.py createsuperuser
```

Проверить состояние контейнеров:

```bash
docker compose ps
```

После скачивания проекта создать локальный файл окружения на основе примера:

```bash
cp .env.example .env
```

## Основные URL

| Сервис | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8000/api |
| Django Admin | http://localhost:8000/admin |
| Airflow UI | http://localhost:8080 |
| Kafka UI | http://localhost:8081 |
| Spark Master UI | http://localhost:8082 |

## Доступ к Airflow

```text
Логин: admin
Пароль: admin
```

## Основной сценарий работы

1. Открыть frontend:

```text
http://localhost:5173
```

2. Зарегистрировать пользователя.

3. Войти в систему.

4. Сохранить VK-токен.

5. Добавить VK-сообщества.

6. Открыть Airflow UI:

```text
http://localhost:8080
```

7. Включить нужный DAG.

8. Запустить ETL через frontend или вручную через Airflow.

## Основные DAG

Ручной запуск ETL:

```text
vk_wall_sync_dag
```

Плановый запуск ETL:

```text
vk_wall_scheduled_sync_dag
```
