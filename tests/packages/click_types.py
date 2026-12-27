import click
from click.testing import CliRunner

LEVELS = click.Choice(["low", "high"])


@click.command()
@click.argument("numbers", nargs=-1, required=True, type=int)
@click.option("--level", type=LEVELS, default="low", help="How loud.")
@click.option("--tag", "tags", multiple=True, help="A tag, which may be given again.")
@click.option("--from", "source", type=click.Path(exists=True), default=None, help="A file that is there.")
@click.option("-v", "--verbose", count=True, help="Say more.")
def total(
    numbers: tuple[int, ...],
    level: str,
    tags: tuple[str, ...],
    source: str | None,
    verbose: int,
) -> None:
    """Add numbers."""
    click.echo(f"{sum(numbers)} {level} {list(tags)} {source} {verbose}")


def last_line(args: str) -> str:
    output: str = CliRunner().invoke(total, args).output
    return output.splitlines()[-1]


def main() -> None:
    print(last_line("1"))
    print(last_line("1 2 39 --level high --tag a --tag b -vv"))
    print(last_line("1 --level middle"))
    print(last_line("1 --from no-such-file"))
    code: int = CliRunner().invoke(total, ["one"]).exit_code
    print(code)


if __name__ == "__main__":
    main()
