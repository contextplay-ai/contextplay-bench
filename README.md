<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/lockup-reverse.svg">
    <img src="brand/lockup.svg" width="248" alt="ContextPlay">
  </picture>
</p>

# ContextPlay benchmarks

**How does a context release behave under load?** Measure collection, queueing and recovery while synthetic workflows run. Compare changes against a fixed source revision.

[Core](https://github.com/contextplay-ai/contextplay) · [Documentation](https://contextplay-ai.github.io/contextplay/docs/) · [Examples](https://github.com/contextplay-ai/contextplay-examples)

Run the [ContextPlay](https://github.com/contextplay-ai/contextplay/tree/9517f0076fe432a6136ee3d6f49df9649d8fa39e) synthetic load and recovery probes against one pinned core commit. This repository builds the core from that snapshot and invokes its existing drivers. The report keeps their raw measurements and records the source archive, locked dependencies and executable digests.

| Workload | What it exercises |
| --- | --- |
| `collector` | Open-loop metadata batches, concurrent registry reads and a staged promotion during overload. |
| `queue` | Worker scaling through warm-up, burst and steady admission, followed by receipt and charge reconciliation. |
| `placement` | Loss of the source processes, an operator-controlled handoff and recovery of an ambiguous capture receipt. |

## Continuous integration

The required check validates the archive reader and runs all three smoke probes against the pinned core with disposable PostgreSQL clusters. Runner timing varies. Use a dedicated machine for performance comparisons.

## Run locally

Use a macOS or Linux host as an unprivileged user. Install Python 3.11 or later, uv, Rust 1.89 or later with a C toolchain, Node.js 24 or later, and PostgreSQL 15 or later with `initdb`, `pg_ctl` and `psql` on `PATH`. Allow disk space for a clean build. Source and lockfile dependency retrieval may use the network. Each driver runs against private Unix sockets and loopback services, with disposable state and freshly generated fixture credentials.

```sh
python3 bench.py --check-source
python3 bench.py all --smoke --output /tmp/contextplay-smoke.json
python3 bench.py all --output /tmp/contextplay-run.json
```

If Python cannot verify the certificate for the download, configure its trusted CA bundle with `SSL_CERT_FILE` or use the verified local archive instructions below. Keep TLS verification enabled.

The smoke command uses shorter schedules and a debug build. The measured run uses release mode. Select a single workload to run it separately. Without `--output` the command writes JSON to stdout and progress to stderr. A failed build, driver assertion or provenance check exits with an error. Review the failure before attempting another measurement.

To use a separately verified source ZIP, supply its checksum from a trusted channel. The report records the archive checksum and identifies this source as operator supplied.

```sh
python3 bench.py collector --source-archive /path/to/contextplay.zip \
  --source-sha256 "$CORE_ARCHIVE_SHA256" --output /tmp/contextplay-collector.json
```

If the core repository is private, use an existing authorized checkout. This creates the ZIP from the reviewed commit with Git. The benchmark launcher receives only the local ZIP and its checksum.

```sh
CORE_SHA='9517f0076fe432a6136ee3d6f49df9649d8fa39e'
CORE_CHECKOUT=/path/to/contextplay
CORE_ARCHIVE=/tmp/contextplay-core.zip
git -C "$CORE_CHECKOUT" archive --format=zip --prefix=contextplay/ \
  --output="$CORE_ARCHIVE" "$CORE_SHA"
CORE_ARCHIVE_SHA256=$(shasum -a 256 "$CORE_ARCHIVE" | cut -d ' ' -f1)
python3 bench.py all --smoke --source-archive "$CORE_ARCHIVE" \
  --source-sha256 "$CORE_ARCHIVE_SHA256" --output /tmp/contextplay-private-smoke.json
```

See the [measurement notes](METHODOLOGY.md) for what the metrics include and how to compare runs.

## License

[Apache License 2.0](LICENSE) · [Notices](NOTICE)
