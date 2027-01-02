from typing import Annotated

import typer
from typer.testing import CliRunner

LEVELS = ["low", "high"]

app = typer.Typer(add_completion=False, rich_markup_mode=None)

KEY = typer.Option("--key", help="The key.")
_SIZE = typer.Option("--size", "-s", min=1, help=f"With {' or '.join(LEVELS)}.")

Size = Annotated[int, _SIZE]


@app.command()
def show(key: Annotated[str, KEY], size: Size = 2) -> None:
    """Show a key."""
    print("show", key, size)


@app.command()
def hide(key: Annotated[str, KEY] = "none", size: Size = 1) -> None:
    """Hide a key."""
    print("hide", key, size)


def main() -> None:
    show("a")
    hide(size=3)
    for name in ["show", "hide"]:
        shown = typer.main.get_command(app).commands[name]
        print(str(shown.name), str(shown.help), str([(o.name, o.opts, o.default) for o in shown.params]))
    for line in [["show", "--key", "k", "-s", "4"], ["hide"], ["show", "--key", "k", "--size", "0"]]:
        code: int = CliRunner().invoke(app, line.copy()).exit_code
        text: str = CliRunner().invoke(app, line).stdout
        print(code, text if code == 0 else "")


if __name__ == "__main__":
    main()
