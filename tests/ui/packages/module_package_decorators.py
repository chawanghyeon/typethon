from collections.abc import Callable
from functools import wraps

import click
import typer

app = typer.Typer()


def loud(f: Callable[[], None]) -> Callable[[], None]:
    @wraps(f)
    def inner() -> None:
        print("loud")
        f()

    return inner


@click.command()
@loud
def ours_below() -> None:
    print("x")


@loud
@click.command()
def ours_above() -> None:
    print("x")


@app.command()
async def waits() -> None:
    print("x")


class Tool:
    @click.command()
    def run(self) -> None:
        print("x")


def outer() -> None:
    @click.command()
    def inner() -> None:
        print("x")

    inner()


@click.command()
@click.pass_context
def needs(ctx: click.Context) -> None:
    print(ctx.obj)
