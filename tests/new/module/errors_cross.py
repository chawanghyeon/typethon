import tinypkg


class AppError(Exception):
    """Any failure of this module."""


class Missing(AppError, KeyError):
    pass


class Coded(AppError):
    def __init__(self, code: int, parts: list[str] | None = None) -> None:
        super().__init__(f"code {code}")
        self.code: int = code
        self.parts: list[str] = parts.copy() if parts else []

    @property
    def is_big(self) -> bool:
        return self.code > 9

    def told(self, mark: str = "!") -> str:
        return f"{self}{mark}"


class Worded(Coded):
    def __init__(self, word: str) -> None:
        super().__init__(len(word), [word])
        self.word: str = word

    def __str__(self) -> str:
        return f"<{self.word}>"


class _Inner(ValueError):
    pass


def fails(kind: str) -> None:
    if kind == "app":
        raise AppError("app", kind)
    if kind == "missing":
        raise Missing(kind)
    if kind == "coded":
        raise Coded(12, ["a", "b"])
    if kind == "worded":
        raise Worded("abc")
    if kind == "inner":
        raise _Inner("inner")
    if kind == "from":
        try:
            raise Coded(1)
        except Coded as e:
            raise Missing("second") from e


def passed(kind: str) -> str:
    try:
        tinypkg.apply(fails, kind)
    except Worded as e:
        return f"worded {e.word} {e.code} {e.parts}"
    except Coded as e:
        return f"coded {e.code} {e.parts} {e.is_big}"
    except Missing as e:
        return f"missing {e} {e!r}"
    except AppError as e:
        return f"app {e}"
    except ValueError as e:
        return f"value {type(e).__name__} {e}"
    return "none"


def told(error: Coded) -> str:
    return f"{error.code} {error.told('?')}"


def made(word: str) -> Coded:
    return Worded(word)


def kind_of(error: Exception) -> str:
    return type(error).__name__
