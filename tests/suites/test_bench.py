import shutil
import subprocess
from pathlib import Path

import pytest
from support.native import BENCHES, TIMEOUT, run_cpython

RUSTC = shutil.which("rustc")


@pytest.mark.skipif(RUSTC is None, reason="rustc is not installed")
@pytest.mark.parametrize("path", BENCHES, ids=[p.stem for p in BENCHES])
def test_the_rust_benchmark_prints_what_cpython_prints(path: Path, tmp_path: Path) -> None:
    assert RUSTC is not None
    exe = tmp_path / path.stem
    subprocess.run([RUSTC, "-O", "-o", str(exe), str(path.with_suffix(".rs"))], check=True, timeout=TIMEOUT)
    got = subprocess.run([str(exe)], capture_output=True, text=True, check=True, timeout=TIMEOUT)
    assert got.stdout == run_cpython(path.read_text()).stdout
