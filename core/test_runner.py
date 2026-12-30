import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from core.security import sanitized_child_environment


@dataclass(frozen=True)
class TestRunResult:
    status: str
    summary: str
    details: str = ""


def _tail(output, max_chars: int = 1200) -> str:
    if isinstance(output, bytes):
        output = output.decode("utf-8", errors="replace")
    return (output or "").strip()[-max_chars:]


def run_workspace_tests(workspace_root: str, timeout_seconds: int = 120) -> TestRunResult:
    tests_dir = Path(workspace_root) / "tests"
    if not tests_dir.is_dir() or not any(tests_dir.rglob("test*.py")):
        return TestRunResult("skipped", "No tests/test*.py suite was found.")

    timeout = max(1, min(int(timeout_seconds), 600))
    try:
        process = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
            cwd=workspace_root,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=sanitized_child_environment(),
        )
    except subprocess.TimeoutExpired as exc:
        return TestRunResult(
            "timed_out",
            f"Tests timed out after {timeout} seconds.",
            _tail(exc.stdout) or _tail(exc.stderr),
        )
    except OSError as exc:
        return TestRunResult("failed", f"Could not start tests: {exc}")

    output = "\n".join(part for part in (process.stdout, process.stderr) if part)
    test_count = re.search(r"Ran (\d+) tests?", output)
    if test_count and int(test_count.group(1)) == 0:
        return TestRunResult("skipped", "Test discovery found no unittest cases.")
    if process.returncode == 0:
        count = ""
        if test_count:
            count = f" ({test_count.group(1)} {'test' if test_count.group(1) == '1' else 'tests'})"
        return TestRunResult("passed", f"Tests passed{count}.")
    return TestRunResult("failed", "The test suite failed.", _tail(output))
