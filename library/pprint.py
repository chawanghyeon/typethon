from typing import Self

from _outlet import Outlet
from typethon import inout, own

__all__ = ["PrettyPrinter", "isreadable", "isrecursive", "pformat", "pp", "pprint", "saferepr"]


class Node:
    def __init__(self, kind: str, shown: str) -> None:
        self.kind: str = kind
        self.shown: str = shown
        self.items: list[Node] = []
        self.names: list[str] = []
        self.text: str = ""
        self.data: bytes = b""


class Maker:
    def __init__(self, sorts: bool) -> None:
        self.sorts: bool = sorts
        self.open: list[Node] = [Node("", "")]

    def add(self: inout[Self], node: own[Node]) -> None:
        self.open[-1].items.append(node)

    def start(self: inout[Self], kind: str, shown: str) -> None:
        self.open.append(Node(kind, shown))

    def end(self: inout[Self]) -> None:
        self.add(self.open.pop())

    def leaf(self: inout[Self], shown: str) -> None:
        self.add(Node("leaf", shown))

    def on_none(self: inout[Self]) -> None:
        self.leaf("None")

    def on_bool(self: inout[Self], value: bool) -> None:
        self.leaf("True" if value else "False")

    def on_int(self: inout[Self], value: int) -> None:
        self.add(Node("int", repr(value)))

    def on_float(self: inout[Self], value: float) -> None:
        self.leaf(repr(value))

    def on_str(self: inout[Self], value: str) -> None:
        made = Node("str", repr(value))
        made.text = value
        self.add(made)

    def on_bytes(self: inout[Self], value: bytes) -> None:
        made = Node("bytes", repr(value))
        made.data = value
        self.add(made)

    def on_bytearray(self: inout[Self], value: bytearray) -> None:
        made = Node("bytearray", repr(value))
        made.data = value.seen()
        self.add(made)

    def each[L](self: inout[Self], items: L) -> None:
        for item in items:
            raw_visit(self, item)

    def on_list[L](self: inout[Self], items: L) -> None:
        self.start("list", "[]")
        self.each(items)
        self.end()

    def on_tuple[L](self: inout[Self], items: L) -> None:
        self.start("tuple", "()")
        self.each(items)
        self.end()

    def on_parts(self: inout[Self]) -> None:
        self.start("tuple", "()")

    def on_part(self: inout[Self], at: int) -> None:
        return

    def on_parts_end(self: inout[Self], count: int) -> None:
        self.end()

    def on_keys(self: inout[Self], order: str) -> str:
        self.start("dict", "{}")
        return "".join([f"{key};" for key in sorted(key_list(order))]) if self.sorts else order

    def on_key(self: inout[Self], order: str, key: str) -> None:
        self.on_str(key)

    def on_keys_end(self: inout[Self], order: str) -> None:
        self.end()

    def on_record[T](self: inout[Self], value: T) -> None:
        self.leaf(repr(value))

    def on_enum[T](self: inout[Self], value: T) -> None:
        self.leaf(repr(value))

    def on_dataclass[T](self: inout[Self], value: T) -> None:
        self.start("class", repr(value))
        raw_fields(self, value)
        self.end()

    def on_field(self: inout[Self], name: str) -> None:
        self.open[-1].names.append(name)

    def on_set[L](self: inout[Self], items: L) -> None:
        self.start("set", repr(items))
        self.in_order(items)
        self.end()

    def on_frozenset[L](self: inout[Self], items: L) -> None:
        self.start("frozenset", repr(items))
        self.in_order(items)
        self.end()

    def in_order[L](self: inout[Self], items: L) -> None:
        for item in items:
            if raw_orders(item):
                self.each(sorted(items))
            else:
                self.each(items)
                sort_nodes(self.open[-1].items, 1)
            return

    def entries[D](self: inout[Self], table: D, sorts: bool) -> None:
        for key in table:
            if raw_orders(key):
                if sorts:
                    for one in sorted(table):
                        raw_visit(self, one)
                        raw_visit(self, raw_at(table.values_at, table.find(one, raw_hash(one))))
                    return
            break
        for key, item in table.items():
            raw_visit(self, key)
            raw_visit(self, item)
        if sorts:
            sort_nodes(self.open[-1].items, 2)

    def on_dict[D](self: inout[Self], table: D) -> None:
        self.start("dict", "{}")
        self.entries(table, self.sorts)
        self.end()

    def on_OrderedDict[D](self: inout[Self], table: D) -> None:
        self.start("OrderedDict", repr(table))
        self.start("list", "[]")
        for key, item in table.items():
            self.start("tuple", "()")
            raw_visit(self, key)
            raw_visit(self, item)
            self.end()
        self.end()
        self.end()

    def on_defaultdict[D](self: inout[Self], table: D) -> None:
        self.start("defaultdict", repr(table))
        self.entries(table, self.sorts)
        self.end()

    def on_Counter[D](self: inout[Self], table: D) -> None:
        self.start("Counter", repr(table))
        for key, count in table.most_common():
            raw_visit(self, key)
            self.on_int(count)
        self.end()

    def on_deque[L](self: inout[Self], items: L) -> None:
        self.start("deque", repr(items))
        limit = items.maxlen
        if limit is not None:
            self.open[-1].names.append(repr(limit))
        self.each(items)
        self.end()

    def on_ChainMap[D](self: inout[Self], table: D) -> None:
        self.start("ChainMap", repr(table))
        self.each(table.maps)
        self.end()

    def on_Any(self: inout[Self], x: Any) -> None:
        value = x.value
        if isinstance(value, str):
            self.on_str(value)
        elif isinstance(value, Held[dict[str, Any]]):
            self.on_dict(value.read())
        elif isinstance(value, Held[list[Any]]):
            self.on_list(value.read())
        elif isinstance(value, bool):
            self.on_bool(value)
        elif isinstance(value, int):
            self.on_int(value)
        elif isinstance(value, float):
            self.on_float(value)
        elif value is None:
            self.on_none()
        elif isinstance(value, Held[Kept]):
            self.leaf(value.read().shown())
        else:
            self.on_tuple(value)

    def on_other[T](self: inout[Self], value: T) -> None:
        self.leaf(repr(value))


def rank_of(node: Node) -> tuple[str, float, str]:
    if node.kind == "str":
        return ("str", 0.0, node.text)
    if node.kind == "int":
        return ("int", float(node.shown), "")
    if node.shown == "None":
        return ("NoneType", 0.0, "")
    if node.shown in ("True", "False"):
        return ("int", float(node.shown == "True"), "")
    return (node.kind, 0.0, "")


def sort_nodes(items: inout[list[Node]], step: int) -> None:
    rows: list[tuple[tuple[str, float, str], int]] = []
    for at in range(0, len(items), step):
        rows.append((rank_of(items[at]), at))
    rows.sort()
    left: list[Node | None] = []
    while items:
        left.append(items.pop())
    left.reverse()
    for _, at in rows:
        for one in range(at, at + step):
            node, left[one] = left[one], None
            if node is not None:
                items.append(node)


def node_of[T](value: T, sorts: bool) -> Node:
    maker = Maker(sorts)
    raw_visit(maker, value)
    return maker.open[0].items.pop()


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


class Style:
    def __init__(self, indent: int, width: int, depth: int | None, flags: tuple[bool, bool, bool]) -> None:
        if indent < 0:
            raise ValueError("indent must be >= 0")
        if depth is not None and depth <= 0:
            raise ValueError("depth must be > 0")
        if width == 0:
            raise ValueError("width must be != 0")
        self.__depth: int = 0 if depth is None else depth
        self.__indent: int = indent
        self.__width: int = width
        self.__compact: bool = flags[0]
        self.__sorts: bool = flags[1]
        self.__splits: bool = flags[2]

    def whole[T](self, value: T) -> str:
        out: list[str] = []
        self.put(node_of(value, self.__sorts), out, 0, 0, 0)
        return "".join(out)

    def is_plain[T](self, value: T) -> bool:
        return readable(node_of(value, self.__sorts))

    def number(self, shown: str) -> str:
        return f"{int(shown):_d}" if self.__splits else shown

    def short(self, node: Node, level: int) -> str:
        if node.kind == "int":
            return self.number(node.shown)
        if node.kind not in ("list", "tuple", "dict") or len(node.items) == 0:
            return node.shown
        parts = "..." if 0 < self.__depth <= level else self.short_parts(node, level + 1)
        if node.kind == "list":
            return f"[{parts}]"
        if node.kind == "dict":
            return "{" + parts + "}"
        return f"({parts},)" if len(node.items) == 1 else f"({parts})"

    def short_parts(self, node: Node, level: int) -> str:
        parts = [self.short(item, level) for item in node.items]
        if node.kind != "dict":
            return ", ".join(parts)
        return ", ".join([f"{parts[i]}: {parts[i + 1]}" for i in range(0, len(parts), 2)])

    def spaces(self) -> str:
        return " " * (self.__indent - 1)

    def put(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        shown = self.short(node, level)
        if len(shown) <= self.__width - indent - allowance or node.kind in ("leaf", "int"):
            out.append(shown)
        elif node.kind == "bytearray":
            out.append("bytearray(")
            self.put_chunks(node, out, indent + 10, allowance + 1, level + 2)
            out.append(")")
        elif node.kind in ("str", "bytes"):
            self.put_chunks(node, out, indent, allowance, level + 1)
        elif node.kind in ("dict", "class"):
            self.put_named(node, out, indent, allowance, level + 1)
        elif node.kind in ("list", "tuple", "set", "frozenset"):
            self.put_row(node, out, indent, allowance, level + 1)
        elif len(node.items) == 0 or (node.kind == "OrderedDict" and len(node.items[0].items) == 0):
            out.append(node.shown)
        else:
            self.put_collection(node, out, indent, allowance, level + 1)

    def put_chunks(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        wrapped = 1 if level == 1 else 0
        width, spare = self.__width - indent - wrapped, allowance + wrapped
        if node.kind != "str" and len(node.data) <= 4:
            out.append(repr(node.data))
            return
        if node.kind != "str":
            chunks = byte_chunks(node.data, width, spare)
        else:
            chunks = text_chunks(node.text, width, spare)
        text = ("\n" + " " * (indent + wrapped)).join(chunks)
        bare = len(chunks) < 2 and node.kind == "str"
        out.append(f"({text})" if wrapped == 1 and not bare else text if len(chunks) > 0 else node.shown)

    def put_named(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        if node.kind == "dict":
            out.append("{" + self.spaces())
            self.put_entries(node.items, out, indent, allowance + 1, level)
            out.append("}")
            return
        name = node.shown.partition("(")[0].rpartition(".")[2]
        out.append(name + "(")
        self.put_fields(node, out, indent + len(name) + 1, allowance, level)
        out.append(")")

    def put_entries(
        self, items: list[Node], out: inout[list[str]], indent: int, allowance: int, level: int
    ) -> None:
        inner = indent + self.__indent
        for i in range(0, len(items), 2):
            last = i == len(items) - 2
            key = self.short(items[i], level)
            out.append(key + ": ")
            self.put(items[i + 1], out, inner + len(key) + 2, allowance if last else 1, level)
            if not last:
                out.append(",\n" + " " * inner)

    def put_fields(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        for i, name in enumerate(node.names):
            last = i == len(node.names) - 1
            out.append(name + "=")
            self.put(node.items[i], out, indent + len(name) + 1, allowance if last else 1, level)
            if not last:
                out.append(",\n" + " " * indent)

    def put_row(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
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
        self.put_items(node.items, out, indent + len(opening) - 1, allowance + len(closing), level)
        out.append(closing)

    def put_items(self, items: list[Node], out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        inner = indent + self.__indent
        out.append(self.spaces())
        delimnl = ",\n" + " " * inner
        delim = ""
        width, max_width = self.__width - inner + 1, self.__width - inner + 1
        for i in range(len(items)):
            last = i == len(items) - 1
            if last:
                width, max_width = width - allowance, max_width - allowance
            if self.__compact:
                shown = self.short(items[i], level)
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
            self.put(items[i], out, inner, allowance if last else 1, level)

    def put_collection(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        inner = indent + len(node.kind) + 1
        out.append(node.kind + "(")
        if node.kind == "OrderedDict":
            self.put(node.items[0], out, inner, allowance + 1, level)
        elif node.kind == "Counter":
            out.append("{" + self.spaces())
            self.put_entries(node.items, out, inner, allowance + 2, level)
            out.append("}")
        elif node.kind == "defaultdict":
            factory = node.shown.partition("(")[2].partition(", {")[0]
            out.append(f"{factory},\n{' ' * inner}{{{self.spaces()}")
            self.put_entries(node.items, out, inner, allowance + 2, level)
            out.append("}")
        elif node.kind == "ChainMap":
            self.put_maps(node.items, out, inner, allowance + 1, level)
        else:
            self.put_deque(node, out, inner, allowance + 2, level)
        out.append(")")

    def put_maps(self, items: list[Node], out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        for i in range(len(items)):
            last = i == len(items) - 1
            self.put(items[i], out, indent, allowance if last else 1, level)
            if not last:
                out.append(",\n" + " " * indent)

    def put_deque(self, node: Node, out: inout[list[str]], indent: int, allowance: int, level: int) -> None:
        limited = len(node.names) > 0
        out.append("[")
        self.put_items(node.items, out, indent, 2 if limited else allowance, level)
        out.append("]")
        if limited:
            out.append(f",\n{' ' * indent}maxlen={self.number(node.names[0])}")


class PrettyPrinter:
    def __init__(
        self,
        indent: int = 1,
        width: int = 80,
        depth: int | None = None,
        stream: int | None = None,
        *,
        compact: bool = False,
        sort_dicts: bool = True,
        underscore_numbers: bool = False,
    ) -> None:
        self.__style: Style = Style(indent, width, depth, (compact, sort_dicts, underscore_numbers))
        self.__outlet: Outlet = Outlet(-1 if stream is None else stream)

    def pformat[T](self, object: T) -> str:
        return self.__style.whole(object)

    def pprint[T](self, object: T) -> None:
        self.__outlet.put(self.__style.whole(object) + "\n")

    def isreadable[T](self, object: T) -> bool:
        return self.__style.is_plain(object)

    def isrecursive[T](self, object: T) -> bool:
        return False


def PrettyPrinter__stream[F: TextIO](
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    *,
    stream: inout[F],
    compact: bool = False,
    sort_dicts: bool = True,
    underscore_numbers: bool = False,
) -> PrettyPrinter:
    return PrettyPrinter(
        indent,
        width,
        depth,
        stream.sunk(),
        compact=compact,
        sort_dicts=sort_dicts,
        underscore_numbers=underscore_numbers,
    )


def pformat[T](
    object: T,
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    *,
    compact: bool = False,
    sort_dicts: bool = True,
    underscore_numbers: bool = False,
) -> str:
    return Style(indent, width, depth, (compact, sort_dicts, underscore_numbers)).whole(object)


def pprint[T](
    object: T,
    stream: None = None,
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    *,
    compact: bool = False,
    sort_dicts: bool = True,
    underscore_numbers: bool = False,
) -> None:
    print(Style(indent, width, depth, (compact, sort_dicts, underscore_numbers)).whole(object))


def pprint__stream[T, F: TextIO](
    object: T,
    stream: inout[F],
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    *,
    compact: bool = False,
    sort_dicts: bool = True,
    underscore_numbers: bool = False,
) -> None:
    Outlet(stream.sunk()).put(Style(indent, width, depth, (compact, sort_dicts, underscore_numbers)).whole(object) + "\n")


def pp[T](
    object: T,
    stream: None = None,
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    *,
    compact: bool = False,
    sort_dicts: bool = False,
    underscore_numbers: bool = False,
) -> None:
    print(Style(indent, width, depth, (compact, sort_dicts, underscore_numbers)).whole(object))


def pp__stream[T, F: TextIO](
    object: T,
    stream: inout[F],
    indent: int = 1,
    width: int = 80,
    depth: int | None = None,
    *,
    compact: bool = False,
    sort_dicts: bool = False,
    underscore_numbers: bool = False,
) -> None:
    Outlet(stream.sunk()).put(Style(indent, width, depth, (compact, sort_dicts, underscore_numbers)).whole(object) + "\n")


def saferepr[T](object: T) -> str:
    return Style(1, 80, None, (False, True, False)).short(node_of(object, True), 0)


def isreadable[T](object: T) -> bool:
    return readable(node_of(object, True))


def isrecursive[T](object: T) -> bool:
    return False
