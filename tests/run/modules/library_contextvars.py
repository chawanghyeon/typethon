import contextvars
from contextvars import ContextVar, Token, copy_context

USER: ContextVar[str] = ContextVar("user")
DEPTH = ContextVar("depth", default=0)
TRACE: ContextVar[str | None] = ContextVar("trace", default=None)
SPAN = ContextVar[tuple[str, int]]("span")


def show(where: str) -> None:
    print(where, USER.get("nobody"), DEPTH.get(), TRACE.get(), SPAN.get(("none", -1)))


def enter(name: str) -> Token[str]:
    return USER.set(name)


def nested(level: int) -> None:
    token = DEPTH.set(level)
    if level < 3:
        nested(level + 1)
    print("depth", DEPTH.get())
    DEPTH.reset(token)


def show_missing() -> None:
    try:
        print(USER.get())
    except LookupError as error:
        print(type(error).__name__)
    print(USER.get("anonymous"), USER.get(None), SPAN.get(None))
    print(USER.name, DEPTH.name, DEPTH.get(7), TRACE.get("given"))


def show_reset() -> None:
    first = enter("ann")
    second = enter("bob")
    print(USER.get())
    USER.reset(second)
    print(USER.get())
    try:
        USER.reset(second)
    except RuntimeError as error:
        print(type(error).__name__, str(error).endswith("has already been used once"))
    other: ContextVar[str] = ContextVar("other")
    try:
        other.reset(first)
    except ValueError as error:
        print(type(error).__name__, str(error).endswith("was created by a different ContextVar"))
    USER.reset(first)
    print(USER.get("unset again"))
    try:
        enter("eve")
        raise KeyError("left")
    except KeyError as error:
        print(error, USER.get())


def change_inside() -> None:
    USER.set("inside")
    DEPTH.set(DEPTH.get() + 10)
    show("inside")


def fail_inside() -> None:
    USER.set("failed")
    raise ValueError("from inside")


def show_contexts() -> None:
    USER.set("outside")
    SPAN.set(("request", 1))
    context = copy_context()
    USER.set("outside, later")
    context.run(change_inside)
    context.run(change_inside)
    show("outside")
    twin = context.copy()
    twin.run(change_inside)
    context.run(lambda: show("again"))
    try:
        context.run(fail_inside)
    except ValueError as error:
        print(error, USER.get())
    context.run(lambda: show("after the error"))
    try:
        context.run(lambda: context.run(change_inside))
    except RuntimeError as error:
        print(type(error).__name__, str(error).endswith("is already entered"))
    token = USER.set("here")
    try:
        context.run(lambda: USER.reset(token))
    except ValueError as error:
        print(type(error).__name__, str(error).endswith("was created in a different Context"))
    empty = contextvars.Context()
    empty.run(lambda: show("empty"))


def main() -> None:
    show("start")
    show_missing()
    nested(1)
    print("depth", DEPTH.get())
    show_reset()
    show_contexts()
    TRACE.set("abc")
    TRACE.set(None)
    show("end")


if __name__ == "__main__":
    main()
