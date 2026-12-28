import click


class Failure(click.ClickException):
    pass


def shown(count: int) -> int:
    done = 0
    for i in list(click.progressbar(list(range(count)))):
        done += 1
    return done
