import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

from typethon import driver

HERE = Path(__file__).parent
OUT = HERE / "out"
BENCHES = [
    ("nbody", "steps", 5_000_000, 100),
    ("sort", "rounds", 50, 50),
    ("words", "n_words", 2_000_000, 20),
    ("scan", "n_lines", 2_000_000, 20),
]


def best(cmd: list[str], runs: int, timeout: float | None = None) -> tuple[float, str]:
    times, output = [], ""
    for _ in range(runs):
        start = time.perf_counter()
        output = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=timeout).stdout
        times.append(time.perf_counter() - start)
    return min(times), output


def sized(source: str, var: str, size: int) -> str:
    return re.sub(rf"{var} = \d+", f"{var} = {size}", source, count=1)


def startup() -> float:
    return best([sys.executable, "-c", "pass"], 5)[0]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    rows = []
    boot = startup()
    for name, var, size, scale in BENCHES:
        source = (HERE / f"{name}.py").read_text()
        small = size // scale
        driver.build(sized(source, var, size), OUT / f"{name}_tt")
        driver.build(sized(source, var, small), OUT / f"{name}_tt_small")
        (OUT / f"{name}_small.py").write_text(sized(source, var, small))
        rust = OUT / f"{name}.rs"
        rust.write_text(sized((HERE / f"{name}.rs").read_text(), var, size))
        subprocess.run(["rustc", "-O", "-o", str(OUT / f"{name}_rs"), str(rust)], check=True)
        tt, tt_out = best([str(OUT / f"{name}_tt")], args.runs)
        rs, rs_out = best([str(OUT / f"{name}_rs")], args.runs)
        _, tt_small_out = best([str(OUT / f"{name}_tt_small")], 1)
        py, py_out = best([sys.executable, str(OUT / f"{name}_small.py")], 1)
        if tt_out != rs_out or tt_small_out != py_out:
            print(f"{name}: outputs differ\n{tt_out}{rs_out}{tt_small_out}{py_out}", file=sys.stderr)
            return 1
        rows.append((f"{name} ({var}={size:,})", tt, rs, boot + (py - boot) * scale))
    print("| program | Typethon | Rust | CPython (estimated) | Typethon / Rust |")
    print("|---|---|---|---|---|")
    for label, tt, rs, py in rows:
        print(f"| {label} | {tt:.3f}s | {rs:.3f}s | {py:.1f}s | {tt / rs:.2f}x |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
