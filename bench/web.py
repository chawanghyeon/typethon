import argparse
import json
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from importlib import metadata
from importlib.util import find_spec
from pathlib import Path

from typethon import driver

HERE = Path(__file__).parent
OUT = HERE / "out"
HOST = "127.0.0.1"
READY_SECONDS = 120
STOP_SECONDS = 30
CONNECTIONS_MAX = 256


@dataclass(frozen=True)
class Options:
    seconds: float
    warmup: float
    connections: int


@dataclass(frozen=True)
class Scenario:
    name: str
    method: str
    path: str
    body: bytes | None
    status: int


@dataclass(frozen=True)
class Result:
    requests: int
    errors: int
    elapsed: float
    p50: float
    p90: float
    p99: float
    worst: float

    @property
    def rate(self) -> float:
        return self.requests / self.elapsed if self.elapsed > 0 else 0.0


@dataclass(frozen=True)
class Target:
    label: str
    built: float
    command: list[str]
    port: int


@dataclass(frozen=True)
class Measured:
    target: Target
    started: float
    idle_kb: int
    after_kb: int
    results: list[Result]


def scenario(item: dict[str, object]) -> Scenario:
    body = json.dumps(item["json"], separators=(",", ":")).encode() if "json" in item else None
    status = int(str(item.get("status", 200)))
    return Scenario(str(item["name"]), str(item.get("method", "GET")), str(item["path"]), body, status)


def scenarios(program: Path) -> list[Scenario]:
    return [scenario(item) for item in json.loads(program.with_suffix(".bench.json").read_text())]


def raw_request(plan: Scenario, port: int) -> bytes:
    head = [f"{plan.method} {plan.path} HTTP/1.1", f"host: {HOST}:{port}", "accept: */*"]
    if plan.body is not None:
        head += ["content-type: application/json", f"content-length: {len(plan.body)}"]
    return ("\r\n".join(head) + "\r\n\r\n").encode() + (plan.body or b"")


def build_client() -> Path:
    OUT.mkdir(exist_ok=True)
    exe = OUT / "web_load"
    source = HERE / "web" / "load.c"
    flags = ["-std=gnu11", "-O2", "-Wall", "-Wextra"]
    subprocess.run([*driver.c_compiler(), *flags, str(source), "-o", str(exe)], check=True)
    return exe


def load(client: Path, target: Target, plan: Scenario, options: Options) -> Result:
    request = OUT / "web_request.bin"
    request.write_bytes(raw_request(plan, target.port))
    seconds, warmup, connections = options.seconds, options.warmup, options.connections
    command = [str(client), HOST, str(target.port), str(connections), str(seconds), str(warmup), str(plan.status)]
    done = subprocess.run(
        [*command, str(request)], capture_output=True, text=True, check=True, timeout=seconds + warmup + 30
    )
    count, errors, elapsed, *micros = [int(word) for word in done.stdout.split()]
    p50, p90, p99, worst = [micro / 1000 for micro in micros]
    return Result(count, errors, elapsed / 1e6, p50, p90, p99, worst)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return int(probe.getsockname()[1])


def listening(port: int) -> bool:
    try:
        with socket.create_connection((HOST, port), timeout=0.5):
            return True
    except OSError:
        return False


def start(target: Target) -> tuple[subprocess.Popen[bytes], float]:
    began = time.perf_counter()
    with (OUT / f"web_{target.label}.log").open("wb") as sink:
        process = subprocess.Popen(target.command, stdout=sink, stderr=sink)
    while not listening(target.port):
        if process.poll() is not None or time.perf_counter() - began > READY_SECONDS:
            process.kill()
            process.wait()
            raise RuntimeError(f"{target.label} did not start listening on port {target.port}; see {OUT}")
        time.sleep(0.005)
    return process, time.perf_counter() - began


def stop(process: subprocess.Popen[bytes]) -> None:
    process.send_signal(signal.SIGINT)
    try:
        process.wait(timeout=STOP_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def rss_kb(pid: int) -> int:
    shown = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True, check=False)
    words = shown.stdout.split()
    return int(words[0]) if words else 0


def measure(client: Path, target: Target, plan: list[Scenario], options: Options) -> Measured:
    print(f"{target.label}: starting", file=sys.stderr)
    process, started = start(target)
    try:
        idle = rss_kb(process.pid)
        results = []
        for item in plan:
            print(f"{target.label}: {item.name}", file=sys.stderr)
            results.append(load(client, target, item, options))
        after = rss_kb(process.pid)
    finally:
        stop(process)
    return Measured(target, started, idle, after, results)


def typethon_target(program: Path) -> Target:
    OUT.mkdir(exist_ok=True)
    exe = OUT / f"web_{program.stem}"
    began = time.perf_counter()
    driver.build(program.read_text(), exe)
    built = time.perf_counter() - began
    port = free_port()
    return Target("typethon", built, [str(exe), "--host", HOST, "--port", str(port), "--no-access-log"], port)


def fastapi_target(program: Path) -> Target:
    port = free_port()
    command = [sys.executable, "-m", "uvicorn", f"{program.stem}:app", "--app-dir", str(program.parent)]
    command += ["--host", HOST, "--port", str(port), "--log-level", "warning", "--no-access-log"]
    return Target("fastapi", 0.0, command, port)


TARGETS: dict[str, Callable[[Path], Target]] = {"typethon": typethon_target, "fastapi": fastapi_target}


def ratio(first: Result, second: Result) -> str:
    return f"{first.rate / second.rate:.2f}x" if second.rate > 0 else "-"


def cells(result: Result) -> list[str]:
    rate = f"{result.rate:,.0f}" + (f" ({result.errors} errors)" if result.errors else "")
    return [rate, f"{result.p50:.2f}", f"{result.p99:.2f}"]


def latency_table(plan: list[Scenario], runs: list[Measured]) -> list[str]:
    heads = [f"{run.target.label} {column}" for run in runs for column in ("req/s", "p50 ms", "p99 ms")]
    both = len(runs) == 2
    heads += [f"{runs[0].target.label} / {runs[1].target.label}"] if both else []
    lines = ["| route | " + " | ".join(heads) + " |", "|---" * (len(heads) + 1) + "|"]
    for number, item in enumerate(plan):
        row = [name for run in runs for name in cells(run.results[number])]
        row += [ratio(runs[0].results[number], runs[1].results[number])] if both else []
        lines.append("| " + " | ".join([item.name, *row]) + " |")
    return lines


def process_table(runs: list[Measured]) -> list[str]:
    lines = ["| server | build | start | memory idle | memory after load |", "|---|---|---|---|---|"]
    for run in runs:
        built = f"{run.target.built:.1f}s" if run.target.built > 0 else "-"
        sizes = f"{run.idle_kb / 1024:.1f} MB | {run.after_kb / 1024:.1f} MB"
        lines.append(f"| {run.target.label} | {built} | {run.started:.2f}s | {sizes} |")
    return lines


def versions() -> str:
    found = [f"{name} {metadata.version(name)}" for name in ("fastapi", "uvicorn") if find_spec(name)]
    loop = "uvloop" if find_spec("uvloop") else "asyncio"
    parser = "httptools" if find_spec("httptools") else "h11"
    return f"{', '.join(found)}; uvicorn event loop {loop}, HTTP parser {parser}"


def report(plan: list[Scenario], runs: list[Measured], options: Options) -> None:
    seconds, connections = options.seconds, options.connections
    print(f"{connections} keep-alive connections, {seconds:g}s per route after {options.warmup:g}s of warmup\n")
    print("\n".join(latency_table(plan, runs)))
    print()
    print("\n".join(process_table(runs)))
    print(f"\n{versions()}")


def main() -> int:
    parser = argparse.ArgumentParser(description="measure a FastAPI file as a typethon server and under uvicorn")
    parser.add_argument("program", nargs="?", type=Path, default=HERE / "web" / "app.py")
    parser.add_argument("--seconds", type=float, default=3.0, help="load time per route, after the warmup")
    parser.add_argument("--warmup", type=float, default=0.5, help="seconds of unmeasured load before each route")
    parser.add_argument("--connections", type=int, default=8, help="keep-alive connections of the load generator")
    parser.add_argument("--only", choices=sorted(TARGETS), help="measure one server only")
    args = parser.parse_args()
    if not 1 <= args.connections <= CONNECTIONS_MAX:
        parser.error(f"--connections takes 1 to {CONNECTIONS_MAX}")
    options = Options(args.seconds, args.warmup, args.connections)
    plan = scenarios(args.program)
    client = build_client()
    names = [args.only] if args.only else list(TARGETS)
    runs = [measure(client, TARGETS[name](args.program), plan, options) for name in names]
    report(plan, runs, options)
    return 1 if any(result.errors for run in runs for result in run.results) else 0


if __name__ == "__main__":
    sys.exit(main())
