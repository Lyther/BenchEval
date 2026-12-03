CREATE OR REPLACE VIEW cost_latency AS
WITH distinct_launches AS (
    SELECT
        run_id,
        benchmark_id,
        slice_id,
        runtime_id,
        model_id,
        task_id,
        instance_id,
        primary_pass,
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
    benchmark_id,
    slice_id,
    runtime_id,
    model_id,
    task_id,
    instance_id,
    primary_pass,
    cost_usd,
    latency_sec,
    created_at,
    cost_metered
FROM distinct_launches
WHERE _launch_rn = 1;
