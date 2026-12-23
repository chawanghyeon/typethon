import random
from pathlib import Path

import pytest
from fuzz.formats import FORMAT_VALUES, format_program, format_spec
from fuzz.generator import check

from typethon.middle.format_spec import parse


@pytest.mark.parametrize("seed", range(3))
def test_random_format_specs_match_cpython(seed: int, tmp_path: Path) -> None:
    assert check(format_program(seed), tmp_path) is None


@pytest.mark.parametrize("kind", sorted(FORMAT_VALUES))
def test_specs_cpython_rejects_are_rejected(kind: str) -> None:
    rng = random.Random(kind)
    missed = []
    for _ in range(5000):
        spec = format_spec(rng)
        try:
            format(eval(rng.choice(FORMAT_VALUES[kind])), spec)
        except OverflowError:
            continue
        except ValueError:
            try:
                parse(spec, kind)
            except ValueError:
                continue
            missed.append(spec)
    assert missed == []
