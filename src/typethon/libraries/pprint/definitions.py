from __future__ import annotations

from typing import TypeVar

from typethon import inout, own

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")


class Node:
    def __init__(self, kind: str, shown: str, items: own[list[Node]]) -> None:
        self.kind: str = kind
        self.shown: str = shown
        self.items: list[Node] = items
        self.names: list[str] = []
        self.text: str = ""
        self.data: bytes = b""


def node_of(value: T, sort: bool) -> Node:
    return ttw__native_pprint_node(
        value,
        sort,
        any_node,
        bytes_node,
        class_node,
        counter_node,
        deque_node,
        dict_node,
        enum_dict_node,
        frozenset_node,
        kept,
        leaf_node,
        list_node,
        number_node,
        optional_node,
        ordered_node,
        part_of,
        relabeled,
        set_node,
        text_node,
        tuple_node,
        varied_node,
    )


def part_of(value: T, sort: bool) -> Node:
    return node_of(value, sort)


def kept(node: own[Node]) -> Node:
    return node


def relabeled(node: own[Node], kind: str, shown: str) -> Node:
    node.kind = kind
    node.shown = shown
    return node


def leaf_node(shown: str) -> Node:
    return Node("leaf", shown, [])


def number_node(shown: str) -> Node:
    return Node("int", shown, [])


def text_node(shown: str, text: str) -> Node:
    made = Node("str", shown, [])
    made.text = text
    return made


def bytes_node(shown: str, data: bytes) -> Node:
    made = Node("bytes", shown, [])
    made.data = data
    return made


def tuple_node(items: own[list[Node]]) -> Node:
    return Node("tuple", "()", items)


def class_node(shown: str, names: own[list[str]], items: own[list[Node]]) -> Node:
    made = Node("class", shown, items)
    made.names = names
    return made


def optional_node(value: T | None, sort: bool) -> Node:
    if value is None:
        return leaf_node("None")
    return node_of(value, sort)


def any_node(value: T, sort: bool) -> Node:
    if isinstance(value, dict):
        return dict_node(value, sort)
    if isinstance(value, list):
        return list_node(value, sort)
    if isinstance(value, str):
        return node_of(value, sort)
    if isinstance(value, bool):
        return leaf_node(repr(value))
    if isinstance(value, int):
        return number_node(repr(value))
    return leaf_node(repr(value))


def list_node(values: list[T], sort: bool) -> Node:
    return Node("list", "[]", [node_of(value, sort) for value in values])


def varied_node(values: tuple[T, ...], sort: bool) -> Node:
    return Node("tuple", "()", [node_of(value, sort) for value in values])


def set_node(shown: str, values: set[T], sort: bool) -> Node:
    return Node("set", shown, [node_of(value, sort) for value in sorted(values)])


def frozenset_node(shown: str, values: frozenset[T], sort: bool) -> Node:
    return Node("frozenset", shown, [node_of(value, sort) for value in sorted(values)])


def entries(data: dict[K, V], keys: list[K], sort: bool) -> Node:
    items: list[Node] = []
    for key in keys:
        items.append(node_of(key, sort))
        items.append(node_of(data[key], sort))
    return Node("dict", "{}", items)


def dict_node(data: dict[K, V], sort: bool) -> Node:
    if sort:
        return entries(data, sorted(data), sort)
    return entries(data, [key for key in data], sort)


def enum_dict_node(data: dict[K, V], sort: bool) -> Node:
    if sort:
        return entries(data, sorted(data, key=lambda key: key.value), sort)
    return entries(data, [key for key in data], sort)


def ordered_node(shown: str, data: dict[K, V], sort: bool) -> Node:
    rows: list[Node] = []
    for key in data:
        rows.append(tuple_node([node_of(key, sort), node_of(data[key], sort)]))
    return Node("OrderedDict", shown, [Node("list", "[]", rows)])


def counter_node(shown: str, counts: dict[K, int], sort: bool) -> Node:
    pairs: list[tuple[K, int]] = []
    for key, count in counts.items():
        pairs.append((key, count))
    items: list[Node] = []
    for key, count in sorted(pairs, key=lambda pair: pair[1], reverse=True):
        items.append(node_of(key, sort))
        items.append(number_node(repr(count)))
    return Node("Counter", shown, items)


def deque_node(shown: str, values: list[T], limit: int | None, sort: bool) -> Node:
    made = Node("deque", shown, [node_of(value, sort) for value in values])
    if limit is not None:
        made.names.append(repr(limit))
    return made


def readable(node: Node) -> bool:
    if node.kind in ("list", "tuple", "dict"):
        return all(readable(item) for item in node.items)
    return node.shown != "" and not node.shown.startswith("<")


def word_parts(line: str) -> list[str]:
    parts: list[str] = []
    word = ""
    spaced = False
    for ch in line:
        if spaced and not ch.isspace():
            parts.append(word)
            word = ""
        word += ch
        spaced = ch.isspace()
    parts.append(word)
    return parts


def word_chunks(line: str, width: int, spare: int, chunks: inout[list[str]]) -> None:
    parts = word_parts(line)
    current = ""
    for j, part in enumerate(parts):
        limit = width - spare if j == len(parts) - 1 else width
        candidate = current + part
        if len(repr(candidate)) <= limit:
            current = candidate
            continue
        if current != "":
            chunks.append(repr(current))
        current = part
    if current != "":
        chunks.append(repr(current))


def text_chunks(text: str, width: int, spare: int) -> list[str]:
    chunks: list[str] = []
    lines = text.splitlines(True)
    for i, line in enumerate(lines):
        left = spare if i == len(lines) - 1 else 0
        shown = repr(line)
        if len(shown) <= width - left:
            chunks.append(shown)
        else:
            word_chunks(line, width, left, chunks)
    return chunks


def byte_chunks(data: bytes, width: int, spare: int) -> list[str]:
    chunks: list[str] = []
    current = b""
    last = len(data) // 4 * 4
    for i in range(0, len(data), 4):
        part = data[i : i + 4]
        candidate = current + part
        if len(repr(candidate)) <= (width - spare if i == last else width):
            current = candidate
            continue
        if len(current) > 0:
            chunks.append(repr(current))
        current = part
    if len(current) > 0:
        chunks.append(repr(current))
    return chunks


class PrettyPrinter:
    def __init__(
        self,
        indent: int = 1,
        width: int = 80,
        depth: int | None = None,
        *,
        compact: bool = False,
        sort_dicts: bool = True,
        underscore_numbers: bool = False,
    ) -> None:
        if indent < 0:
            raise ValueError("indent must be >= 0")
        if depth is not None and depth <= 0:
            raise ValueError("depth must be > 0")
        if width == 0:
            raise ValueError("width must be != 0")
        self._depth: int = 0 if depth is None else depth
        self._indent_per_level: int = indent
        self._width: int = width
        self._compact: bool = compact
        self._sort_dicts: bool = sort_dicts
        self._underscore_numbers: bool = underscore_numbers

    def pformat(self, value: T) -> str:
        out: list[str] = []
        self.ttw__put(node_of(value, self._sort_dicts), out, 0, 0, 0)
        return "".join(out)

    def pprint(self, value: T) -> None:
        print(self.pformat(value))

    def isreadable(self, value: T) -> bool:
        return readable(node_of(value, self._sort_dicts))

    def isrecursive(self, value: T) -> bool:
        return False

    def ttw__number(self, shown: str) -> str:
        return f"{int(shown):_d}" if self._underscore_numbers else shown

    def ttw__short(self, node: Node, level: int) -> str:
        if node.kind == "int":
            return self.ttw__number(node.shown)
        if node.kind not in ("list", "tuple", "dict") or len(node.items) == 0:
            return node.shown
        parts = "..." if 0 < self._depth <= level else self.ttw__short_parts(node, level + 1)
        if node.kind == "list":
            return f"[{parts}]"
        if node.kind == "dict":
            return "{" + parts + "}"
        return f"({parts},)" if len(node.items) == 1 else f"({parts})"

    def ttw__short_parts(self, node: Node, level: int) -> str:
        parts = [self.ttw__short(item, level) for item in node.items]
        if node.kind != "dict":
            return ", ".join(parts)
        return ", ".join([f"{parts[i]}: {parts[i + 1]}" for i in range(0, len(parts), 2)])

    def ttw__spaces(self) -> str:
        return " " * (self._indent_per_level - 1)

    def ttw__put(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        shown = self.ttw__short(node, level)
        if len(shown) <= self._width - indent - allowance or node.kind in ("leaf", "int"):
            out.append(shown)
        elif node.kind in ("str", "bytes"):
            self.ttw__put_chunks(node, out, indent, allowance, level + 1)
        elif node.kind in ("dict", "class"):
            self.ttw__put_named(node, out, indent, allowance, level + 1)
        elif node.kind in ("list", "tuple", "set", "frozenset"):
            self.ttw__put_row(node, out, indent, allowance, level + 1)
        elif len(node.items) == 0 or (node.kind == "OrderedDict" and len(node.items[0].items) == 0):
            out.append(node.shown)
        else:
            self.ttw__put_collection(node, out, indent, allowance, level + 1)

    def ttw__put_chunks(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        wrapped = 1 if level == 1 else 0
        width, spare = self._width - indent - wrapped, allowance + wrapped
        if node.kind == "bytes" and len(node.data) <= 4:
            out.append(node.shown)
            return
        if node.kind == "bytes":
            chunks = byte_chunks(node.data, width, spare)
        else:
            chunks = text_chunks(node.text, width, spare)
        text = ("\n" + " " * (indent + wrapped)).join(chunks)
        bare = len(chunks) < 2 and node.kind == "str"
        out.append(f"({text})" if wrapped == 1 and not bare else text if len(chunks) > 0 else node.shown)

    def ttw__put_named(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        if node.kind == "dict":
            out.append("{" + self.ttw__spaces())
            self.ttw__put_entries(node.items, out, indent, allowance + 1, level)
            out.append("}")
            return
        name = node.shown.partition("(")[0].rpartition(".")[2]
        out.append(name + "(")
        self.ttw__put_fields(node, out, indent + len(name) + 1, allowance, level)
        out.append(")")

    def ttw__put_entries(
        self, items: list[Node], out: inout[list[str]], indent: int, allowance: int, level: int
    ) -> None:
        inner = indent + self._indent_per_level
        for i in range(0, len(items), 2):
            last = i == len(items) - 2
            key = self.ttw__short(items[i], level)
            out.append(key + ": ")
            self.ttw__put(items[i + 1], out, inner + len(key) + 2, allowance if last else 1, level)
            if not last:
                out.append(",\n" + " " * inner)

    def ttw__put_fields(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        for i, name in enumerate(node.names):
            last = i == len(node.names) - 1
            out.append(name + "=")
            self.ttw__put(node.items[i], out, indent + len(name) + 1, allowance if last else 1, level)
            if not last:
                out.append(",\n" + " " * indent)

    def ttw__put_row(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        if len(node.items) == 0 and node.kind in ("set", "frozenset"):
            out.append(node.shown)
            return
        opening, closing = "[", "]"
        if node.kind == "tuple":
            opening, closing = "(", ",)" if len(node.items) == 1 else ")"
        elif node.kind == "set":
            opening, closing = "{", "}"
        elif node.kind == "frozenset":
            opening, closing = "frozenset({", "})"
        out.append(opening)
        self.ttw__put_items(node.items, out, indent + len(opening) - 1, allowance + len(closing), level)
        out.append(closing)

    def ttw__put_items(self, items: list[Node], out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        inner = indent + self._indent_per_level
        out.append(self.ttw__spaces())
        delimnl = ",\n" + " " * inner
        delim = ""
        width, max_width = self._width - inner + 1, self._width - inner + 1
        for i in range(len(items)):
            last = i == len(items) - 1
            if last:
                width, max_width = width - allowance, max_width - allowance
            if self._compact:
                shown = self.ttw__short(items[i], level)
                size = len(shown) + 2
                if width < size:
                    width = max_width
                    delim = delimnl if delim != "" else ""
                if width >= size:
                    width -= size
                    out.append(delim + shown)
                    delim = ", "
                    continue
            out.append(delim)
            delim = delimnl
            self.ttw__put(items[i], out, inner, allowance if last else 1, level)

    def ttw__put_collection(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        inner = indent + len(node.kind) + 1
        out.append(node.kind + "(")
        if node.kind == "OrderedDict":
            self.ttw__put(node.items[0], out, inner, allowance + 1, level)
        elif node.kind == "Counter":
            out.append("{" + self.ttw__spaces())
            self.ttw__put_entries(node.items, out, inner, allowance + 2, level)
            out.append("}")
        elif node.kind == "defaultdict":
            factory = node.shown.partition("(")[2].partition(", {")[0]
            out.append(f"{factory},\n{' ' * inner}{{{self.ttw__spaces()}")
            self.ttw__put_entries(node.items, out, inner, allowance + 2, level)
            out.append("}")
        elif node.kind == "ChainMap":
            self.ttw__put_maps(node.items, out, inner, allowance + 1, level)
        else:
            self.ttw__put_deque(node, out, inner, allowance + 2, level)
        out.append(")")

    def ttw__put_maps(self, items: list[Node], out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        for i in range(len(items)):
            last = i == len(items) - 1
            self.ttw__put(items[i], out, indent, allowance if last else 1, level)
            if not last:
                out.append(",\n" + " " * indent)

    def ttw__put_deque(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        limited = len(node.names) > 0
        out.append("[")
        self.ttw__put_items(node.items, out, indent, 2 if limited else allowance, level)
        out.append("]")
        if limited:
            out.append(f",\n{' ' * indent}maxlen={self.ttw__number(node.names[0])}")


def pformat(
    value: T,
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    *,
    compact: bool = False,
    sort_dicts: bool = True,
    underscore_numbers: bool = False,
) -> str:
    printer = PrettyPrinter(
        indent, width, depth, compact=compact, sort_dicts=sort_dicts, underscore_numbers=underscore_numbers
    )
    return printer.pformat(value)


def pprint(
    value: T,
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    *,
    compact: bool = False,
    sort_dicts: bool = True,
    underscore_numbers: bool = False,
) -> None:
    printer = PrettyPrinter(
        indent, width, depth, compact=compact, sort_dicts=sort_dicts, underscore_numbers=underscore_numbers
    )
    printer.pprint(value)


def pp(
    value: T,
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    *,
    compact: bool = False,
    sort_dicts: bool = False,
    underscore_numbers: bool = False,
) -> None:
    printer = PrettyPrinter(
        indent, width, depth, compact=compact, sort_dicts=sort_dicts, underscore_numbers=underscore_numbers
    )
    printer.pprint(value)


def saferepr(value: T) -> str:
    return PrettyPrinter().ttw__short(node_of(value, True), 0)


def isreadable(value: T) -> bool:
    return readable(node_of(value, True))


def isrecursive(value: T) -> bool:
    return False


__all__ = ["PrettyPrinter", "isreadable", "isrecursive", "pformat", "pp", "pprint", "saferepr"]
