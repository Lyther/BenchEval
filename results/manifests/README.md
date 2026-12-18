# `results/manifests/` — Local Run Registry (gitignored)

Machine-local append-only ledger (`runs.jsonl`) tracking live runs on this host. Slice definitions live in committed `config/slices/*.yaml`; rows bind slices by `slice_id`.

## Contract

- Each line is a `live_run_v1` record (`run_id`, timestamp, host, benchmark/slice/runtime/model axes, artifact paths, status, non-secret notes).
- `append_live_run` uses an adjacent mode-0600 `fcntl.flock` lock and enforces immutable `run_id`/`model_id`, fill-once optional axes, monotonic timestamps, and legal status transitions.
- `bencheval evidence list --current` projects the last valid event per `run_id` without modifying raw rows.
- `bencheval evidence register --status passed` requires exact planned-population and plan-axis qualification (`live_proof.qualify_passed_registration_evidence`); a qualified `passed` row anchors Tier 1 live proof ([production-readiness.md](../../docs/context/production-readiness.md)).

## Gitignore and sharing

`.gitignore` ignores everything here except this README (`results/manifests/*` and `!results/manifests/README.md`). Live manifests contain machine-local paths and private run pointers. For portable internal evidence, export a `private_proof_v1` bundle (`bencheval proof export`); for external sharing, use `bencheval export-run --redaction public` (see [dev-box-pilot.md](../../docs/ops/dev-box-pilot.md)).
