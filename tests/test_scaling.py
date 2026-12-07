from pathlib import Path

from native import BENCH, GUARD, TIMEOUT

from typethon import driver

POPS = 5_000


def popping(n: int) -> str:
    return (
        "def main() -> None:\n"
        "    d: dict[int, int] = {}\n"
        f"    for i in range({n}):\n"
        "        d[i] = i\n"
        "    total = 0\n"
        f"    for i in range({n}):\n"
        "        total += d.pop(i)\n"
        "    print(total, len(d))\n" + GUARD
    )


def seconds(code: str, exe: Path) -> float:
    driver.build(code, exe)
    return BENCH.best([str(exe)], 3, TIMEOUT)[0]


def test_popping_every_key_of_a_dict_takes_linear_time(tmp_path: Path) -> None:
    small = seconds(popping(POPS), tmp_path / "small")
    large = seconds(popping(8 * POPS), tmp_path / "large")
    assert large < 16 * small + 0.05
