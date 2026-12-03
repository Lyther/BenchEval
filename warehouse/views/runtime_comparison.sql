CREATE OR REPLACE VIEW runtime_comparison AS
WITH unique_attempts AS (
    SELECT DISTINCT *
    FROM attempts
),
unconflicted_keys AS (
    SELECT launch_key
    FROM unique_attempts
    GROUP BY launch_key
    HAVING COUNT(*) = 1
)
SELECT
    a.benchmark_id,
    a.slice_id,
    a.adapter_id,
    a.runtime_id,
    a.model_id,
    a.run_id,
    COUNT(*) AS attempt_count,
    SUM(CASE WHEN a.primary_pass THEN 1 ELSE 0 END) AS pass_count,
    AVG(a.partial_score) AS mean_partial_score,
    SUM(a.cost_usd) AS total_cost_usd,
    SUM(a.latency_sec) AS total_latency_sec,
    SUM(CASE WHEN a.cost_usd IS NOT NULL THEN 1 ELSE 0 END) AS cost_metered_count,
    SUM(CASE WHEN a.cost_usd IS NULL THEN 1 ELSE 0 END) AS cost_unmetered_count
FROM unique_attempts AS a
INNER JOIN unconflicted_keys AS u
    ON a.launch_key = u.launch_key
WHERE a.benchmark_id IS NOT NULL
    AND a.runtime_id IS NOT NULL
GROUP BY a.benchmark_id, a.slice_id, a.adapter_id, a.runtime_id, a.model_id, a.run_id;
