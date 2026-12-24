import shutil
import subprocess
from pathlib import Path

import pytest
from support.native import BENCH, BENCHES, TIMEOUT, run_cpython


@pytest.mark.skipif(shutil.which("cargo") is None, reason="cargo is not installed")
@pytest.mark.parametrize("path", BENCHES, ids=[p.stem for p in BENCHES])
def test_the_rust_benchmark_prints_what_cpython_prints(path: Path) -> None:
    exe = BENCH.cargo(BENCH.RUST, [path.stem], BENCH.OUT / "small")[path.stem]
    got = subprocess.run([str(exe)], capture_output=True, text=True, check=True, timeout=TIMEOUT)
    assert got.stdout == run_cpython(path.read_text()).stdout
