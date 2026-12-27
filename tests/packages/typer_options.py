from pathlib import Path
from typing import Annotated

import typer
from typer.testing import CliRunner

LOG_LEVELS = ["DEBUG", "INFO"]

app = typer.Typer(add_completion=False, rich_markup_mode=None)

KeyOption = Annotated[Path | None, typer.Option("--key", envvar="TRY_KEY", help="The key file.")]


@app.command()
def convert(
    source: Annotated[Path, typer.Argument(help="Input folder.")] = Path("."),
    *,
    width: Annotated[int, typer.Option("--width", "-w", min=1, help="Width in pixels.")] = 640,
    sizes: Annotated[list[int] | None, typer.Option("--size", help="One more size.")] = None,
    level: Annotated[str, typer.Option(help=f"One of: {', '.join(LOG_LEVELS)}")] = "INFO",
    key: KeyOption = None,
) -> None:
    """Convert pictures."""
    print(source, width, sizes, level, key)


@app.command()
def twice(width: Annotated[int, typer.Option("--width")] = 1) -> None:
    """Convert with double width."""
    convert(Path("in"), width=width * 2)


def main() -> None:
    convert(Path("a/b"), sizes=[1, 2])
    twice(5)
    shown: str = CliRunner().invoke(app, ["convert", "--help"]).output
    print("One of: DEBUG, INFO" in shown)
    first: str = CliRunner().invoke(app, ["convert", "pics", "--size", "10", "--size", "20", "-w", "3"]).output
    print(first, end="")
    second: str = CliRunner().invoke(app, ["twice", "--width", "4"], env={"TRY_KEY": "unused"}).output
    print(second, end="")
    third: str = CliRunner().invoke(app, ["convert"], env={"TRY_KEY": "k.pem"}).output
    print(third, end="")
    code: int = CliRunner().invoke(app, ["convert", "--width", "0"]).exit_code
    print(code)


if __name__ == "__main__":
    main()
