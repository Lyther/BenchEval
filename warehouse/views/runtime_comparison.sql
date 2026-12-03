CREATE OR REPLACE VIEW runtime_comparison AS
WITH distinct_launches AS (
    SELECT
        benchmark_id,
        slice_id,
        adapter_id,
        runtime_id,
        model_id,
        run_id,
        primary_pass,
        partial_score,
        cost_usd,
        latency_sec,
        ROW_NUMBER() OVER (
            PARTITION BY launch_key
            ORDER BY created_at, run_id, task_id
        ) AS _launch_rn
    FROM attempts
    WHERE benchmark_id IS NOT NULL
        AND runtime_id IS NOT NULL
)
SELECT
    benchmark_id,
    slice_id,
    adapter_id,
    runtime_id,
    model_id,
    run_id,
    COUNT(*) AS attempt_count,
    SUM(CASE WHEN primary_pass THEN 1 ELSE 0 END) AS pass_count,
    AVG(partial_score) AS mean_partial_score,
    SUM(cost_usd) AS total_cost_usd,
    SUM(latency_sec) AS total_latency_sec,
    SUM(CASE WHEN cost_usd IS NOT NULL THEN 1 ELSE 0 END) AS cost_metered_count,
    SUM(CASE WHEN cost_usd IS NULL THEN 1 ELSE 0 END) AS cost_unmetered_count
FROM distinct_launches
WHERE _launch_rn = 1
GROUP BY benchmark_id, slice_id, adapter_id, runtime_id, model_id, run_id;
