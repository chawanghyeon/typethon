from typing import Final

__all__ = ["cleandoc"]
__lacks__ = {
    "signature": "typethon checks each signature when it compiles; write what you need as a constant",
    "getsource": "a compiled program holds no source",
    "getdoc": "write `f.__doc__`",
    "getmembers": "a class has the members its source names; list them in the program",
    "isclass": "the type of a value tells it when the program is compiled",
    "isfunction": "the type of a value tells it when the program is compiled; `callable(x)` asks a union",
    "iscoroutinefunction": "the type of a function tells it when the program is compiled",
    "stack": "typethon keeps no stack of the running calls",
    "currentframe": "typethon keeps no stack of the running calls",
}

WIDEST: Final = 9223372036854775807


def cleandoc(doc: str) -> str:
    lines = doc.expandtabs().split("\n")
    margin = WIDEST
    for line in lines[1:]:
        content = len(line.lstrip(" "))
        if content > 0:
            margin = min(margin, len(line) - content)
    made = [lines[0].lstrip(" ")]
    for line in lines[1:]:
        made.append(line[margin:] if margin < WIDEST else line)
    first = 0
    last = len(made)
    while last > first and not made[last - 1]:
        last -= 1
    while first < last and not made[first]:
        first += 1
    return "\n".join(made[first:last])
