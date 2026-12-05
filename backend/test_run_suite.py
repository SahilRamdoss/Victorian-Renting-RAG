from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_TEST_ENV: dict[str, str] = {
    "OPENAI_API_KEY": "test-openai-api-key",
    "DATABASE_URL": "sqlite:///:memory:",
    "LANGCHAIN_TRACING_V2": "false",
    "LANGSMITH_TRACING": "false",
    "LANGCHAIN_TRACING": "false",
    "LANGSMITH_TRACING_V2": "false",
}


@dataclass
class FileTestResult:
    file: str
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    xfailed: int = 0
    xpassed: int = 0
    duration_sec: float = 0.0
    exit_code: int = 0
    stdout: str = ""
    stderr: str = ""

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.skipped + self.errors + self.xfailed + self.xpassed

    @property
    def status(self) -> str:
        if self.exit_code == 0 and self.failed == 0 and self.errors == 0:
            return "PASSED"
        return "FAILED"


SUMMARY_TOKEN_RE = re.compile(
    r"\b(\d+)\s+(passed|failed|skipped|error|errors|xfailed|xpassed)\b",
    re.IGNORECASE,
)
DURATION_RE = re.compile(r"\bin\s+([\d.]+)s\b", re.IGNORECASE)


def build_test_env(extra_env: dict[str, str] | None = None) -> dict[str, str]:
    """Build environment for pytest using safe test defaults without overriding explicit env vars."""
    env = dict(os.environ)
    for key, value in DEFAULT_TEST_ENV.items():
        env.setdefault(key, value)
    if extra_env:
        env.update(extra_env)
    return env


def parse_pytest_summary(output: str) -> dict[str, int]:
    """Extract counts from pytest's final summary line(s)."""
    counts = {
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "errors": 0,
        "xfailed": 0,
        "xpassed": 0,
    }
    for line in reversed(output.splitlines()):
        matches = SUMMARY_TOKEN_RE.findall(line)
        if matches:
            for count_str, label in matches:
                key = label.lower()
                if key == "error":
                    key = "errors"
                counts[key] += int(count_str)
            break
    return counts


def parse_pytest_duration(output: str) -> float | None:
    for line in reversed(output.splitlines()):
        match = DURATION_RE.search(line)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                return None
    return None


def extract_failure_sections(stdout: str) -> str:
    """Extract pytest's FAILURES, ERRORS, and short test summary sections so failures stay readable."""
    lines = stdout.splitlines()
    captured: list[str] = []
    keep = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith(("=== FAILURES ===", "=== ERRORS ===", "=== short test summary info ===")):
            keep = True
            if captured:
                captured.append("")
            captured.append(line)
            continue

        if keep and stripped.startswith("===") and stripped.endswith("==="):
            # Another top-level pytest banner (e.g., warnings or final summary)
            if any(token in stripped for token in ("passed", "failed", "error", "skipped")):
                captured.append(line)
                keep = False
                continue
            keep = False
            continue

        if keep:
            captured.append(line)

    return "\n".join(captured).strip()


def discover_test_files(tests_dir: Path, pattern: str = "test_*.py") -> list[Path]:
    if not tests_dir.exists():
        raise FileNotFoundError(f"Tests directory not found: {tests_dir}")
    self_path = Path(__file__).resolve()
    return sorted(
        p
        for p in tests_dir.glob(pattern)
        if p.is_file() and p.resolve() != self_path
    )


def run_single_test_file(
    backend_dir: Path,
    test_file: Path,
    extra_pytest_args: list[str],
    env: dict[str, str],
) -> FileTestResult:
    rel_path = test_file.relative_to(backend_dir).as_posix()
    cmd = [sys.executable, "-m", "pytest", str(test_file), "-v", "--tb=short", *extra_pytest_args]

    start = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
    )
    elapsed = time.perf_counter() - start

    combined_output = f"{proc.stdout}\n{proc.stderr}".strip()
    counts = parse_pytest_summary(combined_output)
    reported_duration = parse_pytest_duration(combined_output)

    return FileTestResult(
        file=rel_path,
        passed=counts["passed"],
        failed=counts["failed"],
        skipped=counts["skipped"],
        errors=counts["errors"],
        xfailed=counts["xfailed"],
        xpassed=counts["xpassed"],
        duration_sec=reported_duration if reported_duration is not None else round(elapsed, 3),
        exit_code=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
    )


def print_report(results: list[FileTestResult], show_all_output: bool = False) -> None:
    print("\n" + "=" * 84)
    print("TEST SUITE EXECUTION SUMMARY")
    print("=" * 84)
    header = f"{'Test File':<32} {'Status':<8} {'Passed':>6} {'Failed':>6} {'Skip':>5} {'Err':>4} {'Time(s)':>8}"
    print(header)
    print("-" * 84)

    totals = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0, "duration": 0.0}
    for r in results:
        totals["passed"] += r.passed
        totals["failed"] += r.failed
        totals["skipped"] += r.skipped
        totals["errors"] += r.errors
        totals["duration"] += r.duration_sec

        print(
            f"{r.file:<32} {r.status:<8} {r.passed:>6} {r.failed:>6} "
            f"{r.skipped:>5} {r.errors:>4} {r.duration_sec:>8.2f}"
        )

    print("-" * 84)
    overall_status = (
        "PASSED"
        if (totals["failed"] == 0 and totals["errors"] == 0 and all(r.exit_code == 0 for r in results))
        else "FAILED"
    )
    print(
        f"{'TOTAL':<32} {overall_status:<8} {totals['passed']:>6} {totals['failed']:>6} "
        f"{totals['skipped']:>5} {totals['errors']:>4} {totals['duration']:>8.2f}"
    )
    print("=" * 84)

    for r in results:
        if r.status != "PASSED":
            print(f"\n--- Failure / Error Details for {r.file} (exit code: {r.exit_code}) ---")
            details = extract_failure_sections(r.stdout)
            if details:
                print(details)
            elif r.stdout.strip():
                print(r.stdout.strip())
            if r.stderr.strip():
                print("[STDERR]")
                print(r.stderr.strip())
        elif show_all_output:
            print(f"\n--- Full Output for {r.file} (exit code: {r.exit_code}) ---")
            if r.stdout.strip():
                print(r.stdout.strip())
            if r.stderr.strip():
                print("[STDERR]")
                print(r.stderr.strip())


def parse_env_overrides(raw_items: list[str]) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for item in raw_items:
        if "=" not in item:
            raise ValueError(f"Invalid --env entry {item!r}; expected KEY=VALUE.")
        key, val = item.split("=", 1)
        overrides[key] = val
    return overrides


def main() -> int:
    parser = argparse.ArgumentParser(description="Run each pytest file individually and report results.")
    parser.add_argument(
        "--backend-dir",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Path to the backend directory (defaults to script's directory).",
    )
    parser.add_argument(
        "--tests-dir",
        type=Path,
        default=None,
        help="Path to the tests directory (defaults to <backend-dir>/tests).",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to write structured test results as JSON.",
    )
    parser.add_argument(
        "--env",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Set or override an environment variable for pytest (can be repeated).",
    )
    parser.add_argument(
        "--all-output",
        action="store_true",
        help="Print full pytest output for passing files as well as failing ones.",
    )
    parser.add_argument(
        "pytest_args",
        nargs=argparse.REMAINDER,
        help="Additional arguments forwarded to pytest (e.g. -k cache --maxfail=1).",
    )

    args = parser.parse_args()
    backend_dir = args.backend_dir.resolve()
    tests_dir = (args.tests_dir or (backend_dir / "tests")).resolve()
    forwarded_args = args.pytest_args[1:] if args.pytest_args and args.pytest_args[0] == "--" else args.pytest_args

    try:
        env_overrides = parse_env_overrides(args.env)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    test_files = discover_test_files(tests_dir)
    if not test_files:
        print(f"No test files found in {tests_dir}", file=sys.stderr)
        return 1

    env = build_test_env(env_overrides)

    print(f"Discovered {len(test_files)} test file(s) in {tests_dir}:")
    for tf in test_files:
        print(f"  - {tf.relative_to(backend_dir).as_posix()}")

    results = [run_single_test_file(backend_dir, tf, forwarded_args, env) for tf in test_files]
    print_report(results, show_all_output=args.all_output)

    if args.json_out:
        payload = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "backend_dir": str(backend_dir),
            "tests_dir": str(tests_dir),
            "overall_passed": all(r.status == "PASSED" for r in results),
            "files": [
                {
                    **asdict(r),
                    "total": r.total,
                    "status": r.status,
                }
                for r in results
            ],
        }
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nSaved JSON report to: {args.json_out}")

    return 0 if all(r.status == "PASSED" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())