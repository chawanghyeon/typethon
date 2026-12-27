import asyncio
import inspect
from collections.abc import Awaitable, Callable, Coroutine, Generator, Iterator
from contextlib import asynccontextmanager
from typing import Any

EVENTS: list[str] = []


def told() -> list[str]:
    events = EVENTS.copy()
    EVENTS.clear()
    return events


async def double(n: int) -> int:
    EVENTS.append(f"double {n}")
    await asyncio.sleep(0)
    EVENTS.append(f"doubled {n}")
    return n * 2


async def at_once(value: Any) -> Any:  # noqa: ANN401
    return value


async def slow(name: str, seconds: float = 5.0) -> str:
    try:
        await asyncio.sleep(seconds)
    except asyncio.CancelledError as e:
        EVENTS.append(f"{name} cancelled {e.args}")
        raise
    finally:
        EVENTS.append(f"{name} left")
    return name


async def stubborn() -> str:
    try:
        await asyncio.sleep(5)
    except asyncio.CancelledError:
        return "stayed"
    return "slept"


async def fails(text: str) -> None:
    await asyncio.sleep(0)
    raise ValueError(text)


class Client:
    def __init__(self, name: str) -> None:
        self.name = name

    async def get(self, path: str, times: int = 1) -> "Reply":
        for _ in range(times):
            await asyncio.sleep(0)
        return Reply(f"{self.name}{path}")

    async def __aenter__(self) -> "Client":
        EVENTS.append(f"open {self.name}")
        await asyncio.sleep(0)
        return self

    async def __aexit__(self, *error: object) -> bool:
        await asyncio.sleep(0)
        EVENTS.append(f"close {self.name} {error[0]}")
        return self.name == "quiet"


class Reply:
    def __init__(self, text: str) -> None:
        self.text = text
        self.status = 200

    async def json(self) -> dict[str, Any]:
        return {"text": self.text, "status": self.status}


class Later:
    def __init__(self, value: int) -> None:
        self.value = value

    def __await__(self) -> Generator[Any, None, int]:
        yield from asyncio.sleep(0).__await__()
        return self.value


class Counting:
    def __init__(self, value: int) -> None:
        self.value = value

    def __await__(self) -> Iterator[None]:
        for i in range(self.value):
            EVENTS.append(f"turn {i}")
            yield


@asynccontextmanager
async def opened(name: str) -> Any:  # noqa: ANN401
    EVENTS.append(f"enter {name}")
    try:
        yield name
    finally:
        await asyncio.sleep(0)
        EVENTS.append(f"exit {name}")


async def back(f: Callable[[int], Awaitable[int]], n: int) -> int:
    return await f(n) + 1


async def calls(f: Callable[[int], int], n: int) -> int:
    await asyncio.sleep(0)
    return f(n)


def run(f: Callable[..., Coroutine[Any, Any, Any]], *given: Any) -> Any:  # noqa: ANN401
    return asyncio.run(f(*given))


def soon(value: int) -> "asyncio.Future[int]":
    loop = asyncio.get_running_loop()
    made = loop.create_future()
    loop.call_later(0.001, made.set_result, value)
    return made


class App:
    def __init__(self, name: str) -> None:
        self.name = name
        self.tools: dict[str, Callable[..., Any]] = {}

    def tool(self, name: str | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def keep(f: Callable[..., Any]) -> Callable[..., Any]:
            self.tools[name or getattr(f, "__name__", "")] = f
            return f

        return keep

    async def call(self, name: str, *given: Any) -> Any:  # noqa: ANN401
        made = self.tools[name](*given)
        return await made if inspect.isawaitable(made) else made

    async def call_many(self, name: str, given: list[Any]) -> list[Any]:
        return await asyncio.gather(*[self.call(name, x) for x in given])

    def describe(self) -> str:
        return "\n".join(
            f"{name} {inspect.signature(f)} {inspect.iscoroutinefunction(f)} {f.__doc__}"
            for name, f in self.tools.items()
        )


async def fails_not() -> None:
    EVENTS.append("ran")
