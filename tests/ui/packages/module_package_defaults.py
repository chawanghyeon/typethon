import typer
from typer import Option

app = typer.Typer()


@app.command()
def defaulted(
    first: str,
    name: str = typer.Option("x", "--name", "-n", help="h"),
    where: str = typer.Argument(..., help="place"),
    rate: float | None = Option(default=None, min=1.5),
    many: list[str] = Option([]),
) -> None:
    print(first, name, where, rate, many)


@app.command()
def other(where: str = typer.Argument(...), n: int = typer.Option(3)) -> None:
    print(where, n)
