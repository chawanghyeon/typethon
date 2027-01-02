from collections.abc import Iterator
from typing import Final, Self

from _xml_parts import (
    AMPLIFIED,
    AMPLIFIED_FROM,
    AMPLIFIED_MOST,
    Attribute,
    BINARY,
    DUPLICATE,
    INVALID,
    NO_ELEMENT,
    PREDEFINED,
    ParseError,
    Prolog,
    Tag,
    UNBOUND,
    UNCLOSED,
    UNDEFINED,
    XML_SPACE,
    binding_problem,
    check_epilogue,
    closing_end,
    comment_end,
    document_text,
    escaped_html_value,
    escaped_text,
    escaped_value,
    fail,
    fail_saying,
    mark_width,
    numbered,
    one_line_end,
    other_instruction_end,
    read_prolog,
    read_tag,
    reference_end,
    run_end,
    section_end,
    section_start,
)
from _xml_paths import Step, fits, is_plain_path, path_steps
from typethon import borrow, inout, own

__all__ = [
    "PI",
    "XML",
    "XMLID",
    "Attributes",
    "Comment",
    "Element",
    "ElementTree",
    "ParseError",
    "ProcessingInstruction",
    "SubElement",
    "dump",
    "fromstring",
    "fromstringlist",
    "indent",
    "iterparse",
    "parse",
    "register_namespace",
    "tostring",
    "tostringlist",
]
__lacks__ = {
    "QName": "write the name as a text, `{uri}name`",
    "XMLParser": "read a whole document with `ET.parse` or `ET.fromstring`, or its elements one by one with `ET.iterparse`",
    "XMLPullParser": "read the elements of a document one by one with `ET.iterparse`",
    "TreeBuilder": "build the tree with `ET.Element` and `ET.SubElement`",
    "iselement": "a type tells whether a value is an element; take a parameter of type `ET.Element`",
    "canonicalize": "write `ET.tostring(element)`",
    "C14NWriterTarget": "write `ET.tostring(element)`",
}

EMPTY_TAGS: Final = (
    "area", "base", "basefont", "br", "col", "embed", "frame", "hr", "img", "input", "isindex", "link", "meta",
    "param", "plaintext", "source", "track", "wbr",
)
RAW_TAGS: Final = ("iframe", "noembed", "noframes", "plaintext", "script", "style", "xmp")
PLAIN: Final = 0
COMMENT: Final = 1
INSTRUCTION: Final = 2
PREFIXES: dict[str, str] = {
    "http://www.w3.org/XML/1998/namespace": "xml",
    "http://www.w3.org/1999/xhtml": "html",
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf",
    "http://schemas.xmlsoap.org/wsdl/": "wsdl",
    "http://www.w3.org/2001/XMLSchema": "xs",
    "http://www.w3.org/2001/XMLSchema-instance": "xsi",
    "http://purl.org/dc/elements/1.1/": "dc",
}


NUMBERS: Cell[list[int]] = cell([0])


def next_number() -> int:
    numbers = NUMBERS
    numbers.at()[0] += 1
    return numbers.at()[0]


class Parts:
    def __init__(self, tag: str, attrib: own[dict[str, str]]) -> None:
        self.number: int = next_number()
        self.tag: str = tag
        self.attrib: dict[str, str] = attrib
        self.text: str | None = None
        self.tail: str | None = None
        self.children: list[Element] = []
        self.kind: int = PLAIN


@handle
class Attributes(MutableMappingParts[str, str]):
    def __init__(self, parts: Cell[Parts]) -> None:
        self.__parts: Cell[Parts] = parts

    def __getitem__(self, key: str) -> str:
        return self.__parts.at().attrib[key]

    def __setitem__(self, key: str, value: str) -> None:
        self.__parts.at().attrib[key] = value

    def __delitem__(self, key: str) -> None:
        del self.__parts.at().attrib[key]

    def __contains__(self, key: str) -> bool:
        return key in self.__parts.at().attrib

    def __len__(self) -> int:
        return len(self.__parts.at().attrib)

    def __iter__(self) -> Iterator[str]:
        yield from [key for key in self.__parts.at().attrib]

    def __repr__(self) -> str:
        return repr(self.__parts.at().attrib)

    def __eq__(self, other: dict[str, str]) -> bool:
        return self.__parts.at().attrib == other

    def copy(self) -> dict[str, str]:
        return self.__parts.at().attrib.copy()

    def keys(self) -> Iterator[str]:
        yield from [key for key in self.__parts.at().attrib]

    def values(self) -> Iterator[str]:
        yield from list(self.__parts.at().attrib.values())

    def items(self) -> Iterator[tuple[str, str]]:
        yield from list(self.__parts.at().attrib.items())

    def get__1(self, key: str) -> str | None:
        return self[key] if key in self else None

    def get__2[D](self, key: str, default: own[D]) -> str | D:
        return self[key] if key in self else default

    def setdefault(self, key: str, value: str) -> str:
        if key not in self:
            self[key] = value
        return self[key]

    def pop__1(self, key: str) -> str:
        return self.__parts.at().attrib.pop(key)

    def pop__2[D](self, key: str, default: own[D]) -> str | D:
        if key not in self:
            return default
        return self.__parts.at().attrib.pop(key)

    def pop__none(self, key: str) -> str | None:
        return self.__parts.at().attrib.pop(key) if key in self else None

    def update_table(self, items: dict[str, str]) -> None:
        for key, value in items.items():
            self[key] = value

    def update_same(self, items: Self) -> None:
        self.update(items.copy())

    def update_rows(self, items: list[tuple[str, str]]) -> None:
        for key, value in items:
            self[key] = value

    def clear(self) -> None:
        self.__parts.at().attrib.clear()


def joined(attrib: dict[str, str] | None, extra: dict[str, str]) -> dict[str, str]:
    made: dict[str, str] = {}
    if attrib is not None:
        made.update(attrib)
    made.update(extra)
    return made


@handle
class Element:
    def __init__(self, parts: Cell[Parts]) -> None:
        self.__parts: Cell[Parts] = parts

    def __share__(self) -> Element:
        if not is_copied_deep():
            return Element(self.__parts)
        parts = raw_copy(self.held())
        parts.number = next_number()
        return Element(cell(parts))

    @inner
    def held(self) -> borrow[Parts]:
        return self.__parts.at()

    @inner
    def mark(self) -> int:
        return self.held().number

    @property
    def tag(self) -> str:
        return self.held().tag

    @tag.setter
    def tag(self, value: str) -> None:
        self.held().tag = value

    @property
    @steady
    def text(self) -> str | None:
        return self.held().text

    @text.setter
    def text(self, value: str | None) -> None:
        self.held().text = value

    @property
    @steady
    def tail(self) -> str | None:
        return self.held().tail

    @tail.setter
    def tail(self, value: str | None) -> None:
        self.held().tail = value

    @property
    def attrib(self) -> Attributes:
        return Attributes(self.__parts)

    @attrib.setter
    def attrib(self, value: dict[str, str]) -> None:
        self.held().attrib = value.copy()

    def __eq__(self, other: Element) -> bool:
        return self.mark() == other.mark()

    def __repr__(self) -> str:
        return f"<Element {self.tag!r}>"

    def makeelement(self, tag: str, attrib: dict[str, str]) -> Element:
        return made_element(tag, attrib.copy())

    def __len__(self) -> int:
        return len(self.held().children)

    def __iter__(self) -> Iterator[Element]:
        at = 0
        while at < len(self.held().children):
            yield self.held().children[at]
            at += 1

    def __child_at(self, index: int, message: str) -> int:
        size = len(self.held().children)
        at = index + size if index < 0 else index
        if at < 0 or at >= size:
            raise IndexError(message)
        return at

    def __getitem__(self, index: int) -> Element:
        return self.held().children[self.__child_at(index, "child index out of range")]

    def __setitem__(self, index: int, element: Element) -> None:
        at = self.__child_at(index, "child assignment index out of range")
        self.held().children[at] = element

    def __delitem__(self, index: int) -> None:
        at = self.__child_at(index, "child assignment index out of range")
        del self.held().children[at]

    def append(self, subelement: Element) -> None:
        self.held().children.append(subelement)

    def extend(self, elements: list[Element]) -> None:
        for one in elements:
            self.append(one)

    def insert(self, index: int, subelement: Element) -> None:
        self.held().children.insert(index, subelement)

    def remove(self, subelement: Element) -> None:
        for at in range(len(self)):
            if self[at] == subelement:
                del self[at]
                return
        raise ValueError("Element.remove(x): element not found")

    def clear(self) -> None:
        parts = self.held()
        parts.attrib.clear()
        parts.children.clear()
        parts.text = None
        parts.tail = None

    def get__1(self, key: str) -> str | None:
        return self.attrib.get(key)

    def get__2[D](self, key: str, default: own[D]) -> str | D:
        return self.attrib.get(key, default)

    def set(self, key: str, value: str) -> None:
        self.held().attrib[key] = value

    def keys(self) -> list[str]:
        return list(self.held().attrib)

    def items(self) -> list[tuple[str, str]]:
        return list(self.held().attrib.items())

    def iter(self, tag: str | None = None) -> Iterator[Element]:
        wanted = None if tag == "*" else tag
        if wanted is None or self.tag == wanted:
            yield self
        open: list[tuple[Element, int]] = [(self, 0)]
        while open:
            element, at = open.pop()
            if at < len(element):
                child = element[at]
                open.append((element, at + 1))
                if wanted is None or child.tag == wanted:
                    yield child
                open.append((child, 0))

    def itertext(self) -> Iterator[str]:
        parts: list[str] = []
        gather_text(self, parts)
        yield from parts

    def find(self, path: str, namespaces: dict[str, str] | None = None) -> Element | None:
        if is_plain_path(path) and not namespaces:
            for child in self:
                if child.tag == path:
                    return child
            return None
        found = self.findall(path, namespaces)
        return found[0] if found else None

    def findtext(self, path: str, *, namespaces: dict[str, str] | None = None) -> str | None:
        found = self.find(path, namespaces)
        return None if found is None else found.text or ""

    def findtext__default[D](
        self, path: str, default: own[D], namespaces: dict[str, str] | None = None
    ) -> str | D:
        found = self.find(path, namespaces)
        if found is None:
            return default
        return found.text or ""

    def findtext__2[D](self, path: str, default: own[D]) -> str | D:
        return self.findtext__default(path, default)

    def findtext__3[D](self, path: str, default: own[D], namespaces: dict[str, str] | None) -> str | D:
        return self.findtext__default(path, default, namespaces)

    def findall(self, path: str, namespaces: dict[str, str] | None = None) -> list[Element]:
        if is_plain_path(path) and not namespaces:
            return [child for child in self if child.tag == path]
        if path == "":
            return []
        found = [self]
        for step in path_steps(path, {} if namespaces is None else namespaces.copy()):
            found = take_step(self, step, found)
        return found

    def iterfind(self, path: str, namespaces: dict[str, str] | None = None) -> Iterator[Element]:
        yield from self.findall(path, namespaces)


def Element__made(tag: str, /, attrib: dict[str, str] | None = None, **extra: str) -> Element:
    return Element(cell(Parts(tag, joined(attrib, extra))))


def made_element(tag: str, attrib: own[dict[str, str]]) -> Element:
    return Element(cell(Parts(tag, attrib)))


def gather_text(element: Element, out: inout[list[str]]) -> None:
    if element.held().kind != PLAIN:
        return
    text = element.text
    if text:
        out.append(text)
    for child in element:
        gather_text(child, out)
        tail = child.tail
        if tail:
            out.append(tail)


def parents_of(root: Element, found: list[Element]) -> list[Element]:
    known: dict[int, Element] = {}
    for one in root.iter():
        for below in one:
            known[below.mark()] = one
    made: list[Element] = []
    seen: set[int] = set()
    for one in found:
        parent = known.get(one.mark())
        if parent is not None and parent.mark() not in seen:
            seen.add(parent.mark())
            made.append(parent)
    return made


def whole_text(element: Element) -> str:
    parts: list[str] = []
    gather_text(element, parts)
    return "".join(parts)


def meets(element: Element, step: Step) -> bool:
    if step.kind == "key":
        return step.tag in element.attrib
    if step.kind == "key-value":
        return step.tag in element.attrib and (element.attrib[step.tag] == step.value) != step.negated
    if step.kind == "child":
        return any(fits(child.tag, step.tag) for child in element)
    if step.tag == "":
        return (whole_text(element) == step.value) != step.negated
    return any(fits(child.tag, step.tag) and (whole_text(child) == step.value) != step.negated for child in element)


def by_index(root: Element, step: Step, found: list[Element]) -> list[Element]:
    above: dict[int, Element] = {}
    for one in root.iter():
        for below in one:
            above[below.mark()] = one
    picked: dict[tuple[int, str], int] = {}
    made: list[Element] = []
    for one in found:
        parent = above.get(one.mark())
        if parent is None:
            continue
        spot = (parent.mark(), one.tag)
        if spot not in picked:
            same = [child for child in parent if child.tag == one.tag]
            at = step.index + len(same) if step.index < 0 else step.index
            picked[spot] = same[at].mark() if 0 <= at < len(same) else 0
        if picked[spot] == one.mark():
            made.append(one)
    return made


def take_step(root: Element, step: Step, found: list[Element]) -> list[Element]:
    if step.kind in ("/", "*"):
        return [child for one in found for child in one if step.kind == "*" or fits(child.tag, step.tag)]
    if step.kind == "//":
        return [
            below
            for one in found
            for below in one.iter()
            if below != one and (step.tag == "*" or fits(below.tag, step.tag))
        ]
    if step.kind == "..":
        return parents_of(root, found)
    if step.kind == "index":
        return by_index(root, step, found)
    if step.kind == ".":
        return found.copy()
    return [one for one in found if meets(one, step)]


def SubElement(parent: Element, tag: str, /, attrib: dict[str, str] | None = None, **extra: str) -> Element:
    made = made_element(tag, joined(attrib, extra))
    parent.append(made)
    return made


def Comment(text: str | None = None) -> Element:
    made = made_element("", {})
    made.held().kind = COMMENT
    made.text = text
    return made


def ProcessingInstruction(target: str, text: str | None = None) -> Element:
    made = made_element("", {})
    made.held().kind = INSTRUCTION
    made.text = f"{target} {text}" if text else target
    return made


def PI(target: str, text: str | None = None) -> Element:
    return ProcessingInstruction(target, text)


def spaced(text: str) -> str:
    return text.replace("\n", " ").replace("\t", " ").replace("\r", " ")


class Builder:
    def __init__(self, text: str, prolog: own[Prolog], tells: bool) -> None:
        self.tells: bool = tells
        self.source: str = text
        self.prolog: Prolog = prolog
        self.open: list[Element] = []
        self.names: list[str] = []
        self.data: list[str] = []
        self.bound: list[str] = ["xml"]
        self.uris: dict[str, list[str]] = {"xml": [XML_SPACE]}
        self.expanded_size: int = 0
        self.marks: list[int] = []
        self.roots: list[Element] = []
        self.events: list[tuple[str, Element]] = []

    def flush(self: inout[Self]) -> None:
        if len(self.data) == 0:
            return
        text = "".join(self.data)
        self.data.clear()
        top = self.open[-1]
        if len(top.held().children) == 0:
            top.text = text
        else:
            top.held().children[-1].tail = text

    def uri_of(self, prefix: str) -> str | None:
        if prefix not in self.uris or len(self.uris[prefix]) == 0:
            return None
        return self.uris[prefix][-1]

    def bind(self: inout[Self], prefix: str, uri: str, start: int) -> None:
        problem = binding_problem(prefix, uri)
        if problem != 0:
            fail(self.source, start, problem)
        self.bound.append(prefix)
        self.uris.setdefault(prefix, []).append(uri)

    def unbind(self: inout[Self]) -> None:
        kept = self.marks.pop()
        while len(self.bound) > kept:
            self.uris[self.bound.pop()].pop()

    def expanded(self, name: str, start: int, is_key: bool) -> str:
        prefix, colon, local = name.partition(":")
        if colon == "":
            uri = None if is_key else self.uri_of("")
            return name if uri is None or uri == "" else "{" + uri + "}" + name
        uri = self.uri_of(prefix)
        if uri is None:
            fail(self.source, start, UNBOUND)
        return "{" + uri + "}" + local

    def held_entity(self: inout[Self], name: str, amp: int, start: int, in_value: bool) -> str:
        held = self.prolog.entities[name]
        if "<" in held or "&" in held:
            raise NotImplementedError(f"typethon's ElementTree does not expand the entity `{name}`, which holds markup")
        if not in_value and "]]>" in held:
            fail(self.source, amp, INVALID)
        self.expanded_size += len(held)
        size = self.expanded_size + amp
        if size >= AMPLIFIED_FROM and size > AMPLIFIED_MOST * amp:
            fail(self.source, start, AMPLIFIED)
        return spaced(held) if in_value else held

    def entity(self: inout[Self], amp: int, end: int, start: int, in_value: bool) -> str:
        if self.source[amp + 1] == "#":
            return numbered(self.source, amp, end)
        name = self.source[amp + 1 : end - 1]
        if name in PREDEFINED:
            return PREDEFINED[name]
        if name in self.prolog.entities:
            return self.held_entity(name, amp, start, in_value)
        outside = self.prolog.outside.get(name, 0)
        if outside != 0 and (in_value or outside == BINARY):
            fail(self.source, amp, outside)
        if outside == 0 and (self.prolog.standalone or not self.prolog.external):
            fail(self.source, start, UNDEFINED)
        if not in_value:
            fail_saying(self.source, amp, UNDEFINED, f"undefined entity &{name};")
        return ""

    def value_of(self: inout[Self], attribute: Attribute, start: int) -> str:
        if "&" not in attribute.value:
            return spaced(attribute.value)
        parts: list[str] = []
        at = attribute.value_at
        end = at + len(attribute.value)
        while at < end:
            amp = self.source.find("&", at, end)
            stop = end if amp < 0 else amp
            parts.append(spaced(self.source[at:stop]))
            at = stop
            if amp >= 0:
                at = self.source.find(";", amp) + 1
                parts.append(self.entity(amp, at, start, True))
        return "".join(parts)

    def read_values(self: inout[Self], tag: Tag, start: int) -> list[tuple[str, str]]:
        seen: set[str] = set()
        kept: list[tuple[str, str]] = []
        for attribute in tag.attributes:
            if attribute.name in seen:
                fail(self.source, attribute.at, DUPLICATE)
            seen.add(attribute.name)
            value = self.value_of(attribute, start)
            if attribute.name == "xmlns" or attribute.name.startswith("xmlns:"):
                self.bind(attribute.name[6:], value, start)
            else:
                kept.append((attribute.name, value))
        return kept

    def start_tag(self: inout[Self], start: int) -> int:
        tag = read_tag(self.source, start)
        self.marks.append(len(self.bound))
        values = self.read_values(tag, start)
        made = made_element(self.expanded(tag.name, start, False), {})
        attrib: dict[str, str] = {}
        for name, value in values:
            key = self.expanded(name, start, True)
            if key in attrib:
                fail(self.source, start, DUPLICATE)
            attrib[key] = value
        made.attrib = attrib
        if len(self.open) > 0:
            self.flush()
        self.open.append(made)
        self.names.append(tag.name)
        if self.tells:
            self.events.append(("start", made))
        if tag.empty:
            self.close()
        return tag.end

    def close(self: inout[Self]) -> None:
        self.flush()
        self.names.pop()
        self.unbind()
        done = self.open.pop()
        if self.tells:
            self.events.append(("end", done))
        if len(self.open) == 0:
            self.roots.append(done)
        else:
            self.open[-1].append(done)

    def markup(self: inout[Self], at: int) -> int:
        if self.source.startswith("</", at):
            end = closing_end(self.source, at, self.names[-1])
            self.close()
            return end
        if self.source.startswith("<!-", at):
            return comment_end(self.source, at)
        if self.source.startswith("<![", at):
            first = section_start(self.source, at)
            last = section_end(self.source, first)
            if last > first:
                self.data.append(self.source[first:last])
            return last + 3
        if self.source.startswith("<?", at):
            return other_instruction_end(self.source, at)
        if self.source.startswith("<!", at):
            if at + 2 == len(self.source):
                fail(self.source, at, UNCLOSED)
            fail(self.source, at + 2, INVALID)
        return self.start_tag(at)

    def content(self: inout[Self], at: int) -> int:
        if at >= len(self.source):
            fail(self.source, at, NO_ELEMENT)
        if self.source[at] == "<":
            return self.markup(at)
        if self.source[at] == "&":
            end = reference_end(self.source, at, at)
            self.data.append(self.entity(at, end, at, False))
            return end
        end = run_end(self.source, at)
        self.data.append(self.source[at:end])
        return end


def reader_of(text: str, mark: int, tells: bool) -> Builder:
    source = one_line_end(text)
    return Builder(source, read_prolog(source, mark), tells)


def root_after(text: str, mark: int) -> Element:
    builder = reader_of(text, mark, False)
    at = builder.start_tag(builder.prolog.end)
    while builder.open:
        at = builder.content(at)
    check_epilogue(builder.source, at)
    return builder.roots.pop()


def fromstring(text: str | bytes) -> Element:
    if isinstance(text, str):
        return root_after(text, mark_width(text))
    source, mark = document_text(text)
    return root_after(source, mark)


def XML(text: str | bytes) -> Element:
    return fromstring(text)


def XMLID(text: str | bytes) -> tuple[Element, dict[str, Element]]:
    root = fromstring(text)
    known: dict[str, Element] = {}
    for one in root.iter():
        name = one.get("id")
        if name:
            known[name] = one
    return root, known


def fromstringlist(sequence: list[str]) -> Element:
    return fromstring("".join(sequence))


def data_of[F: (AnyPath, BinaryIO, TextIO)](source: inout[F]) -> str | bytes:
    if isinstance(source, BinaryIO):
        return source.read()
    elif isinstance(source, TextIO):
        return source.read()
    else:
        with open(source, "rb") as file:
            return file.read()


def parse[F: (AnyPath, BinaryIO, TextIO)](source: inout[F]) -> ElementTree:
    return ElementTree(fromstring(data_of(source)))


def iterparse[F: (AnyPath, BinaryIO, TextIO)](
    source: inout[F], events: tuple[str, ...] | list[str] | None = None
) -> Iterator[tuple[str, Element]]:
    wanted = ["end"] if events is None else list(events)
    for event in wanted:
        if event not in ("start", "end"):
            raise ValueError(f"typethon reads the events 'start' and 'end', not {event!r}")
    data = data_of(source)
    text, mark = (data, mark_width(data)) if isinstance(data, str) else document_text(data)
    builder = reader_of(text, mark, True)
    at = builder.start_tag(builder.prolog.end)
    while True:
        for event, element in builder.events:
            if event in wanted:
                yield event, element
        builder.events.clear()
        if not builder.open:
            break
        at = builder.content(at)
    check_epilogue(builder.source, at)


def rooted(path: str) -> str:
    return "." + path if path.startswith("/") else path


@handle
class ElementTree:
    def __init__(self, element: Element) -> None:
        self.__root: Element = element

    def getroot(self) -> Element:
        return self.__root

    def iter(self, tag: str | None = None) -> Iterator[Element]:
        yield from self.getroot().iter(tag)

    def find(self, path: str, namespaces: dict[str, str] | None = None) -> Element | None:
        return self.getroot().find(rooted(path), namespaces)

    def findtext(self, path: str, *, namespaces: dict[str, str] | None = None) -> str | None:
        return self.getroot().findtext(rooted(path), namespaces=namespaces)

    def findtext__default[D](
        self, path: str, default: own[D], namespaces: dict[str, str] | None = None
    ) -> str | D:
        return self.getroot().findtext__default(rooted(path), default, namespaces)

    def findtext__2[D](self, path: str, default: own[D]) -> str | D:
        return self.findtext__default(path, default)

    def findtext__3[D](self, path: str, default: own[D], namespaces: dict[str, str] | None) -> str | D:
        return self.findtext__default(path, default, namespaces)

    def findall(self, path: str, namespaces: dict[str, str] | None = None) -> list[Element]:
        return self.getroot().findall(rooted(path), namespaces)

    def iterfind(self, path: str, namespaces: dict[str, str] | None = None) -> Iterator[Element]:
        yield from self.getroot().findall(rooted(path), namespaces)

    def write[F: (AnyPath, BinaryIO, TextIO)](
        self,
        file_or_filename: inout[F],
        encoding: str | None = None,
        xml_declaration: bool | None = None,
        default_namespace: str | None = None,
        method: str | None = None,
        *,
        short_empty_elements: bool = True,
    ) -> None:
        form = Form(encoding, xml_declaration, default_namespace, method, short_empty_elements)
        text = form.document(self.getroot())
        if isinstance(file_or_filename, TextIO):
            file_or_filename.write(text)
        elif isinstance(file_or_filename, BinaryIO):
            file_or_filename.write(text.encode(form.codec(), "xmlcharrefreplace"))
        else:
            with open(file_or_filename, "wb") as file:
                file.write(text.encode(form.codec(), "xmlcharrefreplace"))


class Form:
    def __init__(
        self,
        encoding: str | None,
        xml_declaration: bool | None,
        default_namespace: str | None,
        method: str | None,
        short_empty_elements: bool,
    ) -> None:
        self.encoding: str = encoding if encoding is not None and encoding != "" else "us-ascii"
        self.xml_declaration: bool | None = xml_declaration
        self.default_namespace: str = default_namespace if default_namespace is not None else ""
        self.method: str = method if method is not None and method != "" else "xml"
        self.short: bool = short_empty_elements

    def codec(self) -> str:
        return "utf-8" if self.encoding.lower() == "unicode" else self.encoding

    def is_declared(self) -> bool:
        asked = self.xml_declaration
        if self.method != "xml":
            return False
        if asked is not None:
            return asked
        return self.encoding.lower() not in ("unicode", "utf-8", "us-ascii")

    def document(self, root: Element) -> str:
        if self.method not in ("xml", "html", "text"):
            if self.method == "c14n":
                raise NotImplementedError("typethon's ElementTree writes the methods `xml`, `html` and `text`")
            raise ValueError(f"unknown method {self.method!r}")
        out: list[str] = []
        if self.is_declared():
            out.append(f"<?xml version='1.0' encoding='{self.codec()}'?>\n")
        if self.method == "text":
            gather_text(root, out)
            out.append(root.tail or "")
            return "".join(out)
        names = Names(self.default_namespace)
        names.collect(root)
        if self.method == "html":
            write_html(root, names, True, out)
        else:
            write_xml(root, names, True, self.short, out)
        return "".join(out)


class Names:
    def __init__(self, default_namespace: str) -> None:
        self.default_namespace: str = default_namespace
        self.written: dict[str, str] = {}
        self.spaces: dict[str, str] = {}
        if default_namespace != "":
            self.spaces[default_namespace] = ""

    def prefix_of(self: inout[Self], uri: str) -> str:
        if uri in self.spaces:
            return self.spaces[uri]
        prefix = PREFIXES[uri] if uri in PREFIXES else f"ns{len(self.spaces)}"
        if prefix != "xml":
            self.spaces[uri] = prefix
        return prefix

    def add(self: inout[Self], name: str) -> None:
        if name in self.written:
            return
        if not name.startswith("{"):
            if self.default_namespace != "":
                raise ValueError("cannot use non-qualified names with default_namespace option")
            self.written[name] = name
            return
        uri, brace, tag = name[1:].rpartition("}")
        if brace == "":
            raise ValueError("not enough values to unpack (expected 2, got 1)")
        prefix = self.prefix_of(uri)
        self.written[name] = tag if prefix == "" else f"{prefix}:{tag}"

    def collect(self: inout[Self], element: Element) -> None:
        if element.held().kind == PLAIN:
            self.add(element.tag)
        for key in element.attrib:
            self.add(key)
        for child in element.held().children:
            self.collect(child)

    def declarations(self) -> list[str]:
        out: list[str] = []
        for uri, prefix in sorted(self.spaces.items(), key=lambda pair: pair[1]):
            name = f":{prefix}" if prefix != "" else ""
            out.append(f' xmlns{name}="{escaped_value(uri)}"')
        return out


def write_marked(element: Element, is_html: bool, out: inout[list[str]]) -> None:
    told = element.text
    held = "None" if told is None else told
    shown = escaped_text(held) if is_html else held
    out.append(f"<!--{shown}-->" if element.held().kind == COMMENT else f"<?{shown}?>")


def write_tail(element: Element, out: inout[list[str]]) -> None:
    tail = element.tail
    if tail:
        out.append(escaped_text(tail))


def write_xml(element: Element, names: Names, is_root: bool, short: bool, out: inout[list[str]]) -> None:
    if element.held().kind != PLAIN:
        write_marked(element, False, out)
        write_tail(element, out)
        return
    tag = names.written[element.tag]
    out.append("<" + tag)
    if is_root:
        out.extend(names.declarations())
    for key, value in element.attrib.items():
        out.append(f' {names.written[key]}="{escaped_value(value)}"')
    text = element.text or ""
    if text != "" or len(element.held().children) > 0 or not short:
        out.append(">")
        out.append(escaped_text(text))
        for child in element.held().children:
            write_xml(child, names, False, short, out)
        out.append("</" + tag + ">")
    else:
        out.append(" />")
    write_tail(element, out)


def write_html(element: Element, names: Names, is_root: bool, out: inout[list[str]]) -> None:
    if element.held().kind != PLAIN:
        write_marked(element, True, out)
        write_tail(element, out)
        return
    tag = names.written[element.tag]
    lowered = tag.lower()
    out.append("<" + tag)
    if is_root:
        out.extend(names.declarations())
    for key, value in element.attrib.items():
        out.append(f' {names.written[key]}="{escaped_html_value(value)}"')
    out.append(">")
    text = element.text or ""
    out.append(text if lowered in RAW_TAGS else escaped_text(text))
    for child in element.held().children:
        write_html(child, names, False, out)
    if lowered not in EMPTY_TAGS:
        out.append("</" + tag + ">")
    write_tail(element, out)


def tostring(
    element: Element,
    encoding: str | None = None,
    method: str | None = None,
    *,
    xml_declaration: bool | None = None,
    default_namespace: str | None = None,
    short_empty_elements: bool = True,
) -> bytes:
    form = Form(encoding, xml_declaration, default_namespace, method, short_empty_elements)
    return form.document(element).encode(form.codec(), "xmlcharrefreplace")


def tostring__encoding_unicode(
    element: Element,
    encoding: str | None = "unicode",
    method: str | None = None,
    *,
    xml_declaration: bool | None = None,
    default_namespace: str | None = None,
    short_empty_elements: bool = True,
) -> str:
    return Form(encoding, xml_declaration, default_namespace, method, short_empty_elements).document(element)


def tostringlist(element: Element, encoding: str | None = None) -> list[bytes]:
    return [tostring(element, encoding)]


def root_of(given: Element | ElementTree) -> Element:
    return given.getroot() if isinstance(given, ElementTree) else given


def dump(elem: Element | ElementTree) -> None:
    root = root_of(elem)
    text = tostring__encoding_unicode(root)
    tail = root.tail
    print(text, end="" if tail is not None and tail.endswith("\n") else "\n")


def is_blank(text: str | None) -> bool:
    if text is None:
        return True
    return not text.strip(" \t\r\n")


def indent_children(element: Element, space: str, around: str) -> None:
    inner = around + space
    if is_blank(element.text):
        element.text = inner
    for child in element.held().children:
        if len(child.held().children) > 0:
            indent_children(child, space, inner)
        if is_blank(child.tail):
            child.tail = inner
    final = element.held().children[-1]
    if is_blank(final.tail):
        final.tail = around


def indent(tree: Element | ElementTree, space: str = "  ", level: int = 0) -> None:
    if level < 0:
        raise ValueError(f"Initial indentation level must be >= 0, got {level}")
    root = root_of(tree)
    if len(root) > 0:
        indent_children(root, space, "\n" + space * level)


def register_namespace(prefix: str, uri: str) -> None:
    if prefix.startswith("ns") and prefix[2:].isdecimal():
        raise ValueError("Prefix format reserved for internal use")
    for known in list(PREFIXES):
        if known == uri or PREFIXES[known] == prefix:
            del PREFIXES[known]
    PREFIXES[uri] = prefix
