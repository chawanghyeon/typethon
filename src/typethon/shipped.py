import functools
import json
import os
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from importlib.metadata import distributions
from pathlib import Path

LISTING = "typethon.json"


@dataclass(frozen=True)
class Shipped:
    root: Path
    files: set[Path] = field(default_factory=set)


@functools.cache
def shipped_on(places: tuple[str, ...]) -> dict[str, Shipped]:
    found: dict[str, Shipped] = {}
    for package in distributions(path=list(places)):
        for root, files in json.loads(package.read_text(LISTING) or "{}").items():
            home = Path(os.path.abspath(str(package.locate_file(root))))
            for file in files:
                top = file.partition("/")[0].removesuffix(".py")
                if found.setdefault(top, Shipped(home)).root == home:
                    found[top].files.add(home / file)
    return found


def shipped_with(module: str) -> Shipped | None:
    return shipped_on(tuple(sys.path)).get(module.partition(".")[0])


def listing(roots: dict[Path, str], built: Iterable[set[Path]], held: set[Path]) -> bytes:
    whole = {path for files in built if files <= held for path in files}
    named = {
        shown: sorted(p.relative_to(root).as_posix() for p in whole if p.is_relative_to(root))
        for root, shown in roots.items()
    }
    return (json.dumps({shown: files for shown, files in named.items() if files}, indent=2) + "\n").encode()


def is_installed(path: Path) -> bool:
    return not {"site-packages", "dist-packages"}.isdisjoint(path.parts)
