# Measurement methodology

## Workload boundaries

- **Collector.** Compare scheduled, offered, skipped, accepted and busy requests within each load phase. Compare same-tenant and quiet-tenant read latency independently. Report accepted throughput alongside p95 and p99 latency and sample counts. Startup and drain time differ from steady-phase timings.
- **Queue.** Compare first-claim waits from durable admission and claim timestamps. Interpret the burst alongside the deliberate project-row barrier. Read the completed throughput, observed lease counts and worker pool samples separately. The probe checks completed job and receipt counts and exact admission replay.
- **Placement.** Compare source loss to the first verified resolution and retain the configured frozen hold in the measurement. Compare the moving and unmoved tenants separately. The relay witnesses one committed capture before warm traffic and holds its reply through source loss. The driver verifies the recovered release before switching moving-tenant traffic, then checks that retry returns the committed receipt. Both cells share one database and object volume.

## Comparing runs

Run on an otherwise idle machine. Use the same core commit, Cargo profile, compiler, PostgreSQL and Node versions, and workload options for each comparison. Retain the full report and record host and filesystem details separately. Repeat measured runs with fresh data. Report the range across repetitions instead of selecting the fastest result.

Each driver starts independent state, and the launcher runs them sequentially. Source download, dependency setup and build complete before the drivers start. Collector phases retain earlier phase data within each measurement. Process resource samples can miss short peaks, and their coverage excludes other processes unless the driver reports them explicitly.

The fixtures use synthetic input and local services. Publish actual measured samples and observations with their provenance. Production capacity, high availability and service objectives require representative load, deployment topology and a separate qualification run.

For underlying probe details, see the companion handbook guides for the [collector](https://github.com/contextplay-ai/contextplay-docs/blob/e0a90734a911beb3f30c5458f1b250149c99cfff/collector-load.md), [worker queue](https://github.com/contextplay-ai/contextplay-docs/blob/e0a90734a911beb3f30c5458f1b250149c99cfff/autoscaling-tests.md) and [placement](https://github.com/contextplay-ai/contextplay-docs/blob/e0a90734a911beb3f30c5458f1b250149c99cfff/placement-load.md).

## Verify the archive reader

Run `python3 -m unittest discover` to check the pinned revision, required benchmark files and rejection of incomplete snapshots and generated state. The tests use temporary synthetic archives and need no database.
