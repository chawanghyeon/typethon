from dataclasses import dataclass
from typing import Self

from typethon import inout, own

LOG: list[str] = []


def noted(text: str) -> str:
    global LOG
    LOG.append(f"noted {text}")
    return text


@dataclass
class Node:
    kind: str
    text: str
    kids: list[int]


class Tree:
    def __init__(self) -> None:
        self.nodes: list[Node] = []

    def add(self: inout[Self], kind: str, text: str, kids: own[list[int]]) -> int:
        self.nodes.append(Node(kind, text, kids))
        return len(self.nodes) - 1


class Parser:
    def __init__(self, tokens: own[list[str]]) -> None:
        self.tokens: list[str] = tokens
        self.at: int = 0
        self.tree: Tree = Tree()
        self.stack: list[int] = []
        self.names: dict[str, str] = {}
        self.label: str = "start"

    def add(self: inout[Self], kind: str, text: str, kids: own[list[int]]) -> int:
        self.label = kind
        return self.tree.add(kind, text, kids)

    def take(self: inout[Self]) -> str:
        self.at += 1
        self.label = f"took {self.at}"
        return self.tokens[self.at - 1]

    def leaf(self: inout[Self]) -> int:
        return self.add("leaf", self.take(), [])

    def joined(self: inout[Self]) -> int:
        left = self.leaf()
        while self.at < len(self.tokens):
            left = self.add("and", "", [left, self.leaf()])
        return self.add("not", self.tokens[0], [left])

    def attach(self: inout[Self], place: int) -> int:
        self.stack.append(place)
        return len(self.stack)

    def rename(self: inout[Self], old: str | None, new: str) -> str:
        self.label = "gone"
        self.tokens[0] = "changed"
        return f"{old} -> {new}"

    def push_all(self: inout[Self]) -> None:
        self.attach(self.tree.add("extra", "x", []))
        self.attach(self.attach(self.attach(7)))
        self.stack.append(self.stack.pop() * 10)
        self.stack.append(self.attach(self.stack.pop()) + self.stack.pop())
        self.stack.insert(0, len(self.stack) + self.stack.pop())

    def texts(self: inout[Self]) -> None:
        self.names["a"] = "alpha"
        print(self.rename(self.label, self.tokens[0]))
        print(self.rename(self.tokens[0] if self.at > 0 else self.label, self.names["a"]))
        print(self.rename(None, self.tree.nodes[0].text))
        print(self.label + self.take_again())
        print(self.label, self.take_again(), self.label)
        print(self.label == self.take_again())

    def take_again(self: inout[Self]) -> str:
        self.at = 0
        return self.take()


def grown(xs: inout[list[int]], n: int) -> list[int]:
    xs.append(n)
    return [*xs, n]


def total(xs: list[int], n: int) -> int:
    return sum(xs) * 100 + n


def ending(xs: inout[list[int]]) -> int:
    xs.append(0)
    return xs.pop() + xs.pop()


def popped(xs: inout[list[int]]) -> list[int]:
    return [xs.pop()]


def split(text: str) -> tuple[list[str], int]:
    words = text.split()
    return words, len(words)


def counted(words: list[str]) -> dict[str, list[str]]:
    more = [w.upper() for w in words]
    return {"words": more, "sizes": [str(len(w)) for w in more]}


@dataclass
class Reply:
    words: list[str]
    size: int
    first: str


def reply(words: list[str]) -> Reply:
    kept = [w for w in words if w]
    return Reply(words=kept, size=len(kept), first=kept[0])


def main() -> None:
    global LOG
    parser = Parser(["a", "b", "c"])
    print(parser.joined(), parser.tree.nodes)
    parser.push_all()
    print(parser.stack)
    parser.texts()
    xs = [1, 2, 3, 4]
    xs.append(xs.pop() - 1)
    print(xs, xs.pop())
    print(total(xs, xs.pop()), grown(xs, ending(xs)))
    print(xs + popped(xs), xs)
    print([xs.pop(), len(xs)], xs)
    LOG.append(noted("one"))
    LOG.append(noted(noted("two")))
    print(LOG, noted("three"))
    print(split("p q r"), counted(["u", "vw"]), reply(["", "k", "l"]))


if __name__ == "__main__":
    main()
