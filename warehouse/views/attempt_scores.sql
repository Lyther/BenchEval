CREATE OR REPLACE VIEW attempt_scores AS
WITH distinct_launches AS (
    SELECT
        run_id,
        task_id,
        task_version,
        model_id,
        backend,
        execution_profile,
        primary_pass,
        partial_score,
        cost_usd,
        latency_sec,
        created_at,
        cost_metered,
        ROW_NUMBER() OVER (
            PARTITION BY launch_key
            ORDER BY created_at, run_id, task_id
        ) AS _launch_rn
    FROM attempts
)
SELECT
    run_id,
    task_id,
    task_version,
    model_id,
    backend,
    execution_profile,
    primary_pass,
    partial_score,
    cost_usd,
    latency_sec,
    created_at,
    cost_metered
FROM distinct_launches
WHERE _launch_rn = 1;
