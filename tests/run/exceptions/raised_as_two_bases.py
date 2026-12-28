from typing import Self

from typethon import inout


class AppError(Exception):
    def __init__(self, text: str) -> None:
        super().__init__("app " + text)
        self.notes: list[str] = [text]


class Missing(AppError):
    def __init__(self, text: str) -> None:
        super().__init__("missing " + text)
        self.count: int = 1


class Gone(Missing):
    def __init__(self, text: str) -> None:
        super().__init__("gone " + text)
        self.since: int = 1999


class Pending:
    def __init__(self) -> None:
        self.any: list[AppError] = [AppError("a"), Gone("b")]
        self.lost: list[Missing] = [Missing("c"), Gone("d")]

    def fail(self: inout[Self], lost: bool) -> None:
        if lost:
            m: Missing = self.lost.pop()
            raise m
        e: AppError = self.any.pop()
        raise e


def main() -> None:
    pending = Pending()
    for lost in [False, True, False, True]:
        try:
            pending.fail(lost)
        except Gone as e:
            print("gone", e, e.notes, e.count, e.since)
        except Missing as e:
            print("missing", e, e.notes, e.count)
        except AppError as e:
            print("app", e, e.notes)
    print(len(pending.any), len(pending.lost))


if __name__ == "__main__":
    main()
