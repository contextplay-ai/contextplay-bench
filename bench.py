#!/usr/bin/env python3
"""Run ContextPlay's synthetic PostgreSQL probes from a pinned source snapshot."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import file_digest
import json
import logging
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

CORE_SHA = "9517f0076fe432a6136ee3d6f49df9649d8fa39e"
CORE_ARCHIVE = "https://codeload.github.com/contextplay-ai/contextplay/zip"
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
LOG = logging.getLogger(__name__)
DRIVERS = {
    "collector": "tests/collector-load.mjs",
    "queue": "tests/autoscaling-load.mjs",
    "placement": "tests/placement-load.mjs",
}
SMOKE_ARGS = {
    "collector": ["--phase-seconds", "2"],
    "queue": ["--tenants", "4", "--steady-waves", "3"],
    "placement": ["--warm-ms", "500", "--freeze-ms", "400", "--post-ms", "500"],
}
ENV_KEYS = (
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "TMPDIR", "CARGO_HOME",
    "RUSTUP_HOME", "RUSTUP_TOOLCHAIN", "UV_CACHE_DIR", "UV_PYTHON", "SSL_CERT_FILE", "SSL_CERT_DIR",
)


def digest(path: Path) -> str:
    """Return the SHA-256 of a file without loading it into memory."""
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def download(archive: Path) -> None:
    """Fetch the immutable GitHub archive for the reviewed commit."""
    if not re.fullmatch(r"[0-9a-f]{40}", CORE_SHA):
        raise ValueError("The benchmark repository does not yet pin a core commit")
    with urlopen(f"{CORE_ARCHIVE}/{CORE_SHA}", timeout=30) as response:
        with archive.open("wb") as target:
            size = 0
            while chunk := response.read(128 * 1024):
                size += len(chunk)
                if size > MAX_ARCHIVE_BYTES:
                    raise ValueError("Core source archive exceeds size limit")
                target.write(chunk)


def extract(archive: Path, destination: Path) -> Path:
    """Extract a bounded source ZIP without following archive links."""
    with ZipFile(archive) as zipped:
        files = zipped.infolist()
        if sum(item.file_size for item in files) > MAX_ARCHIVE_BYTES:
            raise ValueError("Expanded core source exceeds size limit")
        seen = set()
        roots = set()
        for item in files:
            path = PurePosixPath(item.filename)
            if (
                path.is_absolute() or not path.parts or ".." in path.parts or "\\" in item.filename
                or path in seen or (len(path.parts) < 2 and not item.is_dir())
            ):
                raise ValueError("Unsafe or duplicate path in source ZIP")
            mode = stat.S_IFMT(item.external_attr >> 16)
            if mode not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise ValueError("Source ZIP contains a non-regular entry")
            root, *rest = path.parts
            if root.startswith(".") or (rest and rest[0] in {".git", ".venv", "target", "output"}):
                raise ValueError("Source ZIP contains generated state")
            roots.add(root)
            seen.add(path)
            out = destination.joinpath(*path.parts)
            if item.is_dir():
                out.mkdir(parents=True, exist_ok=True)
            else:
                out.parent.mkdir(parents=True, exist_ok=True)
                with zipped.open(item) as source, out.open("xb") as target:
                    shutil.copyfileobj(source, target)
    if len(roots) != 1:
        raise ValueError("Expected one core source directory")
    root = destination / roots.pop()
    required = ["Cargo.toml", "Cargo.lock", "pyproject.toml", "uv.lock", *DRIVERS.values()]
    if not all((root / name).is_file() for name in required):
        raise ValueError("Core source snapshot is missing a required file")
    return root


def run(
    command: list[str], root: Path, env: dict[str, str], *, capture: bool = False,
) -> str:
    """Run one local tool, using stderr for progress and stdout for benchmark data."""
    LOG.info("%s", " ".join(command))
    result = subprocess.run(
        command, cwd=root, env=env, check=True, text=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if capture else sys.stderr,
    )
    return result.stdout or ""


def main() -> None:
    """Verify source provenance, build once and run the requested probes in order."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workload", nargs="?", default="all", choices=["all", *DRIVERS])
    parser.add_argument("--smoke", action="store_true", help="Use a shorter debug schedule")
    parser.add_argument("--check-source", action="store_true", help="Verify source without building or running probes")
    parser.add_argument("--source-archive", type=Path, help="Use an operator-reviewed source ZIP")
    parser.add_argument("--source-sha256", help="Independently obtained SHA-256 for --source-archive")
    parser.add_argument("--output", type=Path, help="Write JSON to a new file instead of stdout")
    args = parser.parse_args()
    if bool(args.source_archive) != bool(args.source_sha256):
        parser.error("--source-archive and --source-sha256 must be supplied together")
    if args.source_sha256 and not re.fullmatch(r"[0-9a-f]{64}", args.source_sha256):
        parser.error("--source-sha256 must be a lowercase SHA-256 digest")
    if args.output and (args.output.exists() or args.output.is_symlink()):
        parser.error("--output must be a new file")
    if args.output and not args.output.parent.is_dir():
        # Fail before the build and probes rather than discarding their results.
        parser.error("--output must be in an existing directory")
    report: dict[str, object] = {"format": 1, "collected_at": datetime.now(timezone.utc).isoformat()}
    with TemporaryDirectory(prefix="contextplay-bench-") as directory:
        work = Path(directory)
        archive = work / "core.zip"
        if args.source_archive:
            with args.source_archive.open("rb") as source, archive.open("wb") as target:
                target.write(source.read(MAX_ARCHIVE_BYTES + 1))
            if archive.stat().st_size > MAX_ARCHIVE_BYTES or digest(archive) != args.source_sha256:
                raise ValueError("Core source archive exceeds size limit or does not match its pinned SHA-256")
            report["source"] = {"origin": "operator-verified-archive", "sha256": digest(archive)}
        else:
            download(archive)
            report["source"] = {"origin": "github-commit-archive", "revision": CORE_SHA, "sha256": digest(archive)}
        root = extract(archive, work)
        report["cargo_lock_sha256"] = digest(root / "Cargo.lock")
        report["uv_lock_sha256"] = digest(root / "uv.lock")
        if not args.check_source:
            if os.geteuid() == 0:
                raise ValueError("Run as an unprivileged user so initdb can start its disposable cluster")
            env = {key: os.environ[key] for key in ENV_KEYS if key in os.environ}
            missing = [tool for tool in ("cargo", "rustc", "uv", "node", "initdb", "pg_ctl", "psql", "ps")
                       if not shutil.which(tool, path=env.get("PATH"))]
            if missing:
                raise ValueError(f"Missing tools on PATH: {', '.join(missing)}")
            env.update({"LANGSMITH_TRACING": "false", "LANGCHAIN_TRACING_V2": "false"})
            run(["uv", "sync", "--locked", "--no-dev", "--extra", "worker"], root, env)
            profile = "debug" if args.smoke else "release"
            build = ["cargo", "build", "--locked", "--bin", "contextplay"]
            binary = root / "target" / profile / "contextplay"
            if not args.smoke:
                build.append("--release")
            run(build, root, env)
            binary_hash = digest(binary)
            report.update({
                "profile": profile,
                "smoke": args.smoke,
                "binary_sha256": binary_hash,
                "rustc": run(["rustc", "--version"], root, env, capture=True).strip(),
                "uv": run(["uv", "--version"], root, env, capture=True).strip(),
                "worker_python": run([".venv/bin/python", "--version"], root, env, capture=True).strip(),
            })
            results = {}
            workloads = DRIVERS if args.workload == "all" else (args.workload,)
            for workload in workloads:
                driver = DRIVERS[workload]
                command = ["node", driver]
                if args.smoke:
                    command.extend(SMOKE_ARGS[workload])
                else:
                    command.append("--release")
                if workload == "collector":
                    command.extend(["--expected-binary-sha256", binary_hash])
                result = json.loads(run(command, root, env, capture=True))
                if not isinstance(result, dict):
                    raise ValueError(f"{workload} driver did not return a JSON object")
                identity = result.get("digests", {}) if workload == "collector" else result.get("executable", {})
                field = "binary_sha256" if workload == "collector" else "sha256"
                if identity.get(field) != binary_hash:
                    raise ValueError(f"{workload} driver reported an unexpected executable")
                results[workload] = result
            report["workloads"] = results
    encoded = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(encoded)
    else:
        sys.stdout.write(encoded)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        main()
    except (BadZipFile, OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Benchmark refused: {error}") from error
