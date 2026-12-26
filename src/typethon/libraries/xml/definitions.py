from __future__ import annotations

from collections.abc import Iterator
from typing import Final, Self

from typethon import borrow, inout, own
from typethon.libraries.xml.parts.definitions import (
    BINARY,
    DUPLICATE,
    INVALID,
    NO_ELEMENT,
    PREDEFINED,
    UNBOUND,
    UNCLOSED,
    UNDECLARED,
    UNDEFINED,
    Attribute,
    ParseError,
    Prolog,
    Step,
    Tag,
    check_epilogue,
    closing_end,
    comment_end,
    document_text,
    escaped_html_value,
    escaped_text,
    escaped_value,
    fail,
    fail_saying,
    fits,
    is_plain_path,
    numbered,
    one_line_end,
    other_instruction_end,
    path_steps,
    read_prolog,
    read_tag,
    reference_end,
    run_end,
    section_end,
    section_start,
)

PYTHON: Final = 311
BLANKS: Final = ""
EMPTY_TAGS: Final = "br"
TAGS_ONLY: Final = 0
RAW_TAGS: Final = "script style"
PLAIN: Final = 0
COMMENT: Final = 1
INSTRUCTION: Final = 2
XML_SPACE: Final = "http://www.w3.org/XML/1998/namespace"
NUMBERS: list[int] = [0]
PREFIXES: dict[str, str] = {
    "http://www.w3.org/XML/1998/namespace": "xml",
    "http://www.w3.org/1999/xhtml": "html",
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf",
    "http://schemas.xmlsoap.org/wsdl/": "wsdl",
    "http://www.w3.org/2001/XMLSchema": "xs",
    "http://www.w3.org/2001/XMLSchema-instance": "xsi",
    "http://purl.org/dc/elements/1.1/": "dc",
}


def next_number() -> int:
    NUMBERS[0] += 1
    return NUMBERS[0]


class Element:
    def __init__(self, tag: str, attrib: dict[str, str] | None = None, **extra: str) -> None:
        given: dict[str, str] = {}
        if attrib is not None:
            for key in attrib:
                given[key] = attrib[key]
        for key in extra:
            given[key] = extra[key]
        self.tag: str = tag
        self.attrib: dict[str, str] = given
        self.text: str | None = None
        self.tail: str | None = None
        self.ttw__held: list[Element] = []
        self.ttw__kind: int = PLAIN
        self.ttw__number: int = next_number()

    def makeelement(self, tag: str, attrib: dict[str, str]) -> Element:
        return Element(tag, attrib)

    def __len__(self) -> int:
        return len(self.ttw__held)

    def __iter__(self) -> Iterator[Element]:
        for child in self.ttw__held:
            yield child

    def __getitem__(self, index: int) -> borrow[Element]:
        return self.ttw__held[self.ttw__child_at(index, "child index out of range")]

    def __setitem__(self: inout[Self], index: int, element: own[Element]) -> None:
        at = self.ttw__child_at(index, "child assignment index out of range")
        element.ttw__number = next_number()
        self.ttw__held[at] = element

    def __delitem__(self: inout[Self], index: int) -> None:
        del self.ttw__held[self.ttw__child_at(index, "child assignment index out of range")]

    def ttw__child_at(self, index: int, message: str) -> int:
        at = index + len(self.ttw__held) if index < 0 else index
        if at < 0 or at >= len(self.ttw__held):
            raise IndexError(message)
        return at

    def append(self: inout[Self], subelement: own[Element]) -> None:
        subelement.ttw__number = next_number()
        self.ttw__held.append(subelement)

    def extend(self: inout[Self], elements: own[list[Element]]) -> None:
        elements.reverse()
        while len(elements) > 0:
            self.append(elements.pop())

    def insert(self: inout[Self], index: int, subelement: own[Element]) -> None:
        subelement.ttw__number = next_number()
        self.ttw__held.insert(index, subelement)

    def remove(self: inout[Self], subelement: Element) -> None:
        self.ttw__remove_number(subelement.ttw__number)

    def ttw__remove_number(self: inout[Self], number: int) -> None:
        for i in range(len(self.ttw__held)):
            if self.ttw__held[i].ttw__number == number:
                del self.ttw__held[i]
                return
        if PYTHON >= 314:
            raise ValueError("Element.remove(x): element not found")
        raise ValueError("list.remove(x): x not in list")

    def clear(self: inout[Self]) -> None:
        self.attrib.clear()
        self.ttw__held.clear()
        self.text = None
        self.tail = None

    def get(self, key: str, default: str | None = None) -> str | None:
        return self.attrib[key] if key in self.attrib else default

    def ttw__get_or(self, key: str, default: str) -> str:
        return self.attrib[key] if key in self.attrib else default

    def set(self: inout[Self], key: str, value: str) -> None:
        self.attrib[key] = value

    def keys(self) -> list[str]:
        return list(self.attrib)

    def items(self) -> list[tuple[str, str]]:
        return list(self.attrib.items())

    def itertext(self) -> Iterator[str]:
        parts: list[str] = []
        gather_text(self, parts)
        yield from parts

    def find(self, path: str, namespaces: dict[str, str] | None = None) -> borrow[Element | None]:
        if is_plain_path(path) and not has_names(namespaces):
            for child in self.ttw__held:
                if child.tag == path:
                    return child
            return None
        return self.ttw__first_of(self.ttw__spots_of(path, namespaces))

    def findtext(self, path: str, default: str | None = None, namespaces: dict[str, str] | None = None) -> str | None:
        found = self.find(path, namespaces)
        if found is None:
            return default
        return found.text if found.text is not None else ""

    def ttw__findtext_or(self, path: str, default: str, namespaces: dict[str, str] | None = None) -> str:
        found = self.find(path, namespaces)
        if found is None:
            return default
        return found.text if found.text is not None else ""

    def ttw__spots_in(self, tag: str | None = None) -> list[list[int]]:
        out: list[list[int]] = []
        spot: list[int] = []
        gather(self, None if tag == "*" else tag, spot, out)
        return out

    def ttw__spots_of(self, path: str, namespaces: dict[str, str] | None = None) -> list[list[int]]:
        if is_plain_path(path) and not has_names(namespaces):
            return [
                [i, self.ttw__held[i].ttw__number] for i in range(len(self.ttw__held)) if self.ttw__held[i].tag == path
            ]
        names: dict[str, str] = {}
        if namespaces is not None:
            for prefix in namespaces:
                names[prefix] = namespaces[prefix]
        if path == "":
            return []
        spots: list[list[int]] = [[]]
        for step in path_steps(path, names):
            spots = taken_step(self, step, spots)
        return spots

    def ttw__spots_here(self) -> list[list[int]]:
        return [[i, self.ttw__held[i].ttw__number] for i in range(len(self.ttw__held))]

    def ttw__place_of(self, spot: list[int], at: int) -> int:
        start = min(spot[at], len(self.ttw__held) - 1)
        for i in range(start, -1, -1):
            if self.ttw__held[i].ttw__number == spot[at + 1]:
                return i
        for i in range(start + 1, len(self.ttw__held)):
            if self.ttw__held[i].ttw__number == spot[at + 1]:
                return i
        raise RuntimeError(
            "typethon: the loop reached an element that its body already took out of the tree; "
            "loop over `list(...)` of the parents first, or take the elements out after the loop"
        )

    def ttw__at_spot(self, spot: list[int], at: int = 0) -> borrow[Element]:
        if at >= len(spot):
            return self
        return self.ttw__held[self.ttw__place_of(spot, at)].ttw__at_spot(spot, at + 2)

    def ttw__first_of(self, spots: list[list[int]]) -> borrow[Element | None]:
        if len(spots) == 0:
            return None
        return self.ttw__at_spot(spots[0])


def has_names(namespaces: dict[str, str] | None) -> bool:
    return namespaces is not None and len(namespaces) > 0


def gather_text(element: Element, out: inout[list[str]]) -> None:
    if TAGS_ONLY == 1 and element.ttw__kind != PLAIN:
        return
    if element.text is not None and element.text != "":
        out.append(element.text)
    for child in element.ttw__held:
        gather_text(child, out)
        if child.tail is not None and child.tail != "":
            out.append(child.tail)


def gather(element: Element, tag: str | None, spot: inout[list[int]], out: inout[list[list[int]]]) -> None:
    if tag is None or element.tag == tag:
        out.append(spot.copy())
    gather_below(element, tag, spot, out)


def gather_below(element: Element, tag: str | None, spot: inout[list[int]], out: inout[list[list[int]]]) -> None:
    for i in range(len(element.ttw__held)):
        spot.append(i)
        spot.append(element.ttw__held[i].ttw__number)
        gather(element.ttw__held[i], tag, spot, out)
        spot.pop()
        spot.pop()


def key_of(spot: list[int]) -> str:
    return " ".join([str(n) for n in spot])


def children_at(root: Element, step: Step, spots: list[list[int]]) -> list[list[int]]:
    out: list[list[int]] = []
    for spot in spots:
        element = root.ttw__at_spot(spot)
        for i in range(len(element.ttw__held)):
            if step.kind == "*" or fits(element.ttw__held[i].tag, step.tag):
                out.append([*spot, i, element.ttw__held[i].ttw__number])
    return out


def descendants_at(root: Element, step: Step, spots: list[list[int]]) -> list[list[int]]:
    found: list[list[int]] = []
    for spot in spots:
        start = spot.copy()
        gather_below(root.ttw__at_spot(spot), None, start, found)
    if step.tag == "*":
        return found
    return [spot.copy() for spot in found if fits(root.ttw__at_spot(spot).tag, step.tag)]


def parents_at(spots: list[list[int]]) -> list[list[int]]:
    seen: set[str] = set()
    out: list[list[int]] = []
    for spot in spots:
        if len(spot) == 0:
            continue
        parent = spot[:-2]
        key = key_of(parent)
        if key not in seen:
            seen.add(key)
            out.append(parent)
    return out


def number_at(parent: Element, tag: str, index: int) -> int:
    numbers = [child.ttw__number for child in parent.ttw__held if child.tag == tag]
    at = index + len(numbers) if index < 0 else index
    return numbers[at] if 0 <= at and at < len(numbers) else 0


def indexed_at(root: Element, step: Step, spots: list[list[int]]) -> list[list[int]]:
    known: dict[str, int] = {}
    out: list[list[int]] = []
    for spot in spots:
        if len(spot) == 0:
            continue
        tag = root.ttw__at_spot(spot).tag
        parent = spot[:-2]
        key = key_of(parent) + "|" + tag
        if key not in known:
            known[key] = number_at(root.ttw__at_spot(parent), tag, step.index)
        if known[key] == spot[-1]:
            out.append(spot.copy())
    return out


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
        return any(fits(child.tag, step.tag) for child in element.ttw__held)
    if step.tag == "":
        return (whole_text(element) == step.value) != step.negated
    return any(
        fits(child.tag, step.tag) and (whole_text(child) == step.value) != step.negated for child in element.ttw__held
    )


def taken_step(root: Element, step: Step, spots: list[list[int]]) -> list[list[int]]:
    if step.kind == "/" or step.kind == "*":
        return children_at(root, step, spots)
    if step.kind == "//":
        return descendants_at(root, step, spots)
    if step.kind == "..":
        return parents_at(spots)
    if step.kind == "index":
        return indexed_at(root, step, spots)
    return [spot.copy() for spot in spots if step.kind == "." or meets(root.ttw__at_spot(spot), step)]


def SubElement(parent: inout[Element], tag: str, attrib: dict[str, str] | None = None, **extra: str) -> borrow[Element]:
    made = Element(tag, attrib)
    for key in extra:
        made.attrib[key] = extra[key]
    parent.ttw__held.append(made)
    return parent.ttw__held[-1]


def Comment(text: str | None = None) -> Element:
    made = Element("")
    made.ttw__kind = COMMENT
    made.text = text
    return made


def ProcessingInstruction(target: str, text: str | None = None) -> Element:
    made = Element("")
    made.ttw__kind = INSTRUCTION
    made.text = f"{target} {text}" if text is not None and text != "" else target
    return made


def PI(target: str, text: str | None = None) -> Element:
    return ProcessingInstruction(target, text)


class Builder:
    def __init__(self, text: str, prolog: own[Prolog]) -> None:
        self.source: str = text
        self.prolog: Prolog = prolog
        self.open: list[Element] = []
        self.names: list[str] = []
        self.data: list[str] = []
        self.bound: list[tuple[str, str]] = [("xml", XML_SPACE)]
        self.marks: list[int] = []
        self.roots: list[Element] = []

    def flush(self: inout[Self]) -> None:
        if len(self.data) == 0:
            return
        text = "".join(self.data)
        self.data.clear()
        top = self.open[-1]
        if len(top.ttw__held) == 0:
            top.text = text
        else:
            top.ttw__held[-1].tail = text

    def uri_of(self, prefix: str) -> str | None:
        for i in range(len(self.bound) - 1, -1, -1):
            if self.bound[i][0] == prefix:
                return self.bound[i][1]
        return None

    def expanded(self, name: str, start: int, is_key: bool) -> str:
        prefix, colon, local = name.partition(":")
        if colon == "":
            uri = None if is_key else self.uri_of("")
            return name if uri is None or uri == "" else "{" + uri + "}" + name
        uri = self.uri_of(prefix)
        if uri is None:
            fail(self.source, start, UNBOUND)
        return "{" + uri + "}" + local

    def entity(self, amp: int, end: int, in_value: bool) -> str:
        if self.source[amp + 1] == "#":
            return numbered(self.source, amp, end)
        name = self.source[amp + 1 : end - 1]
        if name in PREDEFINED:
            return PREDEFINED[name]
        if name in self.prolog.entities:
            held = self.prolog.entities[name]
            if "<" in held or "&" in held:
                raise NotImplementedError(
                    f"typethon's ElementTree does not expand the entity `{name}`, which holds markup"
                )
            return held
        outside = self.prolog.outside.get(name, 0)
        if outside != 0 and (in_value or outside == BINARY):
            fail(self.source, amp, outside)
        if outside == 0 and not self.prolog.external:
            fail(self.source, amp, UNDEFINED)
        if not in_value:
            fail_saying(self.source, amp, UNDEFINED, f"undefined entity &{name};")
        return ""

    def value_of(self, attribute: Attribute) -> str:
        spaced = attribute.value.replace("\n", " ").replace("\t", " ")
        amp = spaced.find("&")
        if amp < 0:
            return spaced
        parts: list[str] = []
        at = 0
        while amp >= 0:
            parts.append(spaced[at:amp])
            end = spaced.find(";", amp) + 1
            parts.append(self.entity(attribute.value_at + amp, attribute.value_at + end, True))
            at = end
            amp = spaced.find("&", at)
        parts.append(spaced[at:])
        return "".join(parts)

    def read_values(self: inout[Self], tag: Tag, start: int) -> list[tuple[str, str]]:
        seen: set[str] = set()
        kept: list[tuple[str, str]] = []
        for attribute in tag.attributes:
            if attribute.name in seen:
                fail(self.source, attribute.at, DUPLICATE)
            seen.add(attribute.name)
            value = self.value_of(attribute)
            if attribute.name == "xmlns":
                self.bound.append(("", value))
            elif attribute.name.startswith("xmlns:"):
                if value == "":
                    fail(self.source, start, UNDECLARED)
                self.bound.append((attribute.name[6:], value))
            else:
                kept.append((attribute.name, value))
        return kept

    def start_tag(self: inout[Self], start: int) -> int:
        tag = read_tag(self.source, start)
        self.marks.append(len(self.bound))
        values = self.read_values(tag, start)
        made = Element(self.expanded(tag.name, start, False))
        for name, value in values:
            key = self.expanded(name, start, True)
            if key in made.attrib:
                fail(self.source, start, DUPLICATE)
            made.attrib[key] = value
        if len(self.open) > 0:
            self.flush()
        self.open.append(made)
        self.names.append(tag.name)
        if tag.empty:
            self.close()
        return tag.end

    def close(self: inout[Self]) -> None:
        self.flush()
        self.names.pop()
        kept = self.marks.pop()
        while len(self.bound) > kept:
            self.bound.pop()
        done = self.open.pop()
        if len(self.open) == 0:
            self.roots.append(done)
        else:
            self.open[-1].ttw__held.append(done)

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
            self.data.append(self.entity(at, end, False))
            return end
        end = run_end(self.source, at)
        self.data.append(self.source[at:end])
        return end


def fromstring(text: str) -> Element:
    source = one_line_end(text)
    prolog = read_prolog(source)
    at = prolog.end
    builder = Builder(source, prolog)
    at = builder.start_tag(at)
    while len(builder.open) > 0:
        at = builder.content(at)
    check_epilogue(source, at)
    return builder.roots.pop()


def fromstring__bytes(text: bytes) -> Element:
    return fromstring(document_text(text))


def XML(text: str) -> Element:
    return fromstring(text)


def XML__bytes(text: bytes) -> Element:
    return fromstring__bytes(text)


def fromstringlist(sequence: list[str]) -> Element:
    return fromstring("".join(sequence))


def parse(source: str) -> ElementTree:
    with open(source, "rb") as file:
        data = file.read()
    return ElementTree(fromstring__bytes(data))


def parse__bytes(data: bytes) -> ElementTree:
    return ElementTree(fromstring__bytes(data))


def parse__text(text: str) -> ElementTree:
    return ElementTree(fromstring(text))


def rooted(path: str) -> str:
    return "." + path if path.startswith("/") else path


class ElementTree:
    def __init__(self, element: own[Element]) -> None:
        self.ttw__held_root: Element = element

    def getroot(self) -> borrow[Element]:
        return self.ttw__held_root

    def find(self, path: str, namespaces: dict[str, str] | None = None) -> borrow[Element | None]:
        return self.ttw__held_root.find(rooted(path), namespaces)

    def findtext(self, path: str, default: str | None = None, namespaces: dict[str, str] | None = None) -> str | None:
        return self.ttw__held_root.findtext(rooted(path), default, namespaces)

    def ttw__findtext_or(self, path: str, default: str, namespaces: dict[str, str] | None = None) -> str:
        return self.ttw__held_root.ttw__findtext_or(rooted(path), default, namespaces)

    def ttw__spots_in(self, tag: str | None = None) -> list[list[int]]:
        return self.ttw__held_root.ttw__spots_in(tag)

    def ttw__spots_of(self, path: str, namespaces: dict[str, str] | None = None) -> list[list[int]]:
        return self.ttw__held_root.ttw__spots_of(rooted(path), namespaces)

    def ttw__at_spot(self, spot: list[int]) -> borrow[Element]:
        return self.ttw__held_root.ttw__at_spot(spot)

    def ttw__first_of(self, spots: list[list[int]]) -> borrow[Element | None]:
        return self.ttw__held_root.ttw__first_of(spots)

    def ttw__written_text(
        self,
        xml_declaration: bool | None = None,
        default_namespace: str | None = None,
        method: str | None = None,
        *,
        short_empty_elements: bool = True,
    ) -> str:
        form = Form("unicode", xml_declaration, default_namespace, method, short_empty_elements)
        return form.document(self.ttw__held_root)

    def ttw__written_bytes(
        self,
        encoding: str | None = None,
        xml_declaration: bool | None = None,
        default_namespace: str | None = None,
        method: str | None = None,
        *,
        short_empty_elements: bool = True,
    ) -> bytes:
        form = Form(encoding, xml_declaration, default_namespace, method, short_empty_elements)
        return form.document(self.ttw__held_root).encode(form.codec(), "xmlcharrefreplace")

    def write(
        self,
        file_or_filename: str,
        encoding: str | None = None,
        xml_declaration: bool | None = None,
        default_namespace: str | None = None,
        method: str | None = None,
        *,
        short_empty_elements: bool = True,
    ) -> None:
        form = Form(encoding, xml_declaration, default_namespace, method, short_empty_elements)
        data = form.document(self.ttw__held_root).encode(form.codec(), "xmlcharrefreplace")
        with open(file_or_filename, "wb") as file:
            file.write(data)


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
            if root.tail is not None:
                out.append(root.tail)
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
        if element.ttw__kind == PLAIN:
            self.add(element.tag)
        for key in element.attrib:
            self.add(key)
        for child in element.ttw__held:
            self.collect(child)

    def declarations(self) -> list[str]:
        out: list[str] = []
        for uri, prefix in sorted(self.spaces.items(), key=lambda pair: pair[1]):
            name = f":{prefix}" if prefix != "" else ""
            out.append(f' xmlns{name}="{escaped_value(uri)}"')
        return out


def write_marked(element: Element, is_html: bool, out: inout[list[str]]) -> None:
    held = element.text if element.text is not None else "None"
    shown = escaped_text(held) if is_html else held
    out.append(f"<!--{shown}-->" if element.ttw__kind == COMMENT else f"<?{shown}?>")


def write_tail(element: Element, out: inout[list[str]]) -> None:
    if element.tail is not None and element.tail != "":
        out.append(escaped_text(element.tail))


def write_xml(element: Element, names: Names, is_root: bool, short: bool, out: inout[list[str]]) -> None:
    if element.ttw__kind != PLAIN:
        write_marked(element, False, out)
        write_tail(element, out)
        return
    tag = names.written[element.tag]
    out.append("<" + tag)
    if is_root:
        out.extend(names.declarations())
    for key, value in element.attrib.items():
        out.append(f' {names.written[key]}="{escaped_value(value)}"')
    text = element.text if element.text is not None else ""
    if text != "" or len(element.ttw__held) > 0 or not short:
        out.append(">")
        out.append(escaped_text(text))
        for child in element.ttw__held:
            write_xml(child, names, False, short, out)
        out.append("</" + tag + ">")
    else:
        out.append(" />")
    write_tail(element, out)


def write_html(element: Element, names: Names, is_root: bool, out: inout[list[str]]) -> None:
    if element.ttw__kind != PLAIN:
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
    text = element.text if element.text is not None else ""
    out.append(text if lowered in RAW_TAGS.split() else escaped_text(text))
    for child in element.ttw__held:
        write_html(child, names, False, out)
    if lowered not in EMPTY_TAGS.split():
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
    if encoding == "unicode":
        raise TypeError('typethon gives a `str` where the call itself holds `encoding="unicode"`')
    form = Form(encoding, xml_declaration, default_namespace, method, short_empty_elements)
    return form.document(element).encode(form.codec(), "xmlcharrefreplace")


def tostring__text(
    element: Element,
    encoding: str = "unicode",
    method: str | None = None,
    *,
    xml_declaration: bool | None = None,
    default_namespace: str | None = None,
    short_empty_elements: bool = True,
) -> str:
    return Form(encoding, xml_declaration, default_namespace, method, short_empty_elements).document(element)


def dump(elem: Element) -> None:
    text = tostring__text(elem)
    if elem.tail is None or not elem.tail.endswith("\n"):
        text += "\n"
    print(text, end="")


def dump__tree(elem: ElementTree) -> None:
    dump(elem.ttw__held_root)


def is_blank(text: str | None) -> bool:
    if text is None:
        return True
    return (text.strip() if BLANKS == "" else text.strip(BLANKS)) == ""


def indent_children(element: inout[Element], space: str, around: str) -> None:
    inner = around + space
    if is_blank(element.text):
        element.text = inner
    for child in element.ttw__held:
        if len(child.ttw__held) > 0:
            indent_children(child, space, inner)
        if is_blank(child.tail):
            child.tail = inner
    final = element.ttw__held[-1]
    if is_blank(final.tail):
        final.tail = around


def indent(tree: inout[Element], space: str = "  ", level: int = 0) -> None:
    if level < 0:
        raise ValueError(f"Initial indentation level must be >= 0, got {level}")
    if len(tree.ttw__held) > 0:
        indent_children(tree, space, "\n" + space * level)


def indent__tree(tree: inout[ElementTree], space: str = "  ", level: int = 0) -> None:
    indent(tree.ttw__held_root, space, level)


def register_namespace(prefix: str, uri: str) -> None:
    if prefix.startswith("ns") and prefix[2:].isdecimal():
        raise ValueError("Prefix format reserved for internal use")
    for known in list(PREFIXES):
        if known == uri or PREFIXES[known] == prefix:
            del PREFIXES[known]
    PREFIXES[uri] = prefix


def replaced(data: str, entities: dict[str, str] | None) -> str:
    text = data
    if entities is not None:
        for key in entities:
            text = text.replace(key, entities[key])
    return text


def escape(data: str, entities: dict[str, str] | None = None) -> str:
    return replaced(data.replace("&", "&amp;").replace(">", "&gt;").replace("<", "&lt;"), entities)


def unescape(data: str, entities: dict[str, str] | None = None) -> str:
    return replaced(data.replace("&lt;", "<").replace("&gt;", ">"), entities).replace("&amp;", "&")


def quoteattr(data: str, entities: dict[str, str] | None = None) -> str:
    known: dict[str, str] = {}
    if entities is not None:
        for key in entities:
            known[key] = entities[key]
    known["\n"] = "&#10;"
    known["\r"] = "&#13;"
    known["\t"] = "&#9;"
    text = escape(data, known)
    if '"' not in text:
        return f'"{text}"'
    if "'" not in text:
        return f"'{text}'"
    return '"' + text.replace('"', "&quot;") + '"'


__all__ = [
    "PI",
    "XML",
    "Comment",
    "Element",
    "ElementTree",
    "ParseError",
    "ProcessingInstruction",
    "SubElement",
    "XML__bytes",
    "dump",
    "dump__tree",
    "escape",
    "fromstring",
    "fromstring__bytes",
    "fromstringlist",
    "indent",
    "indent__tree",
    "parse",
    "parse__bytes",
    "parse__text",
    "quoteattr",
    "register_namespace",
    "tostring",
    "tostring__text",
    "unescape",
]
