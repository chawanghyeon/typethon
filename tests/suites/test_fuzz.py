from pathlib import Path

import pytest
from fuzz.generator import Generator, check, check_wild, generate
from fuzz.parsers import MAKERS, compare


@pytest.mark.parametrize("seed", range(20))
def test_random_program_matches_cpython_and_is_memory_clean(seed: int, tmp_path: Path) -> None:
    assert check(Generator(seed).program(), tmp_path) is None


@pytest.mark.parametrize("seed", range(20))
def test_accepted_rule_breaking_program_is_memory_clean(seed: int, tmp_path: Path) -> None:
    assert check_wild(Generator(seed, wild=True).program(), tmp_path) is None


@pytest.mark.parametrize("seed", range(10))
def test_modern_program_matches_cpython_and_is_memory_clean(seed: int, tmp_path: Path) -> None:
    assert check(generate(seed, kind="modern"), tmp_path) is None


@pytest.mark.parametrize("seed", range(10))
def test_accepted_modern_rule_breaking_program_is_memory_clean(seed: int, tmp_path: Path) -> None:
    assert check_wild(generate(seed, wild=True, kind="modern"), tmp_path) is None


def test_a_seed_gives_the_same_program() -> None:
    assert generate(7, kind="modern") == generate(7, kind="modern")
    assert generate(7, wild=True, kind="modern") == generate(7, wild=True, kind="modern")


@pytest.mark.parametrize("name", MAKERS)
def test_damaged_input_is_read_as_by_cpython_and_leaves_memory_clean(name: str, tmp_path: Path) -> None:
    assert compare(name, 0, 4000, tmp_path) == []
