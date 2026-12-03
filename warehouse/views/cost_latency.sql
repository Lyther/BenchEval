CREATE OR REPLACE VIEW cost_latency AS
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
    a.run_id,
    a.benchmark_id,
    a.slice_id,
    a.runtime_id,
    a.model_id,
    a.task_id,
    a.instance_id,
    a.primary_pass,
    a.cost_usd,
    a.latency_sec,
    a.created_at,
    a.cost_metered
FROM unique_attempts AS a
INNER JOIN unconflicted_keys AS u
    ON a.launch_key = u.launch_key;
