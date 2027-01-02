import click
from click.testing import CliRunner

VERSION = "1.2.0"


@click.group()
@click.version_option(version=VERSION, prog_name="notes")
def cli() -> None:
    """Keep short notes."""


@cli.command()
@click.option("--name", default="world", help="Who to greet.")
@click.option("--times", "-n", default=1, type=int, help="How often.")
@click.option("--loud", is_flag=True, help="Use capitals.")
def greet(name: str, times: int, loud: bool) -> None:
    """Greet someone."""
    text = f"hello {name}"
    for _ in range(times):
        click.echo(text.upper() if loud else text)


@cli.command(name="show-all")
def show_all_cmd() -> None:
    """Show every note.

    This line is only in the long help.
    """
    print("no notes")


def main() -> None:
    top: str = CliRunner().invoke(cli, ["--help"]).output
    print(top)
    one: str = CliRunner().invoke(cli, ["greet", "--help"]).output
    print(one)
    version: str = CliRunner().invoke(cli, ["--version"]).output
    print(version, end="")
    said: str = CliRunner().invoke(cli, ["greet", "--name", "ann", "-n", "2", "--loud"]).output
    print(said, end="")
    listed: str = CliRunner().invoke(cli, ["show-all"]).output
    print(listed, end="")
    code: int = CliRunner().invoke(cli, ["greet", "--times", "x"]).exit_code
    print(code)


if __name__ == "__main__":
    main()
