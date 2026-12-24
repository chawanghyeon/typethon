from typing import Annotated

from fastapi import Depends, FastAPI, Header

calls: list[str] = []


class Clock:
    def __init__(self, tick: int) -> None:
        self.tick: int = tick

    def __call__(self) -> int:
        return self.tick


class FakeClock:
    def __init__(self, tick: int) -> None:
        self.tick: int = tick

    def __call__(self, offset: int = 0) -> int:
        return self.tick + offset


def current_user(x_user: Annotated[str, Header()]) -> str:
    global calls
    calls.append("real")
    return "real-" + x_user


def fake_user(prefix: str = "fake") -> str:
    global calls
    calls.append("fake")
    return prefix + "-user"


def settings() -> list[str]:
    return ["real", "settings"]


def fake_settings() -> list[str]:
    return ["fake", "settings"]


def plain() -> str:
    return "plain"


def wrapped(inner: Annotated[str, Depends(plain)]) -> str:
    return "wrapped-" + inner


def fake_plain() -> str:
    return "fake-plain"


clock = Clock(1)
fake_clock = FakeClock(100)
app = FastAPI()
app.dependency_overrides[current_user] = fake_user
app.dependency_overrides[settings] = fake_settings
app.dependency_overrides[clock] = fake_clock
app.dependency_overrides[plain] = fake_plain


@app.get("/who")
async def who(
    user: Annotated[str, Depends(current_user)],
    again: Annotated[str, Depends(current_user)],
    conf: Annotated[list[str], Depends(settings)],
    now: Annotated[int, Depends(clock)],
    deep: Annotated[str, Depends(wrapped)],
) -> dict[str, str]:
    return {
        "user": user,
        "again": again,
        "conf": ",".join(conf),
        "now": str(now),
        "deep": deep,
        "calls": ",".join(calls),
    }
