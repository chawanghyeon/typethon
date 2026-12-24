import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from typethon import driver

HERE = Path(__file__).parent
OUT = HERE / "out"
RUST = HERE / "rust"
README = HERE.parent / "README.md"
ROW = re.compile(r"^\| (\w+) \(.*\| ([\d.]+)x \|$", re.MULTILINE)
TABLE = "| program | Typethon | Rust | CPython (estimated) | Typethon / Rust |\n|---|---|---|---|---|\n"
WORSE = 1.15
BENCHES = [
    ("nbody", "steps", 5_000_000, 100),
    ("sort", "rounds", 50, 50),
    ("words", "n_words", 2_000_000, 20),
    ("scan", "n_lines", 2_000_000, 20),
    ("sort_key", "n_items", 600_000, 10),
    ("sort_records", "n_people", 600_000, 10),
    ("dict_text", "n_keys", 600_000, 10),
    ("dict_ints", "n_values", 4_000_000, 20),
    ("set_ops", "n_ids", 1_000_000, 10),
    ("objects", "n_accounts", 3_000_000, 100),
    ("text_methods", "n_lines", 600_000, 20),
    ("matrix", "n_rounds", 5_000, 100),
    ("format_numbers", "n_lines", 800_000, 20),
    ("concat", "n_words", 4_000_000, 20),
    ("split_join", "n_rows", 800_000, 20),
    ("json_read", "n_orders", 100_000, 10),
    ("json_typed", "n_players", 300_000, 10),
    ("json_write", "n_rows", 500_000, 10),
    ("regex_find", "n_lines", 400_000, 20),
    ("regex_sub", "n_records", 500_000, 20),
    ("file_read", "n_lines", 1_500_000, 10),
    ("closures", "n_values", 4_000_000, 50),
    ("generators", "n_items", 9_000_000, 50),
    ("async_tasks", "n_tasks", 510_000, 51),
    ("datetimes", "n_stamps", 900_000, 50),
    ("decimals", "n_lines", 1_000_000, 20),
    ("graph", "n_nodes", 300_000, 10),
    ("bytes_scan", "n_records", 1_500_000, 50),
    ("tree", "n_keys", 400_000, 10),
    ("tokenizer", "n_lines", 450_000, 100),
]


@dataclass(frozen=True)
class Row:
    name: str
    label: str
    typethon: float
    rust: float
    python: float

    @property
    def ratio(self) -> float:
        return self.typethon / self.rust

    def line(self) -> str:
        times = f"{self.typethon:.3f}s | {self.rust:.3f}s | {self.python:.1f}s"
        return f"| {self.name} ({self.label}) | {times} | {self.ratio:.2f}x |"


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


def cargo(project: Path, names: list[str], target: Path) -> dict[str, Path]:
    picked = [part for name in names for part in ("--bin", name)]
    env = {**os.environ, "CARGO_TARGET_DIR": str(target)}
    subprocess.run(["cargo", "build", "--release", "--quiet", "--locked", *picked], cwd=project, env=env, check=True)
    return {name: target / "release" / name for name in names}


def rust_programs(chosen: list[tuple[str, str, int, int]]) -> dict[str, Path]:
    project = OUT / "rust"
    shutil.copytree(RUST, project, dirs_exist_ok=True)
    for name, var, size, _ in chosen:
        source = project / "src" / "bin" / f"{name}.rs"
        source.write_text(sized(source.read_text(), var, size))
    return cargo(project, [name for name, *_ in chosen], OUT / "target")


def measured(bench: tuple[str, str, int, int], rust: Path, runs: int, boot: float) -> Row:
    name, var, size, scale = bench
    source, small = (HERE / f"{name}.py").read_text(), size // scale
    full, less = OUT / f"{name}_tt", OUT / f"{name}_tt_small"
    driver.build(sized(source, var, size), full)
    driver.build(sized(source, var, small), less)
    (OUT / f"{name}_small.py").write_text(sized(source, var, small))
    pairs = [(best([str(full)], 1), best([str(rust)], 1)) for _ in range(runs)]
    (tt, tt_out), (rs, rs_out) = min(p[0] for p in pairs), min(p[1] for p in pairs)
    _, small_out = best([str(less)], 1)
    py, py_out = best([sys.executable, str(OUT / f"{name}_small.py")], 1)
    if tt_out != rs_out or small_out != py_out:
        raise SystemExit(f"{name}: outputs differ\n{tt_out}{rs_out}{small_out}{py_out}")
    return Row(name, f"{var}={size:,}", tt, rs, boot + (py - boot) * scale)


def worse(rows: list[Row], text: str) -> list[str]:
    known = {name: float(ratio) for name, ratio in ROW.findall(text)}
    return [
        f"{row.name}: {row.ratio:.2f}x of the time of Rust, {known[row.name]:.2f}x in README.md"
        for row in rows
        if row.name in known and row.ratio > known[row.name] * WORSE
    ]


def written(rows: list[Row], text: str) -> str:
    before, after = text.split(TABLE)
    lines = {m.group(1): m.group(0) for m in ROW.finditer(after)} | {row.name: row.line() for row in rows}
    rest = after[after.index("\n\n") :]
    return before + TABLE + "\n".join(lines[name] for name, *_ in BENCHES if name in lines) + rest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    chosen = [b for b in BENCHES if b[0] in args.names or not args.names]
    rust, boot = rust_programs(chosen), startup()
    print(TABLE, end="")
    rows = []
    for bench in chosen:
        rows.append(measured(bench, rust[bench[0]], args.runs, boot))
        print(rows[-1].line(), flush=True)
    text = README.read_text()
    if args.write:
        README.write_text(written(rows, text))
        return 0
    slower = worse(rows, text)
    print("\n".join(slower), file=sys.stderr)
    return 1 if slower else 0


if __name__ == "__main__":
    sys.exit(main())
