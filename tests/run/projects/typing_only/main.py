from __future__ import annotations

from typing import TYPE_CHECKING

import store

if TYPE_CHECKING:
    from models import Record


def label(r: Record) -> str:
    return r.name


def main() -> None:
    r = store.make("x")
    print(label(r), r)


if __name__ == "__main__":
    main()
