from __future__ import annotations

from typethon import own


class AppError(Exception):
    def __init__(self, code: int, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code: int = code
        self.detail: str = detail

    def shown(self) -> str:
        return f"<{self.code} {self.detail}>"


class NotFound(AppError):
    def __init__(self, what: str) -> None:
        super().__init__(404, f"{what} not found")
        self.what: str = what


class Unicorn(Exception):
    def __init__(self, name: str) -> None:
        self.name: str = name


class Tagged(ValueError):
    """Holds the tags that failed."""

    def __init__(self, tags: own[list[str]]) -> None:
        super().__init__(len(tags))
        self.tags: list[str] = tags

    def __str__(self) -> str:
        return "tags " + ",".join(self.tags)


class Plain(Exception):
    pass


def missing(what: str) -> NotFound:
    return NotFound(what)


def plain(text: str) -> Plain:
    return Plain(text)


def run(n: int) -> str:
    if n == 1:
        raise NotFound("item")
    if n == 2:
        raise missing("user")
    if n == 3:
        raise Unicorn("yolo")
    if n == 4:
        raise Unicorn(name="kw")
    if n == 5:
        raise Tagged(["a", "b"])
    if n == 6:
        raise plain("just text")
    if n == 7:
        raise AppError(500, "down")
    return f"fine {n}"


def again(n: int) -> str:
    try:
        return run(n)
    except NotFound as e:
        print("again", e.what, e.code)
        raise
    except Unicorn as e:
        print("unicorn", e.name)
        raise e


def main() -> None:
    for n in range(8):
        try:
            print(again(n))
        except AppError as e:
            print("app", e.code, e.detail, e.shown(), e)
        except Tagged as e:
            print("tagged", len(e.tags), e, e.tags)
        except Unicorn as e:
            print("caught", e.name, f"[{e}]")
        except Plain as e:
            print("plain", e, repr(e))
    try:
        run(5)
    except ValueError as e:
        print("as ValueError:", e)
    try:
        run(3)
    except Exception as e:
        print("as Exception:", e)
    try:
        try:
            run(1)
        finally:
            print("finally")
    except NotFound as e:
        kept = e.detail
        print(kept)


if __name__ == "__main__":
    main()
