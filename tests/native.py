import subprocess
import sys
from pathlib import Path

from typethon import driver

ROOT = Path(__file__).parent.parent
BENCHES = [p for p in sorted((ROOT / "bench").glob("*.py")) if p.name != "run.py"]
TIMEOUT = 60
GUARD = '\n\nif __name__ == "__main__":\n    main()\n'
PROGRAMS = [*sorted((ROOT / "tests" / "run").glob("*.py")), ROOT / "examples" / "hello.py", *BENCHES]


def run_native(code: str, workdir: Path, name: str = "prog", sanitize: bool = True) -> subprocess.CompletedProcess[str]:
    exe = workdir / (name if sanitize else f"{name}-release")
    driver.build(code, exe, sanitize=sanitize, count_allocs=sanitize)
    return subprocess.run([str(exe)], check=False, capture_output=True, text=True, timeout=TIMEOUT)


def run_cpython(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-"], input=code, check=False, capture_output=True, text=True, timeout=TIMEOUT
    )
