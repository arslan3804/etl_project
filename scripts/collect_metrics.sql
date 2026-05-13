-- Сбор метрик для раздела тестирования и оценки технических характеристик.
-- Запуск:
-- docker compose exec -T warehouse-postgres psql -U etl -d vk_warehouse < scripts/collect_metrics.sql

\echo 'Метрика 1. Общее количество постов в хранилище'
SELECT COUNT(*) AS total_posts FROM vk_posts;

\echo 'Метрика 2. Распределение постов по пользователям и сообществам'
SELECT user_id, owner_id, COUNT(*) AS posts_count
FROM vk_posts
GROUP BY user_id, owner_id
ORDER BY user_id, owner_id;

\echo 'Метрика 3. История ETL-запусков и длительность'
SELECT
    id,
    user_id,
    run_type,
    status,
    total_posts,
    started_at,
    finished_at,
    ROUND(EXTRACT(EPOCH FROM (finished_at - started_at))::NUMERIC, 2) AS duration_seconds
FROM pipeline_etlrun
ORDER BY id DESC
LIMIT 30;

\echo 'Метрика 4. Средняя длительность успешных запусков по типу запуска'
SELECT
    run_type,
    COUNT(*) AS runs_count,
    ROUND(AVG(EXTRACT(EPOCH FROM (finished_at - started_at)))::NUMERIC, 2) AS avg_duration_seconds,
    ROUND(MIN(EXTRACT(EPOCH FROM (finished_at - started_at)))::NUMERIC, 2) AS min_duration_seconds,
    ROUND(MAX(EXTRACT(EPOCH FROM (finished_at - started_at)))::NUMERIC, 2) AS max_duration_seconds
FROM pipeline_etlrun
WHERE status = 'success'
  AND started_at IS NOT NULL
  AND finished_at IS NOT NULL
GROUP BY run_type
ORDER BY run_type;

\echo 'Метрика 5. Количество запусков по статусам'
SELECT status, run_type, COUNT(*) AS runs_count
FROM pipeline_etlrun
GROUP BY status, run_type
ORDER BY status, run_type;

\echo 'Метрика 6. Размер таблицы постов'
SELECT pg_size_pretty(pg_total_relation_size('vk_posts')) AS vk_posts_total_size;
