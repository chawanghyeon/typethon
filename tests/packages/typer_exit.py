import re

import typer
from typer.testing import CliRunner

app = typer.Typer(add_completion=False, rich_markup_mode=None)

EXIT_CODES = {"missing": 3, "broken": 4}


def fail(message: str, code: int = 1) -> None:
    typer.echo(message, err=True)
    raise typer.Exit(code)


def _pattern(text: str) -> re.Pattern[str]:
    try:
        return re.compile(text)
    except re.error as error:
        raise typer.BadParameter(f"not a pattern: {error.msg}") from error


@app.command()
def find(text: str, word: str) -> None:
    """Find a word."""
    if text == "":
        raise typer.Exit(code=5)
    if _pattern(word).search(text) is None:
        fail("not found", EXIT_CODES["missing"])
    typer.echo("found")


@app.command()
def stop() -> None:
    """Stop at once."""
    typer.echo("stopping")
    raise typer.Exit()


def code_of(args: str) -> int:
    code: int = CliRunner().invoke(app, args).exit_code
    return code


def main() -> None:
    print(code_of("find abc b"))
    print(code_of("find abc x"))
    print(code_of("find '' x"))
    print(code_of("find abc '('"))
    print(code_of("stop"))
    said: str = CliRunner().invoke(app, ["find", "abc", "x"]).stderr
    print(said, end="")
    try:
        find("", "x")
    except typer.Exit as stopped:
        code: int = stopped.exit_code
        print("stopped with", code)


if __name__ == "__main__":
    main()
