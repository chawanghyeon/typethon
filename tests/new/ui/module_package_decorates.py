from typing import Self

import click

from typethon import inout


class Shop:
    def __init__(self) -> None:
        self.n: int = 0

    @click.command()
    def sell(self: inout[Self]) -> None:
        self.n = 1


def main() -> None:
    @click.command()
    def inner() -> None:
        print("inner")

    inner()
