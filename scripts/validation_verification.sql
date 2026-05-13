-- Проверки валидации и верификации данных после выполнения ETL.
-- Запуск:
-- docker compose exec warehouse-postgres psql -U etl -d vk_warehouse -f /path/to/file
-- Если файл лежит на хосте, проще выполнить:
-- docker compose exec -T warehouse-postgres psql -U etl -d vk_warehouse < scripts/validation_verification.sql



\echo '1. Проверка отсутствия дублей по бизнес-ключу user_id + owner_id + post_id'
SELECT user_id, owner_id, post_id, COUNT(*) AS duplicates_count
FROM vk_posts
GROUP BY user_id, owner_id, post_id
HAVING COUNT(*) > 1;

\echo '2. Проверка обязательных полей'
SELECT COUNT(*) AS invalid_required_fields
FROM vk_posts
WHERE user_id IS NULL
   OR owner_id IS NULL
   OR post_id IS NULL;

\echo '3. Проверка неотрицательных счетчиков реакций'
SELECT COUNT(*) AS invalid_negative_counters
FROM vk_posts
WHERE likes_count < 0
   OR comments_count < 0
   OR reposts_count < 0
   OR views_count < 0;

\echo '4. Проверка соответствия post_id значению raw_json.id'
SELECT id, user_id, owner_id, post_id, raw_json ->> 'id' AS raw_id
FROM vk_posts
WHERE raw_json ? 'id'
  AND (raw_json ->> 'id') ~ '^[0-9]+$'
  AND (raw_json ->> 'id')::BIGINT <> post_id
LIMIT 20;

\echo '5. Проверка состояния инкрементальной загрузки по активным сообществам'
SELECT
    c.user_id,
    c.owner_id,
    c.is_active,
    s.last_seen_post_id,
    s.initial_load_completed,
    s.last_run_at
FROM vk_sources_vkcommunity c
LEFT JOIN vk_sources_vksyncstate s
  ON s.user_id = c.user_id
 AND s.community_id = c.id
ORDER BY c.user_id, c.owner_id;

\echo '6. Проверка, что посты загружены только из добавленных пользователем сообществ'
SELECT
    p.user_id,
    p.owner_id,
    COUNT(*) AS posts_without_configured_community
FROM vk_posts p
LEFT JOIN vk_sources_vkcommunity c
  ON c.user_id = p.user_id
 AND c.owner_id = p.owner_id
WHERE c.id IS NULL
GROUP BY p.user_id, p.owner_id;

\echo '7. Проверка соответствия last_seen_post_id максимальному post_id в хранилище'
WITH max_posts AS (
    SELECT
        user_id,
        owner_id,
        MAX(post_id) AS max_post_id,
        COUNT(*) AS posts_count
    FROM vk_posts
    GROUP BY user_id, owner_id
)
SELECT
    c.user_id,
    c.owner_id,
    s.last_seen_post_id,
    m.max_post_id,
    m.posts_count,
    s.initial_load_completed
FROM vk_sources_vkcommunity c
JOIN vk_sources_vksyncstate s
  ON s.user_id = c.user_id
 AND s.community_id = c.id
JOIN max_posts m
  ON m.user_id = c.user_id
 AND m.owner_id = c.owner_id
WHERE s.initial_load_completed = TRUE
  AND s.last_seen_post_id <> m.max_post_id;