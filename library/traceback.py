import sys

from typethon import inout

__all__ = [
    "format_exc",
    "format_exception",
    "format_exception_only",
    "print_exc",
    "print_exception",
    "text_of",
]
__lacks__ = {
    "StackSummary": "write `traceback.format_exception(e)`, which gives the lines",
    "TracebackException": "write `traceback.format_exception(e)`, which gives the lines",
    "extract_stack": "typethon keeps no stack of the running calls",
    "extract_tb": "write `traceback.format_exception(e)`, which gives the lines",
    "format_stack": "typethon keeps no stack of the running calls",
    "format_tb": "write `traceback.format_exception(e)`, which gives the lines",
    "print_stack": "typethon keeps no stack of the running calls",
    "print_tb": "write `traceback.print_exception(e)`",
}

CAUSE = "\nThe above exception was the direct cause of the following exception:\n\n"
CONTEXT = "\nDuring handling of the above exception, another exception occurred:\n\n"


def keeps_traces() -> bool: ...


def trace_text(trace: str) -> str: ...


KEEPS: bool = keeps_traces()


def said_by(error: BaseException) -> str:
    try:
        return str(error)
    except BaseException:
        return "<exception str() failed>"


def last_lines(error: BaseException) -> str:
    kind = f"{type(error)}"[8:-2].removeprefix("__main__.")
    said = said_by(error)
    line = f"{kind}: {said}\n" if said != "" else f"{kind}\n"
    return line + "".join([f"{note}\n" for note in error._BaseException__notes])


def own_text(error: BaseException) -> str:
    trace = error._BaseException__trace
    lines = trace_text(trace) if KEEPS and trace != "" else ""
    return (f"Traceback (most recent call last):\n{lines}" if lines != "" else "") + last_lines(error)


def text_of(error: BaseException, chain: bool) -> str:
    cause = error.__cause__
    if chain and cause is not None:
        return text_of(cause, True) + CAUSE + own_text(error)
    context = error.__context__
    if chain and context is not None and not error.__suppress_context__:
        return text_of(context, True) + CONTEXT + own_text(error)
    return own_text(error)


@handled
def format_exc(error: BaseException, /, *, chain: bool = True) -> str:
    return text_of(error, chain)


def format_exception(exc: BaseException, /, *, chain: bool = True) -> list[str]:
    return text_of(exc, chain).splitlines(True)


def format_exception_only(exc: BaseException, /) -> list[str]:
    return last_lines(exc).splitlines(True)


@handled
def print_exc(error: BaseException, /, *, chain: bool = True) -> None:
    print(text_of(error, chain), end="", file=sys.stderr)


@handled
def print_exc__file(error: BaseException, /, *, file: inout[TextIO], chain: bool = True) -> None:
    print(text_of(error, chain), end="", file=file)


def print_exception(exc: BaseException, /, *, chain: bool = True) -> None:
    print(text_of(exc, chain), end="", file=sys.stderr)


def print_exception__file(exc: BaseException, /, *, file: inout[TextIO], chain: bool = True) -> None:
    print(text_of(exc, chain), end="", file=file)
