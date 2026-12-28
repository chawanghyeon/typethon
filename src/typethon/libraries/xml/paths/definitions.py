from __future__ import annotations

from collections.abc import Iterator
from typing import Final

from typethon import inout

PATH_STOPS: Final = "/[]()@!="
PATH_MARKS: Final = "/.*:[]()@="


class Spots:
    def __init__(self, shared: bool) -> None:
        self.shared: bool = shared
        self.nodes: list[tuple[int, int, int]] = [(-1, 0, 0)]
        self.known: dict[tuple[int, int], int] = {}
        self.found: list[int] = []

    def __len__(self) -> int:
        return len(self.found)

    def __getitem__(self, index: int) -> list[int]:
        return self.path(self.found[index])

    def __iter__(self) -> Iterator[list[int]]:
        for node in self.found:
            yield self.path(node)

    def __reversed__(self) -> Iterator[list[int]]:
        for node in reversed(self.found):
            yield self.path(node)

    def node(self: inout[Spots], parent: int, index: int, number: int) -> int:
        made = len(self.nodes)
        if self.shared:
            made = self.known.setdefault((parent, index), made)
        if made == len(self.nodes):
            self.nodes.append((parent, index, number))
        return made

    def path(self, node: int) -> list[int]:
        out: list[int] = []
        at = node
        while at > 0:
            parent, index, number = self.nodes[at]
            out.append(number)
            out.append(index)
            at = parent
        out.reverse()
        return out

    def parent(self, node: int) -> int:
        return self.nodes[node][0]

    def number(self, node: int) -> int:
        return self.nodes[node][2]

    def taken(self: inout[Spots]) -> list[int]:
        found, self.found = self.found, []
        return found

    def take_parents(self: inout[Spots]) -> None:
        seen: set[int] = set()
        for node in self.taken():
            parent = self.nodes[node][0]
            if parent >= 0 and parent not in seen:
                seen.add(parent)
                self.found.append(parent)


def is_plain_path(path: str) -> bool:
    if path == "" or (len(path) >= 3 and path.startswith(("{*}", "{}"))):
        return False
    outside = True
    for ch in path:
        if ch in "{}":
            outside = ch == "}"
        elif outside and ch in "/*[@.":
            return False
    return True


def bare_tag_end(path: str, at: int) -> int:
    end = at
    if path[at] == "{":
        close = path.find("}", at)
        after = path[close + 1 : close + 2]
        if close > at + 1 and after != "" and after not in PATH_STOPS and not after.isspace():
            end = close + 1
    while end < len(path) and path[end] not in PATH_STOPS and not path[end].isspace():
        end += 1
    return end


def path_token(path: str, at: int) -> tuple[str, str, int]:
    ch = path[at]
    if ch in "\"'":
        close = path.find(ch, at + 1)
        if close >= 0:
            return path[at : close + 1], "", close + 1
    if path.startswith(("::", "//", "..", "()", "!="), at):
        return path[at : at + 2], "", at + 2
    if ch in PATH_MARKS or ch == "!":
        return ch, "", at + 1
    if ch.isspace():
        end = at
        while end < len(path) and path[end].isspace():
            end += 1
        return "", "", end
    end = bare_tag_end(path, at)
    return "", path[at:end], end


def qualified_tag(tag: str, namespaces: dict[str, str], is_key: bool) -> str:
    if ":" in tag:
        prefix, _, name = tag.partition(":")
        if prefix not in namespaces:
            raise SyntaxError(f"prefix {prefix!r} not found in prefix map")
        return "{" + namespaces[prefix] + "}" + name
    default = namespaces.get("", "")
    return tag if default == "" or is_key else "{" + default + "}" + tag


def path_tokens(path: str, namespaces: dict[str, str]) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    is_key = False
    at = 0
    while at < len(path):
        op, tag, at = path_token(path, at)
        if op == "!":
            continue
        if tag != "" and not tag.startswith("{"):
            tokens.append(("", qualified_tag(tag, namespaces, is_key)))
            is_key = False
        else:
            tokens.append((op, tag))
            is_key = op == "@"
    return tokens


class Step:
    def __init__(self, kind: str, tag: str = "", value: str = "", negated: bool = False, index: int = 0) -> None:
        self.kind: str = kind
        self.tag: str = tag
        self.value: str = value
        self.negated: bool = negated
        self.index: int = index


def is_index(text: str) -> bool:
    return text.removeprefix("-").isdecimal()


def offset_from_last(text: str) -> int:
    try:
        index = int(text) - 1
    except ValueError:
        raise SyntaxError("unsupported expression") from None
    if index > -2:
        raise SyntaxError("XPath offset from last() must be negative")
    return index


def index_step(signature: str, given: list[str]) -> Step:
    if signature == "-":
        index = int(given[0]) - 1
        if index < 0:
            raise SyntaxError("XPath position >= 1 expected")
        return Step("index", index=index)
    if given[0] != "last":
        raise SyntaxError("unsupported function")
    return Step("index", index=offset_from_last(given[2]) if signature == "-()-" else -1)


def predicate_step(signature: str, given: list[str]) -> Step:
    negated = "!=" in signature
    if signature == "@-":
        return Step("key", given[1])
    if signature in ("@-='", "@-!='"):
        return Step("key-value", given[1], given[-1], negated)
    if signature == "-" and not is_index(given[0]):
        return Step("child", bare_tag(given[0]))
    if signature in (".='", ".!='") or (signature in ("-='", "-!='") and not is_index(given[0])):
        return Step("text", bare_tag(given[0]) or given[0], given[-1], negated)
    if signature in ("-", "-()", "-()-"):
        return index_step(signature, given)
    raise SyntaxError("invalid predicate")


def read_predicate(tokens: list[tuple[str, str]], start: int, steps: inout[list[Step]]) -> int:
    signature = ""
    given: list[str] = []
    at = start
    while at < len(tokens) and tokens[at][0] != "]":
        op, tag = tokens[at]
        at += 1
        if op == "" and tag == "":
            continue
        if op.startswith(("'", '"')):
            signature += "'"
            given.append(op[1:-1])
        else:
            signature += op if op != "" else "-"
            given.append(tag)
    if at == len(tokens):
        raise SyntaxError("invalid path")
    steps.append(predicate_step(signature, given))
    return at + 1


def bare_tag(tag: str) -> str:
    return tag if tag == "{}*" else tag.removeprefix("{}")


def read_step(tokens: list[tuple[str, str]], at: int, steps: inout[list[Step]]) -> int:
    op, tag = tokens[at]
    if op == "[":
        return read_predicate(tokens, at + 1, steps)
    if op == "//":
        if at + 1 == len(tokens):
            raise SyntaxError("invalid path")
        following, name = tokens[at + 1]
        if following not in ("*", ""):
            raise SyntaxError("invalid descendant")
        steps.append(Step("//", "*" if following == "*" else bare_tag(name)))
        return at + 2
    if op not in ("", "*", ".", ".."):
        raise KeyError(op)
    steps.append(Step("/" if op == "" else op, bare_tag(tag)))
    return at + 1


def path_steps(path: str, namespaces: dict[str, str]) -> list[Step]:
    full = path + "*" if path.endswith("/") else path
    if full.startswith("/"):
        raise SyntaxError("cannot use absolute path on element")
    tokens = path_tokens(full, namespaces)
    steps: list[Step] = []
    at = 0
    while at < len(tokens):
        at = read_step(tokens, at, steps)
        if at < len(tokens) and tokens[at][0] == "/":
            at += 1
    return steps


def fits(tag: str, pattern: str) -> bool:
    if pattern == "{*}*":
        return tag != ""
    if pattern == "{}*":
        return tag != "" and not tag.startswith("{")
    if pattern.startswith("{*}"):
        return tag == pattern[3:] or tag.endswith(pattern[2:])
    if pattern.endswith("}*"):
        return tag.startswith(pattern[:-1])
    return tag == pattern
