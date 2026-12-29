from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Union

from typethon import own


@dataclass(frozen=True)
class Num:
    value: int


@dataclass(frozen=True)
class Name:
    text: str


@dataclass(frozen=True)
class Binary:
    op: str
    left: Expr
    right: Expr


@dataclass(frozen=True)
class Negated:
    inner: Expr


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple[Expr, ...]


Expr = Union[Num, Name, Binary, Negated, Call]  # noqa: UP007


def evaluate(e: Expr, env: dict[str, int]) -> int:
    match e:
        case Num(value):
            return value
        case Name(text):
            return env[text]
        case Binary("+", left, right):
            return evaluate(left, env) + evaluate(right, env)
        case Binary(_, left, right):
            return evaluate(left, env) * evaluate(right, env)
        case Negated(inner):
            return -evaluate(inner, env)
        case Call(name, args):
            return max(evaluate(a, env) for a in args) + len(name)


def shown(e: Expr) -> str:
    if isinstance(e, Num):
        return str(e.value)
    if isinstance(e, Name):
        return e.text
    if isinstance(e, Binary):
        return f"({shown(e.left)} {e.op} {shown(e.right)})"
    if isinstance(e, Negated):
        return "-" + shown(e.inner)
    return e.name + "(" + ", ".join(shown(a) for a in e.args) + ")"


@dataclass
class Leaf:
    weight: int
    symbol: str


@dataclass
class Branch:
    weight: int
    left: Leaf | Branch
    right: Leaf | Branch


def built(weights: dict[str, int]) -> Leaf | Branch:
    nodes: list[Leaf | Branch] = [Leaf(n, s) for s, n in weights.items()]
    while len(nodes) > 1:
        nodes.sort(key=lambda n: n.weight)
        a = nodes.pop(0)
        b = nodes.pop(0)
        nodes.append(Branch(a.weight + b.weight, a, b))
    return nodes.pop()


def codes(node: Leaf | Branch, prefix: str, out: dict[str, str]) -> dict[str, str]:
    if isinstance(node, Leaf):
        return {**out, node.symbol: prefix}
    return codes(node.right, prefix + "1", codes(node.left, prefix + "0", out))


def deep(n: int) -> Expr:
    e: Expr = Num(1)
    for i in range(n):
        e = Binary("+", e, Num(i))
    return e


def grown(first: own[Branch | None]) -> Leaf | Branch:
    if first is None:
        return Leaf(0, "z")
    return first


def main() -> None:
    e: Expr = Binary("*", Binary("+", Num(1), Name("x")), Negated(Call("top", (Num(4), Name("y")))))
    print(e, evaluate(e, {"x": 2, "y": 9}))
    print(shown(e), e == copy.deepcopy(e))
    tree = built({"a": 5, "b": 2, "c": 1, "d": 1})
    print(tree)
    print(codes(tree, "", {}))
    print(evaluate(deep(50), {}))
    if isinstance(tree, Branch):
        tree.left = Leaf(9, "q")
        tree.right = Leaf(3, "r")
        print(tree, grown(copy.deepcopy(tree)), grown(None))
    parts: list[Expr] = [Num(1), Negated(Num(3))]
    parts.append(Binary("-", copy.deepcopy(parts[0]), copy.deepcopy(parts[1])))
    print(parts)
    try:
        evaluate(Binary("+", Num(1), Name("no")), {})
    except KeyError as err:
        print("missing", err)


if __name__ == "__main__":
    main()
