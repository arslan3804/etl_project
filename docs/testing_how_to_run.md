# Как выполнить тестирование проекта

## 1. Поднять проект

```bash

docker compose down -v

docker compose up -d --build

docker compose exec backend python manage.py makemigrations

docker compose exec backend python manage.py migrate

```

## 2. Backend unit/API tests

```bash

docker compose exec backend python manage.py test

```

## 3. ETL unit tests

Если запускаешь локально:

```bash

python -m venv .venv

source .venv/bin/activate

pip install -r requirements.txt pytest

python -m pytest tests/unit -q

```

Если запускаешь на Windows PowerShell:

```powershell

python -m venv .venv

.venv\Scripts\Activate.ps1

pip install -r requirements.txt pytest

python -m pytest tests/unit -q

```

## 4. Live regression smoke test

Backend должен быть запущен.

```bash

pip install requests pytest

python -m pytest tests/regression -q

```

## 5. SQL validation / verification

После хотя бы одного успешного ETL-запуска:

```bash

docker compose exec -T warehouse-postgres psql -U etl -d vk_warehouse < scripts/validation_verification.sql

```

## 6. Сбор метрик

```bash

docker compose exec -T warehouse-postgres psql -U etl -d vk_warehouse < scripts/collect_metrics.sql

```

## 7. Нагрузочное тестирование

```bash

cd load_tests

python -m venv .venv

source .venv/bin/activate

pip install -r requirements.txt

mkdir -p ../results

locust -f locustfile.py --host http://localhost:8000 --headless -u 20 -r 2 -t 3m --csv ../results/load_test_20users

```

Для Windows PowerShell:

```powershell

cd load_tests

python -m venv .venv

.venv\Scripts\Activate.ps1

pip install -r requirements.txt

mkdir ..\results

locust -f locustfile.py --host http://localhost:8000 --headless -u 20 -r 2 -t 3m --csv ..\results\load_test_20users

```

## 8. Нагрузочное тестирование с сохранением VK-токена

```bash

VK_TOKEN="твой_vk_токен" locust -f locustfile.py --host http://localhost:8000 --headless -u 20 -r 2 -t 3m --csv ../results/load_test_20users

```

## 9. Нагрузочное тестирование ручного запуска ETL

Использовать осторожно, только с 1–2 пользователями:

```bash

VK_TOKEN="твой_vk_токен" ENABLE_ETL_START=true locust -f locustfile.py --host http://localhost:8000 --headless -u 1 -r 1 -t 1m --csv ../results/load_test_etl_start

```
